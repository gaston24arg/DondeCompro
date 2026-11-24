from uuid import UUID

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, Text
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import ARRAY, TSVECTOR
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.shared.base_model import TimestampMixin, UUIDMixin
from app.shared.enums import CatalogStatus, CategoryScope, ServiceBillingUnit, UnitMeasure


class Rubro(UUIDMixin, TimestampMixin, Base):
    """Rubro comercial que agrupa comercios, productos maestros y servicios maestros."""

    __tablename__ = "rubros"

    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    slug: Mapped[str] = mapped_column(String(140), unique=True, nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Category(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "categories"

    parent_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("categories.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    scope: Mapped[CategoryScope] = mapped_column(
        SAEnum(CategoryScope, native_enum=False, length=16),
        nullable=False,
        default=CategoryScope.PRODUCT,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[str] = mapped_column(String(140), unique=True, nullable=False, index=True)
    icon: Mapped[str | None] = mapped_column(String(80), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    parent = relationship("Category", remote_side="Category.id")


class MasterProduct(UUIDMixin, TimestampMixin, Base):
    """Tabla general única de productos físicos gestionada por el Administrador Global."""

    __tablename__ = "master_products"
    __table_args__ = (
        Index("idx_master_products_search_vector", "search_vector", postgresql_using="gin"),
        Index(
            "idx_master_products_name_trgm",
            "name",
            postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops"},
        ),
    )

    category_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("categories.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    rubro_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("rubros.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    brand: Mapped[str | None] = mapped_column(String(120), nullable=True)
    model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    ean_barcode: Mapped[str | None] = mapped_column(
        String(64), unique=True, nullable=True, index=True
    )
    unit_measure: Mapped[UnitMeasure] = mapped_column(
        SAEnum(UnitMeasure, native_enum=False, length=16),
        nullable=False,
        default=UnitMeasure.UNIT,
    )
    default_image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    synonyms: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, default=list)
    search_vector: Mapped[str | None] = mapped_column(TSVECTOR, nullable=True)
    status: Mapped[CatalogStatus] = mapped_column(
        SAEnum(CatalogStatus, native_enum=False, length=24),
        nullable=False,
        default=CatalogStatus.ACTIVE,
        index=True,
    )
    suggested_by_merchant_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("merchants.id", ondelete="SET NULL"),
        nullable=True,
    )

    category = relationship("Category")
    rubro = relationship("Rubro")


class MasterService(UUIDMixin, TimestampMixin, Base):
    """Tabla general única de servicios gestionada por el Administrador Global."""

    __tablename__ = "master_services"
    __table_args__ = (
        Index("idx_master_services_search_vector", "search_vector", postgresql_using="gin"),
        Index(
            "idx_master_services_name_trgm",
            "name",
            postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops"},
        ),
    )

    category_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("categories.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    rubro_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("rubros.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    billing_unit: Mapped[ServiceBillingUnit] = mapped_column(
        SAEnum(ServiceBillingUnit, native_enum=False, length=16),
        nullable=False,
        default=ServiceBillingUnit.FIXED,
    )
    default_duration_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_home_service_eligible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    default_image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    synonyms: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, default=list)
    search_vector: Mapped[str | None] = mapped_column(TSVECTOR, nullable=True)
    status: Mapped[CatalogStatus] = mapped_column(
        SAEnum(CatalogStatus, native_enum=False, length=24),
        nullable=False,
        default=CatalogStatus.ACTIVE,
        index=True,
    )
    suggested_by_merchant_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("merchants.id", ondelete="SET NULL"),
        nullable=True,
    )

    category = relationship("Category")
    rubro = relationship("Rubro")
