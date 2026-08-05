"""Structured pet effect references and their source evidence."""

from sqlmodel import Field, SQLModel


class PetSpecialEffectORM(SQLModel, table=True):
    """A fact backed by a linked glossary ID, not an assumed status."""

    __tablename__ = 'pet_special_effect'  # type: ignore[reportAssignmentType]

    pet_id: int = Field(primary_key=True, foreign_key='pet.id')
    effect_key: str = Field(primary_key=True)
    glossary_id: int = Field(foreign_key='glossary_entry.id')
    status_id: int | None = Field(default=None)
    name: str
    description: str | None = Field(default=None)
    sort_id: int | None = Field(default=None)
    updated_at: float


class PetSpecialEffectSourceORM(SQLModel, table=True):
    """The official reference that permits a pet effect fact to be shown."""

    __tablename__ = 'pet_special_effect_source'  # type: ignore[reportAssignmentType]

    pet_id: int = Field(primary_key=True, foreign_key='pet.id')
    effect_key: str = Field(primary_key=True)
    source_kind: str = Field(primary_key=True)
    source_id: int = Field(primary_key=True)
    resolution_rule: str
    source_detail: str | None = Field(default=None)
    updated_at: float


__all__ = ['PetSpecialEffectORM', 'PetSpecialEffectSourceORM']
