"""HTTP public : adresses validées et connexion épinglée à l'IP vérifiée."""

import asyncio
import ipaddress
import socket

import httpx


class PublicURLInvalid(ValueError):
    pass


async def public_address(url: httpx.URL) -> str:
    if url.scheme not in {"http", "https"} or url.userinfo or url.port not in {None, 80, 443}:
        raise PublicURLInvalid("Seules les URL publiques HTTP(S) sans identifiants sont acceptées.")
    try:
        addresses = await asyncio.to_thread(socket.getaddrinfo, url.host, url.port or 443, 0, socket.SOCK_STREAM)
    except OSError as error:
        raise PublicURLInvalid("Le domaine du lien est inaccessible.") from error
    ips = [row[4][0] for row in addresses]
    if not ips or any(not ipaddress.ip_address(ip).is_global for ip in ips):
        raise PublicURLInvalid("Les adresses locales et privées ne sont pas accessibles pour un aperçu.")
    return ips[0]


class PublicHTTPTransport(httpx.AsyncBaseTransport):
    def __init__(self):
        self.transport = httpx.AsyncHTTPTransport(trust_env=False)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        original = request.url
        address = await public_address(original)
        request.headers["Host"] = original.netloc.decode("ascii")
        request.extensions["sni_hostname"] = original.host
        request.url = original.copy_with(host=address)
        try:
            return await self.transport.handle_async_request(request)
        finally:
            request.url = original

    async def aclose(self):
        await self.transport.aclose()
