"""Exporte le contrat de l'API pour générer les types du frontend, sans réseau."""

import json
from pathlib import Path

from aninote.main import app


def main() -> None:
    output_path = Path(__file__).resolve().parents[2] / "frontend" / "openapi.json"
    output_path.write_text(
        json.dumps(app.openapi(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Contrat OpenAPI exporté : {output_path}")


if __name__ == "__main__":
    main()
