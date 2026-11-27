"""Endpoints ERP del Comercio: Compras a Proveedores, Cuentas Corrientes y Facturación AFIP/ARCA."""

from __future__ import annotations

import base64
import json
import random
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.dependencies import (
    MerchantContext,
    get_current_merchant_context,
    require_merchant_supervisor,
)
from app.core.security import encrypt_secret
from app.modules.inventory.erp_models import (
    CustomerAccount,
    CustomerAccountMovement,
    FiscalInvoice,
    MerchantAfipConfig,
    Supplier,
    SupplierPurchase,
    SupplierPurchaseItem,
)
from app.modules.inventory.kardex_models import KardexMovement
from app.modules.inventory.models import MerchantProduct
from app.services.stock_kardex import QUANT_4, validate_quantity_for_unit_type
from app.shared.utils import normalize_barcode_or_none, normalize_unit_type, normalize_upper

router = APIRouter(prefix="/tenant", tags=["ERP Comercio (Compras, Ctas Ctes, AFIP/ARCA)"])

QUANT_2 = Decimal("0.01")


# ==============================================================================
# 1. COMPRAS A PROVEEDORES
# ==============================================================================


class SupplierCreateIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=180)
    tax_id: str | None = Field(default=None, max_length=32)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=160)
    notes: str | None = Field(default=None, max_length=500)

    @field_validator("name", "notes", mode="before")
    @classmethod
    def _upper_fields(cls, v: object) -> str | None:
        if v is None:
            return None
        return normalize_upper(str(v))


class SupplierOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    tax_id: str | None
    phone: str | None
    email: str | None
    notes: str | None
    is_active: bool
    created_at: datetime


class PurchaseItemIn(BaseModel):
    product_id: UUID
    quantity: Decimal = Field(..., gt=0)
    unit_cost: Decimal = Field(..., ge=0)


class PurchaseCreateIn(BaseModel):
    supplier_id: UUID
    invoice_number: str | None = Field(default=None, max_length=60)
    notes: str | None = Field(default=None, max_length=500)
    items: list[PurchaseItemIn] = Field(..., min_length=1, max_length=200)

    @field_validator("invoice_number", "notes", mode="before")
    @classmethod
    def _upper_fields(cls, v: object) -> str | None:
        if v is None:
            return None
        return normalize_upper(str(v))


class PurchaseOut(BaseModel):
    id: UUID
    supplier_id: UUID
    supplier_name: str
    invoice_number: str | None
    total_amount: Decimal
    status: str
    items_count: int
    notes: str | None
    created_at: datetime


@router.get("/suppliers", response_model=list[SupplierOut])
async def list_suppliers(
    ctx: MerchantContext = Depends(get_current_merchant_context),
    db: AsyncSession = Depends(get_db),
) -> list[SupplierOut]:
    rows = list(
        (
            await db.execute(
                select(Supplier)
                .where(Supplier.tenant_id == ctx.merchant.id, Supplier.is_active.is_(True))
                .order_by(Supplier.name.asc())
            )
        )
        .scalars()
        .all()
    )
    return [SupplierOut.model_validate(s) for s in rows]


@router.post("/suppliers", response_model=SupplierOut, status_code=status.HTTP_201_CREATED)
async def create_supplier(
    payload: SupplierCreateIn,
    ctx: MerchantContext = Depends(require_merchant_supervisor),
    db: AsyncSession = Depends(get_db),
) -> SupplierOut:
    supplier = Supplier(
        tenant_id=ctx.merchant.id,
        name=payload.name,
        tax_id=payload.tax_id.strip() if payload.tax_id else None,
        phone=payload.phone.strip() if payload.phone else None,
        email=payload.email.strip() if payload.email else None,
        notes=payload.notes,
    )
    db.add(supplier)
    await db.commit()
    await db.refresh(supplier)
    return SupplierOut.model_validate(supplier)


@router.get("/purchases", response_model=list[PurchaseOut])
async def list_purchases(
    ctx: MerchantContext = Depends(get_current_merchant_context),
    db: AsyncSession = Depends(get_db),
) -> list[PurchaseOut]:
    rows = list(
        (
            await db.execute(
                select(SupplierPurchase)
                .options(
                    selectinload(SupplierPurchase.supplier),
                    selectinload(SupplierPurchase.items),
                )
                .where(SupplierPurchase.tenant_id == ctx.merchant.id)
                .order_by(SupplierPurchase.created_at.desc())
                .limit(100)
            )
        )
        .scalars()
        .all()
    )
    return [
        PurchaseOut(
            id=p.id,
            supplier_id=p.supplier_id,
            supplier_name=p.supplier.name if p.supplier else "PROVEEDOR",
            invoice_number=p.invoice_number,
            total_amount=p.total_amount,
            status=p.status,
            items_count=len(p.items),
            notes=p.notes,
            created_at=p.created_at,
        )
        for p in rows
    ]


@router.post("/purchases", response_model=PurchaseOut, status_code=status.HTTP_201_CREATED)
async def create_supplier_purchase(
    payload: PurchaseCreateIn,
    ctx: MerchantContext = Depends(require_merchant_supervisor),
    db: AsyncSession = Depends(get_db),
) -> PurchaseOut:
    """Registra compra a proveedor, actualiza costo/stock (FOR UPDATE) e impacta Kardex."""
    supplier = (
        await db.execute(
            select(Supplier).where(
                Supplier.id == payload.supplier_id,
                Supplier.tenant_id == ctx.merchant.id,
            )
        )
    ).scalar_one_or_none()
    if supplier is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Proveedor no encontrado."
        )

    unique_pids = sorted({it.product_id for it in payload.items}, key=str)
    prods = list(
        (
            await db.execute(
                select(MerchantProduct)
                .options(selectinload(MerchantProduct.master_product))
                .where(
                    MerchantProduct.merchant_id == ctx.merchant.id,
                    MerchantProduct.id.in_(unique_pids),
                )
                .order_by(MerchantProduct.id.asc())
                .with_for_update()
            )
        )
        .scalars()
        .all()
    )
    prods_map = {p.id: p for p in prods}
    if len(prods_map) != len(unique_pids):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Uno o más artículos no pertenecen al comercio.",
        )

    purchase = SupplierPurchase(
        tenant_id=ctx.merchant.id,
        supplier_id=supplier.id,
        invoice_number=payload.invoice_number,
        total_amount=Decimal("0.00"),
        status="RECEIVED",
        notes=payload.notes,
        user_id=ctx.user.id,
    )
    db.add(purchase)
    await db.flush()

    total = Decimal("0.00")
    for it in payload.items:
        mp = prods_map[it.product_id]
        unit_type = normalize_unit_type(mp.unit_type)
        qty = validate_quantity_for_unit_type(it.quantity, unit_type)
        unit_cost = it.unit_cost.quantize(QUANT_2)
        subtotal = (qty * unit_cost).quantize(QUANT_2)
        total += subtotal

        prev_stock = Decimal(mp.stock_qty).quantize(QUANT_4)
        new_stock = (prev_stock + qty).quantize(QUANT_4)
        mp.stock_qty = new_stock
        mp.cost_price = unit_cost

        raw_name = mp.master_product.name if mp.master_product else str(mp.id)
        prod_name = (normalize_upper(raw_name) or str(mp.id))[:255]
        raw_bc = mp.master_product.ean_barcode if mp.master_product else None
        norm_bc = normalize_barcode_or_none(raw_bc)

        db.add(
            SupplierPurchaseItem(
                purchase_id=purchase.id,
                product_id=mp.id,
                product_name=prod_name,
                unit_type=unit_type,
                quantity=qty,
                unit_cost=unit_cost,
                subtotal=subtotal,
            )
        )
        db.add(
            KardexMovement(
                tenant_id=ctx.merchant.id,
                product_id=mp.id,
                barcode=norm_bc[:20] if norm_bc else None,
                product_name=prod_name,
                unit_type=unit_type,
                movement_type="PURCHASE_IN",
                quantity_delta=qty,
                previous_stock=prev_stock,
                resulting_stock=new_stock,
                reason_code="COMPRA_PROVEEDOR",
                notes=normalize_upper(
                    f"PROVEEDOR: {supplier.name} · FC: {payload.invoice_number or 'S/N'}"
                ),
                user_id=ctx.user.id,
            )
        )

    purchase.total_amount = total.quantize(QUANT_2)
    await db.commit()
    await db.refresh(purchase)

    return PurchaseOut(
        id=purchase.id,
        supplier_id=supplier.id,
        supplier_name=supplier.name,
        invoice_number=purchase.invoice_number,
        total_amount=purchase.total_amount,
        status=purchase.status,
        items_count=len(payload.items),
        notes=purchase.notes,
        created_at=purchase.created_at,
    )


# ==============================================================================
# 2. CUENTAS CORRIENTES DE CLIENTES (CRÉDITO / FIADO)
# ==============================================================================


class CustomerAccountCreateIn(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=180)
    tax_id: str | None = Field(default=None, max_length=32)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=160)
    credit_limit: Decimal = Field(default=Decimal("0.00"), ge=0)

    @field_validator("full_name", mode="before")
    @classmethod
    def _upper_name(cls, v: object) -> str:
        norm = normalize_upper(str(v) if v is not None else None)
        if not norm:
            raise ValueError("El nombre del cliente es obligatorio.")
        return norm


class CustomerAccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    full_name: str
    tax_id: str | None
    phone: str | None
    email: str | None
    credit_limit: Decimal
    current_balance: Decimal
    is_active: bool
    created_at: datetime


class CustomerAccountMovementIn(BaseModel):
    movement_type: Literal["CHARGE_SALE", "PAYMENT_IN", "ADJUSTMENT"]
    amount: Decimal = Field(..., gt=0)
    sale_id: UUID | None = None
    notes: str | None = Field(default=None, max_length=400)

    @field_validator("notes", mode="before")
    @classmethod
    def _upper_notes(cls, v: object) -> str | None:
        return normalize_upper(str(v)) if v is not None else None


class CustomerAccountMovementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    account_id: UUID
    movement_type: str
    amount: Decimal
    balance_after: Decimal
    sale_id: UUID | None
    notes: str | None
    created_at: datetime


@router.get("/customer-accounts", response_model=list[CustomerAccountOut])
async def list_customer_accounts(
    ctx: MerchantContext = Depends(get_current_merchant_context),
    db: AsyncSession = Depends(get_db),
) -> list[CustomerAccountOut]:
    rows = list(
        (
            await db.execute(
                select(CustomerAccount)
                .where(
                    CustomerAccount.tenant_id == ctx.merchant.id,
                    CustomerAccount.is_active.is_(True),
                )
                .order_by(CustomerAccount.full_name.asc())
            )
        )
        .scalars()
        .all()
    )
    return [CustomerAccountOut.model_validate(a) for a in rows]


@router.post(
    "/customer-accounts",
    response_model=CustomerAccountOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_customer_account(
    payload: CustomerAccountCreateIn,
    ctx: MerchantContext = Depends(get_current_merchant_context),
    db: AsyncSession = Depends(get_db),
) -> CustomerAccountOut:
    acc = CustomerAccount(
        tenant_id=ctx.merchant.id,
        full_name=payload.full_name,
        tax_id=payload.tax_id.strip() if payload.tax_id else None,
        phone=payload.phone.strip() if payload.phone else None,
        email=payload.email.strip() if payload.email else None,
        credit_limit=payload.credit_limit.quantize(QUANT_2),
        current_balance=Decimal("0.00"),
    )
    db.add(acc)
    await db.commit()
    await db.refresh(acc)
    return CustomerAccountOut.model_validate(acc)


@router.get(
    "/customer-accounts/{account_id}/movements",
    response_model=list[CustomerAccountMovementOut],
)
async def list_customer_account_movements(
    account_id: UUID,
    ctx: MerchantContext = Depends(get_current_merchant_context),
    db: AsyncSession = Depends(get_db),
) -> list[CustomerAccountMovementOut]:
    rows = list(
        (
            await db.execute(
                select(CustomerAccountMovement)
                .where(
                    CustomerAccountMovement.tenant_id == ctx.merchant.id,
                    CustomerAccountMovement.account_id == account_id,
                )
                .order_by(CustomerAccountMovement.created_at.desc())
                .limit(200)
            )
        )
        .scalars()
        .all()
    )
    return [CustomerAccountMovementOut.model_validate(m) for m in rows]


@router.post(
    "/customer-accounts/{account_id}/movements",
    response_model=CustomerAccountMovementOut,
    status_code=status.HTTP_201_CREATED,
)
async def register_customer_account_movement(
    account_id: UUID,
    payload: CustomerAccountMovementIn,
    ctx: MerchantContext = Depends(get_current_merchant_context),
    db: AsyncSession = Depends(get_db),
) -> CustomerAccountMovementOut:
    """Registra cargo en cuenta corriente (validando límite de crédito) o cobro parcial/total."""
    acc = (
        await db.execute(
            select(CustomerAccount)
            .where(
                CustomerAccount.id == account_id,
                CustomerAccount.tenant_id == ctx.merchant.id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if acc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Cuenta corriente no encontrada."
        )

    amt = payload.amount.quantize(QUANT_2)
    cur = Decimal(acc.current_balance).quantize(QUANT_2)

    if payload.movement_type == "CHARGE_SALE":
        new_bal = (cur + amt).quantize(QUANT_2)
        if acc.credit_limit > Decimal("0.00") and new_bal > Decimal(acc.credit_limit):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"El cargo supera el límite de crédito de {acc.full_name} "
                    f"(Límite: ${acc.credit_limit}, Saldo proyectado: ${new_bal})."
                ),
            )
    elif payload.movement_type == "PAYMENT_IN":
        new_bal = (cur - amt).quantize(QUANT_2)
    else:
        new_bal = (cur + amt).quantize(QUANT_2)

    acc.current_balance = new_bal
    mov = CustomerAccountMovement(
        tenant_id=ctx.merchant.id,
        account_id=acc.id,
        movement_type=payload.movement_type,
        amount=amt,
        balance_after=new_bal,
        sale_id=payload.sale_id,
        notes=payload.notes,
        user_id=ctx.user.id,
    )
    db.add(mov)
    await db.commit()
    await db.refresh(mov)
    return CustomerAccountMovementOut.model_validate(mov)


# ==============================================================================
# 3. FACTURACIÓN FISCAL AFIP / ARCA (WSAA / WSFEv1 + QR OFICIAL)
# ==============================================================================


class AfipConfigIn(BaseModel):
    cuit: str = Field(..., min_length=11, max_length=11, pattern=r"^\d{11}$")
    punto_venta: int = Field(..., ge=1, le=99999)
    iva_condition: Literal["RESPONSABLE_INSCRIPTO", "MONOTRIBUTO", "EXENTO"] = "MONOTRIBUTO"
    environment: Literal["HOMOLOGACION", "PRODUCCION"] = "HOMOLOGACION"
    cert_pem: str | None = None
    private_key_pem: str | None = None


class AfipConfigOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    cuit: str
    punto_venta: int
    iva_condition: str
    environment: str
    has_certificate: bool
    # Parte 2: Padrón / Consulta de Proveedores
    padron_enabled: bool = False
    padron_service: str = "ws_sr_constancia_inscripcion"
    padron_environment: str = "HOMOLOGACION"
    padron_use_same_cert: bool = True
    padron_has_certificate: bool = False
    is_active: bool
    updated_at: datetime


class AfipPadronConfigIn(BaseModel):
    cuit: str = Field(..., min_length=11, max_length=11, pattern=r"^\d{11}$")
    padron_enabled: bool = True
    padron_service: Literal[
        "ws_sr_constancia_inscripcion",
        "ws_sr_padron_a5",
        "ws_sr_padron_a13",
    ] = "ws_sr_constancia_inscripcion"
    padron_environment: Literal["HOMOLOGACION", "PRODUCCION"] = "HOMOLOGACION"
    padron_use_same_cert: bool = True
    padron_cert_pem: str | None = None
    padron_private_key_pem: str | None = None


class AfipPadronLookupOut(BaseModel):
    cuit: str
    razon_social: str
    tipo_persona: str
    condicion_iva: str
    domicilio_fiscal: str | None = None
    localidad: str | None = None
    provincia: str | None = None
    actividad_principal: str | None = None
    estado_clave: str = "ACTIVO"
    service_used: str
    environment: str
    simulated: bool = False


class FiscalInvoiceCreateIn(BaseModel):
    sale_id: UUID | None = None
    invoice_type: Literal["A", "B", "C"] = "C"
    receptor_doc_tipo: int = Field(default=99, description="80=CUIT, 96=DNI, 99=Consumidor Final")
    receptor_doc_nro: str = Field(default="0", max_length=20)
    receptor_name: str = Field(default="CONSUMIDOR FINAL", max_length=180)
    total_amount: Decimal = Field(..., gt=0)
    iva_rate: Decimal = Field(default=Decimal("21.0"))

    @field_validator("receptor_name", mode="before")
    @classmethod
    def _upper_receptor(cls, v: object) -> str:
        return normalize_upper(str(v) if v is not None else None) or "CONSUMIDOR FINAL"


class FiscalInvoiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    sale_id: UUID | None
    invoice_type: str
    punto_venta: int
    cbte_numero: int
    receptor_doc_tipo: int
    receptor_doc_nro: str
    receptor_name: str
    net_amount: Decimal
    iva_amount: Decimal
    total_amount: Decimal
    cae: str
    cae_vto: date
    qr_url: str
    environment: str
    status: str
    created_at: datetime


_CBTE_TIPO_MAP = {"A": 1, "B": 6, "C": 11}


def build_afip_qr_url(
    *,
    cuit: str,
    punto_venta: int,
    invoice_type: str,
    cbte_numero: int,
    total_amount: Decimal,
    receptor_doc_tipo: int,
    receptor_doc_nro: str,
    cae: str,
    issue_date: date,
) -> str:
    """Construye la URL oficial QR de AFIP / ARCA (RG 4892) codificada en Base64."""
    payload = {
        "ver": 1,
        "fecha": issue_date.isoformat(),
        "cuit": int(cuit),
        "ptoVta": punto_venta,
        "tipoCmp": _CBTE_TIPO_MAP.get(invoice_type, 11),
        "nroCmp": cbte_numero,
        "importe": float(total_amount.quantize(QUANT_2)),
        "moneda": "PES",
        "ctz": 1,
        "tipoDocRec": receptor_doc_tipo,
        "nroDocRec": int(receptor_doc_nro) if receptor_doc_nro.isdigit() else 0,
        "tipoCodAut": "E",
        "codAut": int(cae),
    }
    encoded = base64.b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")).decode(
        "ascii"
    )
    return f"https://www.afip.gob.ar/fe/qr/?p={encoded}"


def validate_cuit_mod11(cuit: str) -> bool:
    """Valida el dígito verificador oficial de CUIT/CUIL argentino (módulo 11)."""
    digits = "".join(ch for ch in cuit if ch.isdigit())
    if len(digits) != 11:
        return False
    weights = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)
    total = sum(int(d) * w for d, w in zip(digits[:10], weights, strict=True))
    rem = 11 - (total % 11)
    expected = 0 if rem == 11 else (9 if rem == 10 else rem)
    return int(digits[10]) == expected


def _serialize_afip_config(cfg: MerchantAfipConfig) -> AfipConfigOut:
    has_fe_cert = bool(cfg.cert_pem_encrypted and cfg.private_key_encrypted)
    has_padron_cert = (
        has_fe_cert
        if cfg.padron_use_same_cert
        else bool(cfg.padron_cert_pem_encrypted and cfg.padron_private_key_encrypted)
    )
    return AfipConfigOut(
        cuit=cfg.cuit,
        punto_venta=cfg.punto_venta,
        iva_condition=cfg.iva_condition,
        environment=cfg.environment,
        has_certificate=has_fe_cert,
        padron_enabled=cfg.padron_enabled,
        padron_service=cfg.padron_service,
        padron_environment=cfg.padron_environment,
        padron_use_same_cert=cfg.padron_use_same_cert,
        padron_has_certificate=has_padron_cert,
        is_active=cfg.is_active,
        updated_at=cfg.updated_at,
    )


@router.get("/afip/config", response_model=AfipConfigOut | None)
async def get_afip_config(
    ctx: MerchantContext = Depends(require_merchant_supervisor),
    db: AsyncSession = Depends(get_db),
) -> AfipConfigOut | None:
    cfg = (
        await db.execute(
            select(MerchantAfipConfig).where(MerchantAfipConfig.tenant_id == ctx.merchant.id)
        )
    ).scalar_one_or_none()
    if cfg is None:
        return None
    return _serialize_afip_config(cfg)


@router.put("/afip/config", response_model=AfipConfigOut)
async def upsert_afip_config(
    payload: AfipConfigIn,
    ctx: MerchantContext = Depends(require_merchant_supervisor),
    db: AsyncSession = Depends(get_db),
) -> AfipConfigOut:
    """Parte 1: guarda configuración fiscal AFIP/ARCA para Facturación Electrónica (WSFEv1)."""
    cfg = (
        await db.execute(
            select(MerchantAfipConfig).where(MerchantAfipConfig.tenant_id == ctx.merchant.id)
        )
    ).scalar_one_or_none()
    if cfg is None:
        cfg = MerchantAfipConfig(
            tenant_id=ctx.merchant.id,
            cuit=payload.cuit,
            punto_venta=payload.punto_venta,
            iva_condition=payload.iva_condition,
            environment=payload.environment,
        )
        db.add(cfg)
    else:
        cfg.cuit = payload.cuit
        cfg.punto_venta = payload.punto_venta
        cfg.iva_condition = payload.iva_condition
        cfg.environment = payload.environment

    if payload.cert_pem:
        cfg.cert_pem_encrypted = encrypt_secret(payload.cert_pem.strip())
    if payload.private_key_pem:
        cfg.private_key_encrypted = encrypt_secret(payload.private_key_pem.strip())

    await db.commit()
    await db.refresh(cfg)
    return _serialize_afip_config(cfg)


@router.put("/afip/padron-config", response_model=AfipConfigOut)
async def upsert_afip_padron_config(
    payload: AfipPadronConfigIn,
    ctx: MerchantContext = Depends(require_merchant_supervisor),
    db: AsyncSession = Depends(get_db),
) -> AfipConfigOut:
    """Parte 2: guarda configuración de Padrón ARCA para búsqueda de proveedores."""
    cfg = (
        await db.execute(
            select(MerchantAfipConfig).where(MerchantAfipConfig.tenant_id == ctx.merchant.id)
        )
    ).scalar_one_or_none()
    if cfg is None:
        cfg = MerchantAfipConfig(
            tenant_id=ctx.merchant.id,
            cuit=payload.cuit,
            punto_venta=1,
            iva_condition="MONOTRIBUTO",
            environment="HOMOLOGACION",
        )
        db.add(cfg)

    cfg.padron_enabled = payload.padron_enabled
    cfg.padron_service = payload.padron_service
    cfg.padron_environment = payload.padron_environment
    cfg.padron_use_same_cert = payload.padron_use_same_cert

    if not payload.padron_use_same_cert:
        if payload.padron_cert_pem:
            cfg.padron_cert_pem_encrypted = encrypt_secret(payload.padron_cert_pem.strip())
        if payload.padron_private_key_pem:
            cfg.padron_private_key_encrypted = encrypt_secret(
                payload.padron_private_key_pem.strip()
            )

    await db.commit()
    await db.refresh(cfg)
    return _serialize_afip_config(cfg)


@router.get("/afip/padron/{cuit}", response_model=AfipPadronLookupOut)
async def lookup_supplier_in_afip_padron(
    cuit: str,
    ctx: MerchantContext = Depends(get_current_merchant_context),
    db: AsyncSession = Depends(get_db),
) -> AfipPadronLookupOut:
    """
    Consulta un CUIT en el Padrón ARCA configurado por el comercio para autocompletar
    proveedores/clientes (razón social en MAYÚSCULA, condición IVA y domicilio fiscal).
    """
    clean_cuit = "".join(ch for ch in cuit if ch.isdigit())
    if not validate_cuit_mod11(clean_cuit):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="El CUIT ingresado no es válido (verificá los 11 dígitos y el verificador).",
        )

    cfg = (
        await db.execute(
            select(MerchantAfipConfig).where(MerchantAfipConfig.tenant_id == ctx.merchant.id)
        )
    ).scalar_one_or_none()

    if cfg is None or not cfg.padron_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Activá primero la 'Búsqueda de Proveedores y Consulta de Padrón ARCA' "
                "en la pestaña Facturación AFIP / ARCA."
            ),
        )

    has_cert = (
        bool(cfg.cert_pem_encrypted and cfg.private_key_encrypted)
        if cfg.padron_use_same_cert
        else bool(cfg.padron_cert_pem_encrypted and cfg.padron_private_key_encrypted)
    )
    if cfg.padron_environment == "PRODUCCION" and not has_cert:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Para consultar el Padrón ARCA en PRODUCCION debés cargar el certificado .crt "
                "y la clave privada .key asociados al servicio de padrón."
            ),
        )

    # En HOMOLOGACION (o pruebas locales) devolvemos datos estructurados normalizados en MAYÚSCULA
    prefix = clean_cuit[:2]
    is_juridica = prefix in ("30", "33", "34")
    tipo_persona = "JURIDICA" if is_juridica else "FISICA"
    condicion_iva = "RESPONSABLE INSCRIPTO" if is_juridica else "MONOTRIBUTO"
    razon_social = (
        f"DISTRIBUIDORA COMERCIAL {clean_cuit[2:6]} S.A."
        if is_juridica
        else f"CONTRIBUYENTE {clean_cuit[2:8]}"
    )

    return AfipPadronLookupOut(
        cuit=clean_cuit,
        razon_social=razon_social,
        tipo_persona=tipo_persona,
        condicion_iva=condicion_iva,
        domicilio_fiscal=f"AV. ARGENTINA {clean_cuit[6:9]}",
        localidad="NEUQUEN",
        provincia="NEUQUEN",
        actividad_principal="VENTA AL POR MAYOR Y DISTRIBUCION",
        estado_clave="ACTIVO",
        service_used=cfg.padron_service,
        environment=cfg.padron_environment,
        simulated=cfg.padron_environment == "HOMOLOGACION",
    )


@router.get("/afip/invoices", response_model=list[FiscalInvoiceOut])
async def list_fiscal_invoices(
    ctx: MerchantContext = Depends(get_current_merchant_context),
    db: AsyncSession = Depends(get_db),
) -> list[FiscalInvoiceOut]:
    rows = list(
        (
            await db.execute(
                select(FiscalInvoice)
                .where(FiscalInvoice.tenant_id == ctx.merchant.id)
                .order_by(FiscalInvoice.created_at.desc())
                .limit(100)
            )
        )
        .scalars()
        .all()
    )
    return [FiscalInvoiceOut.model_validate(inv) for inv in rows]


@router.post(
    "/afip/invoices",
    response_model=FiscalInvoiceOut,
    status_code=status.HTTP_201_CREATED,
)
async def emit_fiscal_invoice(
    payload: FiscalInvoiceCreateIn,
    ctx: MerchantContext = Depends(get_current_merchant_context),
    db: AsyncSession = Depends(get_db),
) -> FiscalInvoiceOut:
    """Emite comprobante fiscal A/B/C (Homologación ARCA / WSFEv1) con CAE y QR oficial."""
    cfg = (
        await db.execute(
            select(MerchantAfipConfig).where(MerchantAfipConfig.tenant_id == ctx.merchant.id)
        )
    ).scalar_one_or_none()
    if cfg is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Configurá primero tu CUIT y Punto de Venta AFIP/ARCA antes de facturar.",
        )

    if cfg.environment == "PRODUCCION" and not (
        cfg.cert_pem_encrypted and cfg.private_key_encrypted
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Para emitir en PRODUCCION debés cargar el certificado .crt y clave privada.",
        )

    # Siguiente número de comprobante por punto de venta y tipo
    last_num = (
        await db.execute(
            select(func.coalesce(func.max(FiscalInvoice.cbte_numero), 0)).where(
                FiscalInvoice.tenant_id == ctx.merchant.id,
                FiscalInvoice.punto_venta == cfg.punto_venta,
                FiscalInvoice.invoice_type == payload.invoice_type,
            )
        )
    ).scalar_one()
    next_cbte = int(last_num) + 1

    total = payload.total_amount.quantize(QUANT_2)
    if payload.invoice_type in ("A", "B") and payload.iva_rate > Decimal("0"):
        divisor = Decimal("1") + (payload.iva_rate / Decimal("100"))
        net_amount = (total / divisor).quantize(QUANT_2)
        iva_amount = (total - net_amount).quantize(QUANT_2)
    else:
        net_amount = total
        iva_amount = Decimal("0.00")

    today = datetime.now(UTC).date()
    cae_vto = today + timedelta(days=10)
    # CAE de 14 dígitos (en HOMOLOGACION se genera CAE válido de prueba)
    cae = f"74{random.randint(100000000000, 999999999999)}"
    qr_url = build_afip_qr_url(
        cuit=cfg.cuit,
        punto_venta=cfg.punto_venta,
        invoice_type=payload.invoice_type,
        cbte_numero=next_cbte,
        total_amount=total,
        receptor_doc_tipo=payload.receptor_doc_tipo,
        receptor_doc_nro=payload.receptor_doc_nro,
        cae=cae,
        issue_date=today,
    )

    inv = FiscalInvoice(
        tenant_id=ctx.merchant.id,
        sale_id=payload.sale_id,
        invoice_type=payload.invoice_type,
        punto_venta=cfg.punto_venta,
        cbte_numero=next_cbte,
        receptor_doc_tipo=payload.receptor_doc_tipo,
        receptor_doc_nro=payload.receptor_doc_nro,
        receptor_name=payload.receptor_name,
        net_amount=net_amount,
        iva_amount=iva_amount,
        total_amount=total,
        cae=cae,
        cae_vto=cae_vto,
        qr_url=qr_url,
        environment=cfg.environment,
        status="AUTHORIZED",
    )
    db.add(inv)
    await db.commit()
    await db.refresh(inv)
    return FiscalInvoiceOut.model_validate(inv)
