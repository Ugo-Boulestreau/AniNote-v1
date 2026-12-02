"""Client HTTP minimal de la file cloud de captures AniNote."""

from pydantic import TypeAdapter, ValidationError
import httpx

from aninote.models.capture_inbox import CaptureInboxItem


class CaptureInboxUnavailableError(RuntimeError):
    """La file distante est injoignable ou renvoie un contrat inattendu."""


class CaptureInboxClient:
    def __init__(self, http: httpx.AsyncClient, base_url: str, token: str) -> None:
        parsed = httpx.URL(base_url)
        local_http = parsed.scheme == "http" and parsed.host in {"127.0.0.1", "localhost", "::1"}
        if (
            (parsed.scheme != "https" and not local_http)
            or not parsed.host
            or parsed.userinfo
            or parsed.query
            or parsed.fragment
            or parsed.path not in ("", "/")
        ):
            raise ValueError("L’URL de la boîte de capture doit être HTTPS, sauf en loopback.")
        if len(token) < 32:
            raise ValueError("Le jeton de synchronisation doit compter au moins 32 caractères.")
        self._http = http
        self._base_url = str(parsed).rstrip("/")
        self._headers = {"Authorization": f"Bearer {token}"}

    async def list_captures(self) -> list[CaptureInboxItem]:
        try:
            response = await self._http.get(
                f"{self._base_url}/api/sync/captures",
                headers=self._headers,
            )
            response.raise_for_status()
            return TypeAdapter(list[CaptureInboxItem]).validate_python(response.json())
        except (httpx.HTTPError, ValidationError, ValueError) as error:
            raise CaptureInboxUnavailableError("Impossible de lire la boîte de captures.") from error

    async def acknowledge(self, capture_id: str) -> None:
        try:
            response = await self._http.delete(
                f"{self._base_url}/api/sync/captures/{capture_id}",
                headers=self._headers,
            )
            if response.status_code != httpx.codes.NO_CONTENT:
                raise CaptureInboxUnavailableError("La boîte n’a pas confirmé la suppression du lien.")
        except httpx.HTTPError as error:
            raise CaptureInboxUnavailableError("Impossible de confirmer l’import dans la boîte.") from error
