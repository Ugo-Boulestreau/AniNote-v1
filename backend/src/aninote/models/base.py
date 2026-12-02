"""Types et modèles communs aux données locales d'AniNote."""

from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints


Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
SQLitePositiveInt = Annotated[int, Field(gt=0, le=2**63 - 1)]


class DomainModel(BaseModel):
    """Signale les champs inconnus lors de la validation."""

    model_config = ConfigDict(extra="forbid")


class TimestampedModel(DomainModel):
    """Dates avec fuseau horaire, que le stockage écrira en UTC."""

    created_at: AwareDatetime
    updated_at: AwareDatetime
