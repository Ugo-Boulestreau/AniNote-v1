"""Sources de Documentation et contrats de leurs opérations."""

from datetime import date
from enum import StrEnum

import json

from pydantic import Field, HttpUrl, PositiveInt, field_validator, model_validator

from aninote.models.base import DomainModel, Label, SQLitePositiveInt, TimestampedModel


class DocumentationStatus(StrEnum):
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    DOCUMENTED = "documented"


class AnimeDocumentationStatusRequest(DomainModel):
    documentation_status: DocumentationStatus


class SourcePlatform(StrEnum):
    X = "x"
    SAKUGABLOG = "sakugablog"
    YOUTUBE = "youtube"
    OTHER = "other"


class SourceCategory(StrEnum):
    UNCLASSIFIED = "unclassified"
    SOCIAL_POST = "social_post"
    ARTICLE = "article"
    INTERVIEW = "interview"
    VIDEO = "video"


class SourcePreview(DomainModel):
    url: HttpUrl
    title: str = Field(default="", max_length=300)
    description: str = Field(default="", max_length=1000)
    author: str = Field(default="", max_length=200)
    site_name: str = Field(default="", max_length=200)
    image_url: HttpUrl | None = None


class SourcePreviewRequest(DomainModel):
    url: HttpUrl
    refresh: bool = False


class SourcePreviewResult(DomainModel):
    preview: SourcePreview | None = None
    message: str | None = None


class SourceBase(DomainModel):
    url: HttpUrl
    title: Label
    description: str = ""
    platform: SourcePlatform = SourcePlatform.OTHER
    category: SourceCategory = SourceCategory.UNCLASSIFIED
    source_theme: Label | None = None
    published_on: date | None = None
    preview: SourcePreview | None = None

    @model_validator(mode="after")
    def check_preview_url(self):
        if self.preview is not None and self.preview.url != self.url:
            raise ValueError("L’aperçu doit correspondre à l’URL de la source.")
        return self


class Source(SourceBase, TimestampedModel):
    """Lien saisi manuellement et validé par HttpUrl."""

    id: PositiveInt
    franchise_id: PositiveInt | None
    anime_entry_id: PositiveInt | None = None
    staff_id: PositiveInt | None = None
    is_read: bool = False

    @field_validator("preview", mode="before")
    @classmethod
    def read_stored_preview(cls, value):
        return json.loads(value) if isinstance(value, str) else value


class SourceCreateRequest(SourceBase):
    """L'interface transmet l'œuvre affichée, ou None au niveau du dossier."""

    anime_entry_id: SQLitePositiveInt | None = None


class SourceReadStatus(DomainModel):
    is_read: bool = Field(strict=True)
