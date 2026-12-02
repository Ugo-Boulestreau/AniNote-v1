"""Aperçus hors réseau : fournisseurs, limites, SSRF, cache et persistance."""

import asyncio
import gzip
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import httpx
from pydantic import HttpUrl, ValidationError

from aninote.clients.public_http import PublicHTTPTransport, PublicURLInvalid
from aninote.main import app
from aninote.models.dossier.documentation import SourceBase, SourceCreateRequest, SourcePreview
from aninote.services.source_preview import SourcePreviewService
from aninote.storage import dossiers, sources
from aninote.storage.database import open_database
from test_dossier_storage import example_draft


HTML = '''<html><head><title>Titre ordinaire</title>
<meta property="og:title" content="Un article &amp; son image">
<meta property="og:description" content="Un extrait de l'article.">
<meta property="og:image" content="/images/cover.jpg">
<meta name="author" content="Une autrice"><meta property="og:site_name" content="Un blog">
</head><body><script>ne_pas_executer()</script>Texte complet non extrait.</body></html>'''


class PreviewTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.calls = []
        self.handler = lambda request: httpx.Response(200, text=HTML, headers={"content-type": "text/html"})
        async def send(request):
            self.calls.append(request)
            response = self.handler(request)
            return await response if asyncio.iscoroutine(response) else response
        self.http = await self.enterAsyncContext(httpx.AsyncClient(transport=httpx.MockTransport(send)))
        self.service = SourcePreviewService(self.http, validate_images=False)

    async def test_generic_metadata_relative_image_and_cache(self):
        url = HttpUrl("https://example.com/article#part1")
        first = await self.service.fetch(url)
        self.assertEqual(first.preview.title, "Un article & son image")
        self.assertEqual(first.preview.author, "Une autrice")
        self.assertEqual(str(first.preview.image_url), "https://example.com/images/cover.jpg")
        self.assertNotIn("Texte complet", first.preview.description)
        self.assertNotIn("ne_pas_executer", first.preview.model_dump_json())
        second = await self.service.fetch(HttpUrl("https://example.com/article#part2"))
        self.assertEqual(str(second.preview.url), "https://example.com/article#part2")
        self.assertEqual(len(self.calls), 1)
        await self.service.fetch(url, refresh=True)
        self.assertEqual(len(self.calls), 2)

    async def test_html_fallback_and_gzip(self):
        self.handler = lambda request: httpx.Response(200, content=gzip.compress(b'<head><title>Simple page</title><meta name="description" content="Short text"></head>'),
            headers={"content-type": "text/html", "content-encoding": "gzip"})
        result = await self.service.fetch(HttpUrl("https://example.com/"))
        self.assertEqual(result.preview.title, "Simple page")
        self.assertEqual(result.preview.description, "Short text")
        self.assertIsNone(result.preview.image_url)

    async def test_x_uses_generic_metadata_and_no_special_endpoint(self):
        self.handler = lambda request: httpx.Response(200, text='''<head>
            <meta property="og:title" content="Une publication sur X">
            <meta property="og:description" content="Un travail d'animation remarquable.">
            <meta name="author" content="https://x.com/animator">
            <meta property="og:site_name" content="X (formerly Twitter)">
            <meta property="og:image" content="https://pbs.twimg.com/thumb.jpg">
            </head>''', headers={"content-type": "text/html"})
        url = HttpUrl("https://x.com/animator/status/2118536221085532318")
        result = await self.service.fetch(url)
        self.assertEqual(result.preview.title, "Une publication sur X")
        self.assertEqual(result.preview.description, "Un travail d'animation remarquable.")
        self.assertEqual(result.preview.author, "https://x.com/animator")
        self.assertEqual(str(result.preview.image_url), "https://pbs.twimg.com/thumb.jpg")
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.calls[0].url.host, "x.com")

    async def test_known_oembed_endpoint_after_page_failure(self):
        self.handler = lambda request: httpx.Response(503) if request.url.path != "/oembed" else httpx.Response(200,
            json={"version": "1.0", "type": "video", "title": "Vidéo", "author_name": "Chaîne",
                  "provider_name": "YouTube", "thumbnail_url": "https://i.ytimg.com/test.jpg", "html": "<script>never_execute()</script>"})
        result = await self.service.fetch(HttpUrl("https://youtu.be/abcdefghijk"))
        self.assertEqual(result.preview.site_name, "YouTube")
        self.assertEqual(result.preview.author, "Chaîne")
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.calls[1].url.path, "/oembed")
        self.assertEqual(self.calls[1].url.params["url"], "https://youtu.be/abcdefghijk")
        self.assertNotIn("never_execute", result.preview.model_dump_json())

    async def test_oembed_discovered_from_html_or_http_link(self):
        for kind in ("html", "header"):
            with self.subTest(kind=kind):
                self.service.cache.clear()
                self.calls.clear()
                def handler(request):
                    if request.url.path == "/embed":
                        return httpx.Response(200, json={"version": "1.0", "type": "photo", "title": "Une photo",
                            "author_name": "Photographe", "url": "https://images.example.com/photo.jpg"})
                    headers = {"content-type": "text/html"}
                    text = '<head><link rel="alternate" type="application/json+oembed" href="/embed?resource=42"></head>'
                    if kind == "header":
                        text = "<head></head>"
                        headers["link"] = '</embed?resource=42>; rel="alternate"; type="application/json+oembed"'
                    return httpx.Response(200, text=text, headers=headers)
                self.handler = handler
                result = await self.service.fetch(HttpUrl("https://example.com/article"))
                self.assertEqual(result.preview.title, "Une photo")
                self.assertEqual(str(result.preview.image_url), "https://images.example.com/photo.jpg")
                self.assertEqual(len(self.calls), 2)
                self.assertEqual(str(self.calls[1].url), "https://example.com/embed?resource=42")

    async def test_oembed_completes_partial_metadata_and_preserves_excerpt(self):
        self.handler = lambda request: httpx.Response(200, json={"version": "1.0", "type": "video", "title": "Titre oEmbed",
            "author_name": "Une chaîne", "thumbnail_url": "https://images.example.com/cover.jpg"}) if request.url.path == "/embed" else httpx.Response(200,
            text='<head><title>Mon titre HTML</title><meta name="description" content="Mon extrait HTML"><link rel="alternate" type="application/json+oembed" href="/embed"></head>',
            headers={"content-type": "text/html"})
        result = await self.service.fetch(HttpUrl("https://example.com/video"))
        self.assertEqual(result.preview.title, "Mon titre HTML")
        self.assertEqual(result.preview.description, "Mon extrait HTML")
        self.assertEqual(result.preview.author, "Une chaîne")
        self.assertIsNotNone(result.preview.image_url)

    async def test_failed_oembed_keeps_partial_metadata_and_unavailable_cache(self):
        self.handler = lambda request: httpx.Response(503) if request.url.path == "/oembed" else httpx.Response(200,
            text=HTML.replace('<meta property="og:image" content="/images/cover.jpg">', ''), headers={"content-type": "text/html"})
        result = await self.service.fetch(HttpUrl("https://youtu.be/abcdefghijk"))
        self.assertEqual(result.preview.title, "Un article & son image")
        self.assertIsNone(result.preview.image_url)
        self.assertEqual(len(self.calls), 2)
        self.handler = lambda request: httpx.Response(403)
        result = await self.service.fetch(HttpUrl("https://example.org/"))
        self.assertIsNone(result.preview)
        await self.service.fetch(HttpUrl("https://example.org/"))
        self.assertEqual(len(self.calls), 3)

    async def test_malformed_oembed_does_not_produce_empty_preview(self):
        self.handler = lambda request: httpx.Response(200, json={"html": "<script>bad()</script>"}) if request.url.path == "/oembed" else httpx.Response(403)
        result = await self.service.fetch(HttpUrl("https://youtu.be/abcdefghijk"))
        self.assertIsNone(result.preview)

    async def test_body_limit_redirect_limit_timeout_and_non_html(self):
        for kind in ("large", "redirect", "timeout", "binary"):
            with self.subTest(kind=kind):
                self.service.cache.clear()
                async def handler(request):
                    if kind == "large": return httpx.Response(200, content=b"x"*100, headers={"content-type":"text/html"})
                    if kind == "redirect": return httpx.Response(302, headers={"location":"/again"})
                    if kind == "timeout": await asyncio.sleep(1)
                    return httpx.Response(200, content=b"pdf", headers={"content-type":"application/pdf"})
                self.handler = handler
                with patch("aninote.services.source_preview.Config.MAX_BYTES", 50), patch("aninote.services.source_preview.Config.TIMEOUT", 0.03):
                    result = await self.service.fetch(HttpUrl("https://example.com/"))
                self.assertIsNone(result.preview)

    async def test_endpoint_returns_preview_and_validates_url(self):
        with patch.object(app.state, "previews", self.service, create=True):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as api:
                response = await api.post("/sources/preview", json={"url":"https://example.com/"})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["preview"]["site_name"], "Un blog")
                self.assertEqual((await api.post("/sources/preview", json={"url":"file:///etc/passwd"})).status_code, 422)


class PublicHTTPTests(unittest.IsolatedAsyncioTestCase):
    async def test_pinned_address_preserves_host_and_sni(self):
        seen = []
        def send(request):
            seen.append((request.url.host, request.headers["host"], request.extensions["sni_hostname"]))
            return httpx.Response(200, text="ok")
        transport = PublicHTTPTransport()
        await transport.transport.aclose()
        transport.transport = httpx.MockTransport(send)
        addresses = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
        with patch("aninote.clients.public_http.socket.getaddrinfo", return_value=addresses):
            async with httpx.AsyncClient(transport=transport) as client:
                await client.get("https://example.com/test")
        self.assertEqual(seen, [("93.184.216.34", "example.com", "example.com")])

    async def test_private_addresses_and_redirects_are_never_sent(self):
        for address in ("127.0.0.1", "10.1.2.3", "169.254.169.254", "::1"):
            with self.subTest(address=address):
                sent = []
                transport = PublicHTTPTransport()
                await transport.transport.aclose()
                transport.transport = httpx.MockTransport(lambda request: sent.append(request) or httpx.Response(200))
                info = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 443))]
                with patch("aninote.clients.public_http.socket.getaddrinfo", return_value=info):
                    async with httpx.AsyncClient(transport=transport) as client:
                        result = await SourcePreviewService(client, validate_images=False).fetch(HttpUrl("https://example.com/"))
                self.assertIsNone(result.preview)
                self.assertEqual(sent, [])

    async def test_redirect_to_localhost_is_blocked(self):
        sent = []
        def send(request):
            sent.append(request.url.host)
            return httpx.Response(302, headers={"location":"http://localhost/secret"})
        def resolve(host, *args):
            ip = "127.0.0.1" if host == "localhost" else "93.184.216.34"
            return [(socket.AF_INET,socket.SOCK_STREAM,6,"",(ip,443))]
        transport = PublicHTTPTransport()
        await transport.transport.aclose()
        transport.transport = httpx.MockTransport(send)
        with patch("aninote.clients.public_http.socket.getaddrinfo", side_effect=resolve):
            async with httpx.AsyncClient(transport=transport) as client:
                result = await SourcePreviewService(client).fetch(HttpUrl("https://example.com/"))
        self.assertIsNone(result.preview)
        self.assertEqual(sent, ["93.184.216.34"])

    async def test_discovered_oembed_cannot_reach_private_network(self):
        sent = []
        def send(request):
            sent.append(request.url.host)
            return httpx.Response(200, text='<head><link rel="alternate" type="application/json+oembed" href="http://localhost/secret"></head>', headers={"content-type": "text/html"})
        def resolve(host, *args):
            ip = "127.0.0.1" if host == "localhost" else "93.184.216.34"
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 443))]
        transport = PublicHTTPTransport()
        await transport.transport.aclose()
        transport.transport = httpx.MockTransport(send)
        with patch("aninote.clients.public_http.socket.getaddrinfo", side_effect=resolve):
            async with httpx.AsyncClient(transport=transport) as client:
                result = await SourcePreviewService(client).fetch(HttpUrl("https://example.com/"))
        self.assertIsNone(result.preview)
        self.assertEqual(sent, ["93.184.216.34"])

    async def test_private_preview_image_is_removed(self):
        with patch("aninote.services.source_preview.public_address", side_effect=PublicURLInvalid("private")):
            async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(
                200, text='<head><title>Public</title><meta property="og:image" content="http://127.0.0.1/secret"></head>',
                headers={"content-type":"text/html"}))) as client:
                result = await SourcePreviewService(client).fetch(HttpUrl("https://example.com/"))
                self.assertIsNotNone(result.preview)
                self.assertIsNone(result.preview.image_url)


class PreviewStorageTests(unittest.TestCase):
    def test_persistent_preview_and_personal_fields_and_url_change(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "test.sqlite3"
        dossier = dossiers.create_dossier(example_draft(), path=path)
        url = "https://example.com/article"
        preview = SourcePreview(url=url, title="Titre distant", description="Extrait", image_url="https://example.com/image.jpg")
        source = sources.create_source(dossier.franchise.id, SourceCreateRequest(url=url, title="Mon titre", description="Mes mots", preview=preview), path=path)
        self.assertEqual(dossiers.get_dossier(dossier.franchise.id, path=path).sources[0].preview, preview)
        self.assertEqual(source.title, "Mon titre")
        self.assertEqual(source.description, "Mes mots")
        with open_database(path) as db:
            self.assertIn('"image_url"', db.execute("SELECT preview FROM sources").fetchone()[0])
        with self.assertRaises(ValidationError):
            SourceBase(url="https://example.com/other", title="Autre", preview=preview)
        updated = sources.update_source(dossier.franchise.id, source.id, SourceBase(url="https://example.com/other", title="Mon titre", description="Mes mots"), path=path)
        self.assertIsNone(updated.preview)
        self.assertEqual(updated.created_at, source.created_at)
