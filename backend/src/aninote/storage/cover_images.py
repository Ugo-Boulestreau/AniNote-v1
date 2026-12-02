"""Fichiers de couverture locaux ; noms générés indépendants du nom importé."""

from io import BytesIO
import logging
from pathlib import Path
import re
from uuid import uuid4
import warnings

from PIL import Image, UnidentifiedImageError


MAX_COVER_BYTES = 5 * 1024 * 1024
FORMATS = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp"}


def local_cover_path(cover: str | None, franchise_id: int, database_path: str | Path) -> Path | None:
    match = re.fullmatch(rf"/dossiers/{franchise_id}/cover/file/([0-9a-f]{{32}}\.(?:png|jpg|webp))", cover or "")
    return Path(database_path).parent / "dossier-covers" / match[1] if match else None


def remove_cover_file(cover: str | None, franchise_id: int, database_path: str | Path) -> None:
    target = local_cover_path(cover, franchise_id, database_path)
    if target is not None:
        try:
            target.unlink(missing_ok=True)
        except OSError:
            logging.getLogger(__name__).warning("Un ancien fichier de couverture n'a pas pu être retiré.")


def save_cover_file(content: bytes, franchise_id: int, database_path: str | Path) -> str:
    if len(content) > MAX_COVER_BYTES:
        raise ValueError("L’image doit faire au maximum 5 Mo.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(content)) as image:
                extension = FORMATS.get(image.format)
                if extension is None or image.width * image.height > 25_000_000:
                    raise ValueError("Choisissez une image PNG, JPEG ou WebP de moins de 25 mégapixels.")
                image.verify()
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError, Image.DecompressionBombWarning) as error:
        raise ValueError("Le fichier n’est pas une image PNG, JPEG ou WebP valide.") from error
    cover = f"/dossiers/{franchise_id}/cover/file/{uuid4().hex}.{extension}"
    target = local_cover_path(cover, franchise_id, database_path)
    assert target is not None
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)
    return cover
