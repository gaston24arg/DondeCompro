"""Modelos ORM ERP: Compras a Proveedores, Cuentas Corrientes de Clientes y AFIP/ARCA."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.shared.base_model import UUIDMixin


class Supplier(UUIDMixin, Base):
    """Proveedor registrado por un comercio."""

    __tablename__ = "suppliers"

    tenant_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    tax_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    email: Mapped[str | None] = mapped_column(String(160), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class SupplierPurchase(UUIDMixin, Base):
    """Factura o remito de compra a proveedor (ingresa stock automáticamente al Kardex)."""

    __tablename__ = "supplier_purchases"

    tenant_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False
    )
    supplier_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=False
    )
    invoice_number: Mapped[str | None] = mapped_column(String(60), nullable=True)
    total_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0")
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="RECEIVED")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    supplier = relationship("Supplier")
    items = relationship("SupplierPurchaseItem", cascade="all, delete-orphan")


class SupplierPurchaseItem(UUIDMixin, Base):
    __tablename__ = "supplier_purchase_items"

    purchase_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("supplier_purchases.id", ondelete="CASCADE"),
        nullable=False,
    )
    product_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("merchant_products.id", ondelete="RESTRICT"),
        nullable=False,
    )
    product_name: Mapped[str] = mapped_column(String(255), nullable=False)
    unit_type: Mapped[str] = mapped_column(String(20), nullable=False, default="UNIDAD")
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)


class CustomerAccount(UUIDMixin, Base):
    """Cuenta corriente (crédito/fiado) de un cliente dentro de un comercio."""

    __tablename__ = "customer_accounts"

    tenant_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False
    )
    full_name: Mapped[str] = mapped_column(String(180), nullable=False)
    tax_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    email: Mapped[str | None] = mapped_column(String(160), nullable=True)
    credit_limit: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00")
    )
    current_balance: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class CustomerAccountMovement(UUIDMixin, Base):
    """Movimiento de cargo o cobro en la cuenta corriente de un cliente."""

    __tablename__ = "customer_account_movements"

    tenant_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False
    )
    account_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("customer_accounts.id", ondelete="CASCADE"),
        nullable=False,
    )
    movement_type: Mapped[str] = mapped_column(String(24), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    balance_after: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    sale_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("sales.id", ondelete="SET NULL"), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class MerchantAfipConfig(UUIDMixin, Base):
    """Configuración fiscal AFIP / ARCA por comercio (certificados cifrados con Fernet)."""

    __tablename__ = "merchant_afip_configs"

    tenant_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("merchants.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    cuit: Mapped[str] = mapped_column(String(11), nullable=False)
    punto_venta: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    iva_condition: Mapped[str] = mapped_column(String(40), nullable=False, default="MONOTRIBUTO")
    environment: Mapped[str] = mapped_column(String(16), nullable=False, default="HOMOLOGACION")
    cert_pem_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    private_key_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Parte 2: Configuración de Padrón ARCA (Búsqueda de Proveedores y Consulta)
    padron_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    padron_service: Mapped[str] = mapped_column(
        String(40), nullable=False, default="ws_sr_constancia_inscripcion"
    )
    padron_environment: Mapped[str] = mapped_column(
        String(16), nullable=False, default="HOMOLOGACION"
    )
    padron_use_same_cert: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    padron_cert_pem_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    padron_private_key_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class FiscalInvoice(UUIDMixin, Base):
    """Comprobante fiscal electrónico emitido vía AFIP / ARCA con CAE y QR oficial."""

    __tablename__ = "fiscal_invoices"

    tenant_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False
    )
    sale_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("sales.id", ondelete="SET NULL"), nullable=True
    )
    invoice_type: Mapped[str] = mapped_column(String(8), nullable=False)
    punto_venta: Mapped[int] = mapped_column(Integer, nullable=False)
    cbte_numero: Mapped[int] = mapped_column(Integer, nullable=False)
    receptor_doc_tipo: Mapped[int] = mapped_column(Integer, nullable=False, default=99)
    receptor_doc_nro: Mapped[str] = mapped_column(String(20), nullable=False, default="0")
    receptor_name: Mapped[str] = mapped_column(String(180), nullable=False)
    net_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    iva_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    cae: Mapped[str] = mapped_column(String(20), nullable=False)
    cae_vto: Mapped[date] = mapped_column(Date, nullable=False)
    qr_url: Mapped[str] = mapped_column(Text, nullable=False)
    environment: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="AUTHORIZED")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
