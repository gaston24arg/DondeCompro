from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.shared.enums import CatalogStatus, CategoryScope, ServiceBillingUnit, UnitMeasure
from app.shared.utils import normalize_barcode_or_none, normalize_upper


class RubroCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    slug: str | None = Field(default=None, max_length=140)
    description: str | None = None

    @field_validator("name", mode="before")
    @classmethod
    def _upper_name(cls, v: object) -> object:
        return normalize_upper(v) if isinstance(v, str) else v


class RubroUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = None
    is_active: bool | None = None

    @field_validator("name", mode="before")
    @classmethod
    def _upper_name(cls, v: object) -> object:
        return normalize_upper(v) if isinstance(v, str) else v


class RubroOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    slug: str
    description: str | None
    is_active: bool


class CategoryCreate(BaseModel):
    parent_id: UUID | None = None
    scope: CategoryScope = CategoryScope.PRODUCT
    name: str = Field(min_length=2, max_length=120)
    slug: str | None = Field(default=None, max_length=140)
    icon: str | None = Field(default=None, max_length=80)

    @field_validator("name", mode="before")
    @classmethod
    def _upper_name(cls, v: object) -> object:
        return normalize_upper(v) if isinstance(v, str) else v


class CategoryUpdate(BaseModel):
    parent_id: UUID | None = None
    scope: CategoryScope | None = None
    name: str | None = Field(default=None, min_length=2, max_length=120)
    icon: str | None = Field(default=None, max_length=80)
    is_active: bool | None = None

    @field_validator("name", mode="before")
    @classmethod
    def _upper_name(cls, v: object) -> object:
        return normalize_upper(v) if isinstance(v, str) else v


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    parent_id: UUID | None
    scope: CategoryScope
    name: str
    slug: str
    icon: str | None
    is_active: bool


class MasterProductCreate(BaseModel):
    category_id: UUID
    rubro_id: UUID | None = None
    name: str = Field(min_length=2, max_length=200)
    brand: str | None = Field(default=None, max_length=120)
    model: str | None = Field(default=None, max_length=120)
    description: str | None = None
    ean_barcode: str | None = Field(default=None, max_length=64)
    unit_measure: UnitMeasure = UnitMeasure.UNIT
    default_image_url: str | None = Field(default=None, max_length=500)
    synonyms: list[str] = Field(default_factory=list)

    @field_validator("name", "brand", "model", mode="before")
    @classmethod
    def _upper_fields(cls, v: object) -> object:
        return normalize_upper(v) if isinstance(v, str) else v

    @field_validator("ean_barcode", mode="before")
    @classmethod
    def _norm_ean(cls, v: object) -> object:
        return normalize_barcode_or_none(v) if isinstance(v, str) else v


class MasterProductUpdate(BaseModel):
    category_id: UUID | None = None
    rubro_id: UUID | None = None
    name: str | None = Field(default=None, min_length=2, max_length=200)
    brand: str | None = Field(default=None, max_length=120)
    model: str | None = Field(default=None, max_length=120)
    description: str | None = None
    ean_barcode: str | None = Field(default=None, max_length=64)
    unit_measure: UnitMeasure | None = None
    default_image_url: str | None = Field(default=None, max_length=500)
    synonyms: list[str] | None = None
    status: CatalogStatus | None = None

    @field_validator("name", "brand", "model", mode="before")
    @classmethod
    def _upper_fields(cls, v: object) -> object:
        return normalize_upper(v) if isinstance(v, str) else v

    @field_validator("ean_barcode", mode="before")
    @classmethod
    def _norm_ean(cls, v: object) -> object:
        return normalize_barcode_or_none(v) if isinstance(v, str) else v


class MasterProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    category_id: UUID
    rubro_id: UUID | None = None
    rubro_name: str | None = None
    name: str
    brand: str | None
    model: str | None
    description: str | None
    ean_barcode: str | None
    unit_measure: UnitMeasure
    default_image_url: str | None
    synonyms: list[str]
    status: CatalogStatus
    suggested_by_merchant_id: UUID | None
    created_at: datetime


class MasterServiceCreate(BaseModel):
    category_id: UUID
    rubro_id: UUID | None = None
    name: str = Field(min_length=2, max_length=200)
    description: str | None = None
    billing_unit: ServiceBillingUnit = ServiceBillingUnit.FIXED
    default_duration_minutes: int | None = Field(default=None, ge=5, le=10080)
    is_home_service_eligible: bool = False
    default_image_url: str | None = Field(default=None, max_length=500)
    synonyms: list[str] = Field(default_factory=list)

    @field_validator("name", mode="before")
    @classmethod
    def _upper_name(cls, v: object) -> object:
        return normalize_upper(v) if isinstance(v, str) else v


class MasterServiceUpdate(BaseModel):
    category_id: UUID | None = None
    rubro_id: UUID | None = None
    name: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = None
    billing_unit: ServiceBillingUnit | None = None
    default_duration_minutes: int | None = Field(default=None, ge=5, le=10080)
    is_home_service_eligible: bool | None = None
    default_image_url: str | None = Field(default=None, max_length=500)
    synonyms: list[str] | None = None
    status: CatalogStatus | None = None

    @field_validator("name", mode="before")
    @classmethod
    def _upper_name(cls, v: object) -> object:
        return normalize_upper(v) if isinstance(v, str) else v


class MasterServiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    category_id: UUID
    rubro_id: UUID | None = None
    rubro_name: str | None = None
    name: str
    description: str | None
    billing_unit: ServiceBillingUnit
    default_duration_minutes: int | None
    is_home_service_eligible: bool
    default_image_url: str | None
    synonyms: list[str]
    status: CatalogStatus
    suggested_by_merchant_id: UUID | None
    created_at: datetime
