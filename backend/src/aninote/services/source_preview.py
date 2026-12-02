"""Aperçus HTML/oEmbed : parsing, chargement HTTP et cache."""

import asyncio
from html import unescape
from html.parser import HTMLParser
import re
from time import monotonic
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx
from pydantic import HttpUrl, ValidationError

from aninote.clients.public_http import PublicURLInvalid, public_address
from aninote.models.dossier.documentation import SourcePreview, SourcePreviewResult
from aninote.services.config import SourcePreviewConfig as Config


def short_text(value, limit=1000):
    return re.sub(r"\s+", " ", unescape(value if isinstance(value, str) else "")).strip()[:limit]


def image_url(value, base):
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return HttpUrl(urljoin(str(base), value.strip()))
    except ValidationError:
        return None


class MetadataParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta = {}
        self.title = []
        self.in_title = False
        self.in_head = True
        self.oembed_url = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "body":
            self.in_head = False
        if not self.in_head:
            return
        if tag == "link" and "alternate" in attrs.get("rel", "").lower().split():
            if attrs.get("type", "").lower() == "application/json+oembed" and attrs.get("href"):
                self.oembed_url = self.oembed_url or attrs["href"]
        if tag == "title":
            self.in_title = True
        if tag == "meta":
            key = (attrs.get("property") or attrs.get("name") or "").lower()
            if key and attrs.get("content"):
                self.meta.setdefault(key, attrs["content"])

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if tag == "head":
            self.in_head = False

    def handle_data(self, data):
        if self.in_title and self.in_head:
            self.title.append(data)


class OEmbedPreviewProvider:
    """Convertit le JSON oEmbed commun sans utiliser son HTML d’intégration."""

    async def fetch(self, url, endpoint, loader, *, discovered=False):
        response = await loader.get(endpoint, params=None if discovered else {"url": str(url), "format": "json"})
        data = response.json()
        if not isinstance(data, dict) or str(data.get("version")) != "1.0" or data.get("type") not in {"photo", "video", "rich", "link"}:
            raise ValueError("La réponse oEmbed est invalide.")
        image = data.get("thumbnail_url") or (data.get("url") if data["type"] == "photo" else None)
        preview = SourcePreview(url=url, title=short_text(data.get("title"), 300),
                                author=short_text(data.get("author_name"), 200),
                                site_name=short_text(data.get("provider_name") or urlsplit(str(url)).hostname, 200),
                                image_url=image_url(image, str(response.url)))
        if not (preview.title or preview.author or preview.image_url):
            raise ValueError("La réponse oEmbed ne fournit pas de métadonnées utiles.")
        return preview


class GenericPreviewProvider:
    def __init__(self):
        self.oembed = OEmbedPreviewProvider()

    async def fetch(self, url, loader):
        preview = None
        endpoint = None
        base = str(url)
        try:
            response = await loader.get(url)
            base = str(response.url)
            # La découverte HTTP fonctionne aussi sans balise HTML.
            for link in response.links.values():
                if link.get("type", "").lower() == "application/json+oembed" and "alternate" in link.get("rel", "").lower().split():
                    endpoint = urljoin(base, link["url"])
                    break
            if "html" in response.headers.get("content-type", "").lower():
                parser = MetadataParser()
                parser.feed(response.text)
                endpoint = endpoint or (urljoin(base, parser.oembed_url) if parser.oembed_url else None)
                meta = parser.meta
                title = meta.get("og:title") or meta.get("twitter:title") or "".join(parser.title)
                description = meta.get("og:description") or meta.get("twitter:description") or meta.get("description")
                image = meta.get("og:image:secure_url") or meta.get("og:image") or meta.get("og:image:url") or meta.get("twitter:image") or meta.get("twitter:image:src")
                if title or description or image:
                    preview = SourcePreview(url=url, title=short_text(title, 300), description=short_text(description),
                        author=short_text(meta.get("author") or meta.get("article:author"), 200),
                        site_name=short_text(meta.get("og:site_name") or urlsplit(base).hostname, 200),
                        image_url=image_url(image, base))
        except (httpx.HTTPError, ValueError):
            # Une page bloquée ou trop volumineuse peut avoir un endpoint connu.
            pass
        if preview and preview.title and preview.image_url:
            return preview
        discovered = endpoint is not None
        endpoint = endpoint or Config.OEMBED_ENDPOINTS.get(urlsplit(base).hostname) or Config.OEMBED_ENDPOINTS.get(urlsplit(str(url)).hostname)
        if endpoint:
            try:
                fallback = await self.oembed.fetch(url, endpoint, loader, discovered=discovered)
                if preview is None:
                    return fallback
                # Compléter uniquement les champs manquants ; conserver l’extrait HTML.
                return preview.model_copy(update={key: getattr(preview, key) or getattr(fallback, key)
                    for key in ("title", "author", "site_name", "image_url")})
            except (httpx.HTTPError, ValueError, TypeError):
                pass
        if preview is not None:
            return preview
        raise ValueError("Ce site ne fournit pas de métadonnées d’aperçu exploitables.")


class PageLoader:
    def __init__(self, http: httpx.AsyncClient):
        self.http = http

    async def get(self, url, *, params=None):
        url = str(url)
        for _ in range(Config.MAX_REDIRECTS + 1):
            async with self.http.stream("GET", url, params=params, headers={"Cookie": ""}) as response:
                if response.is_redirect:
                    location = response.headers.get("location")
                    if not location:
                        break
                    url = urljoin(str(response.url), location)
                    params = None
                    continue
                response.raise_for_status()
                content = bytearray()
                async for chunk in response.aiter_bytes():
                    content.extend(chunk)
                    if len(content) > Config.MAX_BYTES:
                        raise ValueError("La réponse du site dépasse la taille autorisée.")
                headers = {key: value for key, value in response.headers.items()
                           if key not in {"content-encoding", "content-length", "transfer-encoding"}}
                return httpx.Response(response.status_code, headers=headers, content=bytes(content), request=response.request)
        raise ValueError("Le site redirige trop souvent.")


class SourcePreviewService:
    def __init__(self, http, *, validate_images=True):
        self.loader = PageLoader(http)
        self.generic = GenericPreviewProvider()
        self.cache = {}
        self.validate_images = validate_images

    async def fetch(self, url: HttpUrl, *, refresh=False):
        parts = urlsplit(str(url))
        key = urlunsplit(parts._replace(fragment=""))
        cached = self.cache.get(key)
        if not refresh and cached and cached[0] > monotonic():
            result = cached[1]
            return result.model_copy(update={"preview": result.preview.model_copy(update={"url": url}) if result.preview else None})
        result = SourcePreviewResult(message="Aperçu indisponible. Vous pouvez enregistrer le lien et renseigner son aperçu manuellement.")
        try:
            async with asyncio.timeout(Config.TIMEOUT):
                result = await self._retrieve(url, result)
        except TimeoutError:
            result = SourcePreviewResult(message="Le site a mis trop de temps à répondre. Le lien peut être enregistré sans aperçu.")
        ttl = Config.CACHE_TTL if result.preview else Config.ERROR_TTL
        self.cache[key] = (monotonic() + ttl, result)
        while len(self.cache) > Config.CACHE_CAPACITY:
            del self.cache[next(iter(self.cache))]
        return result

    async def _retrieve(self, url, result):
        try:
            preview = await self.generic.fetch(url, self.loader)
            if preview.image_url and self.validate_images:
                try:
                    await public_address(httpx.URL(str(preview.image_url)))
                except PublicURLInvalid:
                    preview.image_url = None
            return SourcePreviewResult(preview=preview, message=None if preview.image_url else "Le site n’a pas fourni d’image exploitable. Vous pouvez renseigner son URL manuellement.")
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
            return result
