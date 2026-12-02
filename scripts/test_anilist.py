"""Teste les routes AniList d'un serveur AniNote en cours d'exécution."""

import argparse
import json
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen


def positive_anilist_int(value: str) -> int:
    number = int(value)
    if not 1 <= number <= 2_147_483_647:
        raise argparse.ArgumentTypeError("Utilise un entier entre 1 et 2147483647.")
    return number


def get_json(url: str, *, timeout: int = 30) -> dict:
    with urlopen(url, timeout=timeout) as response:
        return json.load(response)


def print_anilist_usage(attempts: object, *, has_result: bool) -> None:
    if type(attempts) is not int or attempts < 0:
        print("Compteur d'appels AniList indisponible pour cette réponse.")
    elif attempts == 0 and has_result:
        print("AniList — 0 appel HTTP. Données lues dans le cache SQLite.")
    else:
        print(f"AniList — {attempts} tentative(s) HTTP sortante(s), relances comprises.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--query", default="Frieren", help="Titre à rechercher (défaut : Frieren).")
    mode.add_argument("--anilist-id", type=positive_anilist_int, help="Ouvrir directement cette fiche AniList.")
    mode.add_argument("--relations", type=positive_anilist_int, metavar="ID", help="Explorer les relations de cet anime.")
    filters = parser.add_mutually_exclusive_group()
    filters.add_argument("--exclude", action="append", help="Type de lien à exclure, répétable (défaut : CHARACTER).")
    filters.add_argument("--include-all", action="store_true", help="Inclure tous les types de liens proposés.")
    parser.add_argument("--page", type=positive_anilist_int, help="Page de recherche (défaut : 1).")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000", help="Adresse du serveur AniNote.")
    args = parser.parse_args()
    if args.page is not None and (args.anilist_id is not None or args.relations is not None):
        parser.error("--page s'utilise uniquement pour une recherche.")
    if args.relations is None and (args.exclude or args.include_all):
        parser.error("--exclude et --include-all s'utilisent avec --relations.")

    base_url = args.base_url.rstrip("/")
    anime_id = args.anilist_id
    try:
        if args.relations is not None:
            path = f"/anime/{args.relations}/relations"
            excluded = [""] if args.include_all else args.exclude
            if excluded is not None:
                path += "?" + urlencode({"exclude": excluded}, doseq=True)
            print(f"GET {path}")
            exploration = get_json(f"{base_url}{path}", timeout=120)
            print_anilist_usage(exploration.get("http_attempts"), has_result=True)
            print(json.dumps(exploration, ensure_ascii=False, indent=2))
            return 0

        if anime_id is None:
            params = urlencode({"q": args.query, "page": args.page or 1})
            search = get_json(f"{base_url}/anime/search?{params}")
            page_info = search["page_info"]
            next_page = "oui" if page_info["has_next_page"] else "non"
            print(f"Page {page_info['current_page']} (page suivante disponible : {next_page})")

            entries = search["entries"]
            if not entries:
                print("Aucun anime sur cette page.")
                return 0

            for entry in entries:
                titles = entry["title"] or {}
                title = titles.get("romaji") or titles.get("english") or titles.get("native") or "Titre inconnu"
                print(f"{entry['anilist_id']:>9}  {title} ({entry['format'] or '?'}, {entry['year'] or '?'})")
            anime_id = entries[0]["anilist_id"]

        print(f"\nGET /anime/{anime_id}")
        detail = get_json(f"{base_url}/anime/{anime_id}")
        print(json.dumps(detail, ensure_ascii=False, indent=2))
    except HTTPError as error:
        with error:
            detail = error.read().decode("utf-8", errors="replace").strip()
        print(f"HTTP {error.code} — {detail or error.reason}", file=sys.stderr)
        if args.relations is not None:
            try:
                payload = json.loads(detail)
            except ValueError:
                payload = None
            attempts = payload.get("http_attempts") if isinstance(payload, dict) else None
            print_anilist_usage(attempts, has_result=False)
        return 1
    except (URLError, TimeoutError, ValueError) as error:
        print(f"Impossible de lire la réponse d’AniNote — {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
