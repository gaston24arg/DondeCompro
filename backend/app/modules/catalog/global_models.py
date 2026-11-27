"""Modelos ORM para la Taxonomía Comercial (3 niveles) y el Catálogo Maestro Global."""

from uuid import UUID

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.shared.base_model import TimestampMixin, UUIDMixin


class CatalogRubro(UUIDMixin, TimestampMixin, Base):
    """Nivel 1 de la taxonomía comercial (ej. Kiosco y Maxikiosco, Almacén y Autoservicio)."""

    __tablename__ = "catalog_rubros"

    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    icon: Mapped[str | None] = mapped_column(String(80), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    categories: Mapped[list["CatalogCategory"]] = relationship(
        "CatalogCategory",
        back_populates="rubro",
        cascade="all, delete-orphan",
        order_by="CatalogCategory.sort_order, CatalogCategory.name",
    )


class CatalogCategory(UUIDMixin, TimestampMixin, Base):
    """Nivel 2 de la taxonomía comercial (ej. Golosinas y Chocolates, Almacén Seco)."""

    __tablename__ = "catalog_categories"

    rubro_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("catalog_rubros.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    slug: Mapped[str] = mapped_column(String(140), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    rubro: Mapped["CatalogRubro"] = relationship("CatalogRubro", back_populates="categories")
    subcategories: Mapped[list["CatalogSubcategory"]] = relationship(
        "CatalogSubcategory",
        back_populates="category",
        cascade="all, delete-orphan",
        order_by="CatalogSubcategory.sort_order, CatalogSubcategory.name",
    )


class CatalogSubcategory(UUIDMixin, TimestampMixin, Base):
    """Nivel 3 de la taxonomía comercial (ej. Alfajores, Yerba Mate, Cuadernos y Repuestos)."""

    __tablename__ = "catalog_subcategories"

    category_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("catalog_categories.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    slug: Mapped[str] = mapped_column(String(160), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    category: Mapped["CatalogCategory"] = relationship(
        "CatalogCategory", back_populates="subcategories"
    )


class GlobalCatalogProduct(UUIDMixin, TimestampMixin, Base):
    """Catálogo Maestro Global de productos identificados por código de barras (EAN/UPC)."""

    __tablename__ = "global_catalog_products"
    __table_args__ = (
        Index(
            "idx_global_catalog_products_name_trgm",
            "canonical_name",
            postgresql_using="gin",
            postgresql_ops={"canonical_name": "gin_trgm_ops"},
        ),
        Index(
            "idx_global_catalog_products_brand_trgm",
            "brand",
            postgresql_using="gin",
            postgresql_ops={"brand": "gin_trgm_ops"},
        ),
    )

    barcode: Mapped[str | None] = mapped_column(String(20), unique=True, nullable=True, index=True)
    canonical_name: Mapped[str] = mapped_column(String(255), nullable=False)
    brand: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)

    rubro_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("catalog_rubros.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    category_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("catalog_categories.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    subcategory_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("catalog_subcategories.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    presentation: Mapped[str | None] = mapped_column(String(50), nullable=True)
    unit_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="UNIDAD", index=True
    )
    image_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String(50), nullable=False, default="manual_verified")
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    rubro: Mapped[CatalogRubro | None] = relationship("CatalogRubro")
    category: Mapped[CatalogCategory | None] = relationship("CatalogCategory")
    subcategory: Mapped[CatalogSubcategory | None] = relationship("CatalogSubcategory")
