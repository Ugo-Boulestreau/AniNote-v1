"""Sous-ensemble du document Tiptap accepté pour les notes."""

import base64
import binascii
from io import BytesIO
import re
from typing import Annotated, Literal, Self
from uuid import UUID

from PIL import Image
from pydantic import ConfigDict, Field, HttpUrl, ValidationError, field_validator, model_validator

from aninote.models.base import DomainModel


class BoldMark(DomainModel):
    type: Literal["bold"]


class NoteColorAttributes(DomainModel):
    color: str

    @field_validator("color")
    @classmethod
    def validate_color(cls, value: str) -> str:
        value = value.strip()
        if re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            return value.lower()
        rgb = re.fullmatch(r"rgb\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)", value)
        if rgb and all(int(component) <= 255 for component in rgb.groups()):
            return "#" + "".join(f"{int(component):02x}" for component in rgb.groups())
        # Le navigateur interprète la couleur. Limiter la valeur à une seule propriété CSS.
        if (not re.fullmatch(r"[a-zA-Z0-9#(),.%+*/\-\s]+", value)
                or "/*" in value or re.search(r"\burl\s*\(", value, re.IGNORECASE)):
            raise ValueError("Valeur de couleur CSS non autorisée.")
        return value


class NoteColorMark(DomainModel):
    type: Literal["textStyle"]
    attrs: NoteColorAttributes


class NoteLinkAttributes(DomainModel):
    model_config = ConfigDict(validate_by_name=True, serialize_by_alias=True)
    href: HttpUrl
    target: Literal["_blank"] = "_blank"
    rel: Literal["noopener noreferrer"] = "noopener noreferrer"
    class_name: None = Field(default=None, alias="class")
    title: str | None = None


class NoteLinkMark(DomainModel):
    type: Literal["link"]
    attrs: NoteLinkAttributes


class NoteCommentAttributes(DomainModel):
    comment_id: UUID


class NoteCommentMark(DomainModel):
    type: Literal["comment"]
    attrs: NoteCommentAttributes


class NoteComment(DomainModel):
    id: UUID
    text: str = ""
    images: list[Annotated[str, Field(max_length=2_796_230)]] = Field(default_factory=list, max_length=5)

    @field_validator("images")
    @classmethod
    def validate_images(cls, images: list[str]) -> list[str]:
        formats = {"data:image/png;base64": "PNG", "data:image/jpeg;base64": "JPEG", "data:image/webp;base64": "WEBP"}
        for image in images:
            header, _, encoded = image.partition(",")
            expected = formats.get(header)
            if expected is None:
                raise ValueError("Image attendue au format PNG, JPEG ou WebP.")
            try:
                data = base64.b64decode(encoded, validate=True)
                if len(data) > 2 * 1024 * 1024:
                    raise ValueError("Chaque image doit faire au maximum 2 Mio.")
                with Image.open(BytesIO(data), formats=[expected]) as decoded:
                    if decoded.width * decoded.height > 16_000_000:
                        raise ValueError("Chaque image doit faire au maximum 16 millions de pixels.")
                    decoded.verify()
            except (binascii.Error, OSError, SyntaxError, Image.DecompressionBombError) as error:
                raise ValueError("Image illisible ou invalide.") from error
        return images

    @model_validator(mode="after")
    def require_content(self) -> Self:
        if not self.text.strip() and not self.images:
            raise ValueError("Un commentaire doit contenir du texte ou une image.")
        return self


NoteMark = Annotated[BoldMark | NoteColorMark | NoteLinkMark | NoteCommentMark, Field(discriminator="type")]


class NoteText(DomainModel):
    type: Literal["text"]
    text: Annotated[str, Field(min_length=1)]
    marks: list[NoteMark] = Field(default_factory=list)

    @field_validator("marks", mode="before")
    @classmethod
    def discard_invalid_formatting(cls, value: object) -> object:
        if not isinstance(value, list):
            return value
        normalized = []
        for mark in value:
            if isinstance(mark, dict) and mark.get("type") in ("textStyle", "link"):
                model = NoteColorMark if mark["type"] == "textStyle" else NoteLinkMark
                try:
                    mark = model.model_validate(mark)
                except ValidationError:
                    continue
            normalized.append(mark)
        return normalized


class NoteBreak(DomainModel):
    type: Literal["hardBreak"]


class NoteParagraph(DomainModel):
    type: Literal["paragraph"]
    content: list[Annotated[NoteText | NoteBreak, Field(discriminator="type")]] = Field(default_factory=list)


class NoteHeadingAttributes(DomainModel):
    level: Literal[2, 3, 4]


class NoteHeading(NoteParagraph):
    type: Literal["heading"]
    attrs: NoteHeadingAttributes


class NoteContent(DomainModel):
    type: Literal["doc"]
    content: list[Annotated[NoteParagraph | NoteHeading, Field(discriminator="type")]]
    comments: list[NoteComment] = Field(default_factory=list)

    @property
    def plain_text(self) -> str:
        return "\n".join("".join(node.text if isinstance(node, NoteText) else "\n"
                                for node in paragraph.content) for paragraph in self.content)

    @model_validator(mode="after")
    def validate_document(self) -> Self:
        if not self.plain_text.strip():
            raise ValueError("Une note doit contenir du texte.")
        comment_ids = {comment.id for comment in self.comments}
        if len(comment_ids) != len(self.comments):
            raise ValueError("Les identifiants des commentaires doivent être uniques dans la note.")
        referenced_ids = set()
        for paragraph in self.content:
            for node in paragraph.content:
                if isinstance(node, NoteText):
                    marks = [mark for mark in node.marks if isinstance(mark, NoteCommentMark)]
                    if len(marks) > 1:
                        raise ValueError("Un passage ne peut porter qu’un commentaire.")
                    referenced_ids.update(mark.attrs.comment_id for mark in marks)
        if referenced_ids != comment_ids:
            raise ValueError("Chaque marque doit référencer un commentaire de la note et chaque commentaire doit être ancré.")
        return self
