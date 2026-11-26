"""Router FastAPI para Importación Masiva de Listas de Proveedores (Preview + Commit)."""

import json
from decimal import Decimal
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import MerchantContext, require_merchant_supervisor
from app.modules.supplier_import import service
from app.modules.supplier_import.parser import build_template_xlsx_bytes
from app.modules.supplier_import.pricing import RoundingMode
from app.modules.supplier_import.schemas import (
    ImportCommitRequest,
    ImportCommitResponse,
    ImportHistoryItemOut,
    ImportOptionsSchema,
    ImportPreviewResponse,
    StockMode,
)

router = APIRouter(
    prefix="/tenant/catalog/import",
    tags=["Importación Masiva de Listas de Proveedores"],
)


@router.post("/preview", response_model=ImportPreviewResponse)
async def preview_supplier_import(
    file: UploadFile = File(..., description="Archivo Excel (.xlsx/.xls) o CSV del proveedor"),
    column_mapping: str | None = Form(
        default=None,
        description='JSON opcional de mapeo, ej. {"barcode":"Codigo EAN","cost_price":"Costo"}',
    ),
    cost_includes_iva: bool = Form(default=True),
    iva_rate: Decimal = Form(default=Decimal("21.0")),
    default_margin_percent: Decimal | None = Form(default=None),
    rounding_mode: RoundingMode = Form(default="none"),
    stock_mode: StockMode = Form(default="ignore"),
    ctx: MerchantContext = Depends(require_merchant_supervisor),
    db: AsyncSession = Depends(get_db),
) -> ImportPreviewResponse:
    """Etapa A: sube la lista del proveedor, calcula precios/IVA/margen y cruza en 3 vías."""
    content = await file.read()
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="El archivo está vacío."
        )
    if len(content) > 15 * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="El archivo supera el límite máximo de 15 MB.",
        )

    parsed_mapping: dict[str, str] | None = None
    if column_mapping and column_mapping.strip():
        try:
            loaded = json.loads(column_mapping)
            if not isinstance(loaded, dict):
                raise ValueError
            parsed_mapping = {str(k): str(v) for k, v in loaded.items() if v}
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="column_mapping debe ser un objeto JSON válido.",
            ) from None

    options = ImportOptionsSchema(
        cost_includes_iva=cost_includes_iva,
        iva_rate=iva_rate,
        default_margin_percent=default_margin_percent,
        rounding_mode=rounding_mode,
        stock_mode=stock_mode,
    )

    return await service.create_import_preview(
        db,
        ctx,
        filename=file.filename or "lista_proveedor.csv",
        content=content,
        explicit_mapping=parsed_mapping,
        options=options,
    )


@router.post("/{batch_id}/commit", response_model=ImportCommitResponse)
async def commit_supplier_import(
    batch_id: UUID,
    payload: ImportCommitRequest,
    ctx: MerchantContext = Depends(require_merchant_supervisor),
    db: AsyncSession = Depends(get_db),
) -> ImportCommitResponse:
    """Etapa B: ejecuta de forma atómica el alta/actualización de precios, stock y Kardex."""
    return await service.commit_import_batch(db, ctx, batch_id, payload)


@router.get("/template")
async def download_supplier_template(
    _: MerchantContext = Depends(require_merchant_supervisor),
) -> Response:
    """Descarga plantilla .xlsx lista para cargar listas de proveedores en Argentina."""
    data = build_template_xlsx_bytes()
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": (
                'attachment; filename="plantilla_lista_proveedor_dondecompro.xlsx"'
            )
        },
    )


@router.get("/history", response_model=list[ImportHistoryItemOut])
async def get_supplier_import_history(
    limit: int = Query(default=30, ge=1, le=100),
    ctx: MerchantContext = Depends(require_merchant_supervisor),
    db: AsyncSession = Depends(get_db),
) -> list[ImportHistoryItemOut]:
    """Historial de listas de proveedores importadas por el comercio."""
    return await service.list_import_history(db, ctx.merchant.id, limit=limit)


@router.get("/history/{batch_id}/errors.csv")
async def download_batch_error_report(
    batch_id: UUID,
    ctx: MerchantContext = Depends(require_merchant_supervisor),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Descarga reporte CSV con filas omitidas o con advertencias de un lote."""
    csv_text = await service.build_batch_error_report_csv(db, ctx.merchant.id, batch_id)
    return Response(
        content=csv_text.encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="errores_lote_{batch_id}.csv"'
        },
    )
