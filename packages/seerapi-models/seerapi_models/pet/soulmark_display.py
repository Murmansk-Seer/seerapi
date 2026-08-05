"""Published ordinary soulmark display models."""

from sqlmodel import Field, SQLModel


class PetSoulmarkDisplayORM(SQLModel, table=True):
    """Stable display order for a pet's soulmarks."""

    __tablename__ = 'pet_soulmark_display'  # type: ignore[reportAssignmentType]

    pet_id: int = Field(primary_key=True, foreign_key='pet.id')
    soulmark_id: int = Field(primary_key=True, foreign_key='soulmark.id')
    root_soulmark_id: int = Field(foreign_key='soulmark.id')
    display_order: int
    display_kind: str
    updated_at: float


class PetSoulmarkDisplayAdditionORM(SQLModel, table=True):
    """A declared display-only soulmark fact missing from raw data."""

    __tablename__ = 'pet_soulmark_display_addition'  # type: ignore[reportAssignmentType]

    pet_id: int = Field(primary_key=True, foreign_key='pet.id')
    display_id: int = Field(primary_key=True)
    description: str
    analyze_description: str | None = Field(default=None)
    formatting_adjustment: str | None = Field(default=None)
    intensified: bool
    intensified_to_id: int | None = Field(default=None)
    is_adv: bool
    pve_effective: bool | None = Field(default=None)
    tags_json: str
    display_order: int
    source: str
    updated_at: float


__all__ = ['PetSoulmarkDisplayAdditionORM', 'PetSoulmarkDisplayORM']
