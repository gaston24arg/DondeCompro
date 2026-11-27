"""Pruebas unitarias y de integración para ajustes manuales de stock y Kardex multi-tenant."""

from __future__ import annotations

import csv
import io
import os
import random
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException

from app.modules.inventory.kardex_schemas import StockAdjustmentItemIn
from app.services.stock_kardex import validate_quantity_for_unit_type

BASE_URL = os.getenv("TEST_API_BASE_URL", "http://localhost:8000/api/v1")


# ==============================================================================
# TESTS UNITARIOS: REGLAS DECIMAL POR TIPO DE UNIDAD Y NORMALIZACIÓN MAYÚSCULA
# ==============================================================================


@pytest.mark.parametrize("val", [Decimal("10"), Decimal("-3"), Decimal("0"), Decimal("5.0000")])
def test_validate_unidad_accepts_integers(val: Decimal) -> None:
    res = validate_quantity_for_unit_type(val, "UNIDAD")
    assert res == val.quantize(Decimal("0.0001"))


@pytest.mark.parametrize("val", [Decimal("1.5"), Decimal("-0.25"), Decimal("0.0001")])
def test_validate_unidad_rejects_decimals(val: Decimal) -> None:
    with pytest.raises(HTTPException) as exc:
        validate_quantity_for_unit_type(val, "UNIDAD")
    assert exc.value.status_code == 422


@pytest.mark.parametrize(
    ("unit", "val"),
    [
        ("LITROS", Decimal("1.5")),
        ("CENTIMETROS", Decimal("12.75")),
        ("METROS CUADRADOS", Decimal("3.2550")),
        ("GRAMOS", Decimal("250.5")),
        ("MILIGRAMOS", Decimal("0.1250")),
        ("MILILITROS", Decimal("330.25")),
    ],
)
def test_validate_decimal_units_accept_up_to_4_decimals(unit: str, val: Decimal) -> None:
    res = validate_quantity_for_unit_type(val, unit)
    assert res == val.quantize(Decimal("0.0001"))


def test_validate_rejects_more_than_4_decimals_and_non_finite() -> None:
    with pytest.raises(HTTPException) as exc1:
        validate_quantity_for_unit_type(Decimal("1.12345"), "LITROS")
    assert exc1.value.status_code == 422

    with pytest.raises(HTTPException) as exc2:
        validate_quantity_for_unit_type(Decimal("NaN"), "LITROS")
    assert exc2.value.status_code == 422


def test_schema_normalizes_reason_and_notes_uppercase() -> None:
    item = StockAdjustmentItemIn(
        product_id=uuid4(),
        mode="DELTA",
        value=Decimal("5"),
        reason_code="  merma_rotura  ",
        notes="  botellas rotas en depósito  ",
    )
    assert item.reason_code == "MERMA_ROTURA"
    assert item.notes == "BOTELLAS ROTAS EN DEPÓSITO"

    item_empty_notes = StockAdjustmentItemIn(
        product_id=uuid4(),
        mode="SET_STOCK",
        value=Decimal("0"),
        reason_code="inventario",
        notes="   ",
    )
    assert item_empty_notes.reason_code == "INVENTARIO"
    assert item_empty_notes.notes is None


# ==============================================================================
# TESTS DE INTEGRACIÓN E2E: ADJUSTMENTS, KARDEX, RANGO DE FECHAS Y EXPORT CSV
# ==============================================================================


def test_e2e_manual_adjustments_kardex_filters_and_csv_export() -> None:
    suffix = str(random.randint(100000, 999999))
    created_product_ids: list[str] = []

    with httpx.Client(timeout=20.0) as client:
        # 1. Login comercio (OWNER)
        login_res = client.post(
            f"{BASE_URL}/auth/login",
            json={"email": "pruebacomercio@dondecompro.app", "password": "123456"},
        )
        assert login_res.status_code == 200, login_res.text
        token = login_res.json()["access_token"]

        mine_res = client.get(
            f"{BASE_URL}/merchants/mine",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert mine_res.status_code == 200 and mine_res.json()
        merchant_id = mine_res.json()[0]["id"]
        headers = {"Authorization": f"Bearer {token}", "X-Merchant-ID": merchant_id}

        try:
            # 2. Obtener una categoría existente y dar de alta 2 artículos (UNIDAD y LITROS)
            cats_res = client.get(f"{BASE_URL}/catalog/categories")
            assert cats_res.status_code == 200 and cats_res.json()
            category_id = cats_res.json()[0]["id"]

            p_unit_res = client.post(
                f"{BASE_URL}/merchant/catalog/products/create-new",
                headers=headers,
                json={
                    "category_id": category_id,
                    "name": f"gaseosa test kardex {suffix}",
                    "brand": "marca test",
                    "unit_type": "unidad",
                    "sale_price": "1500.00",
                    "stock_qty": "10",
                },
            )
            assert p_unit_res.status_code in (200, 201), p_unit_res.text
            p_unit = p_unit_res.json()
            created_product_ids.append(p_unit["id"])
            assert p_unit["unit_type"] == "UNIDAD"

            p_liters_res = client.post(
                f"{BASE_URL}/merchant/catalog/products/create-new",
                headers=headers,
                json={
                    "category_id": category_id,
                    "name": f"aceite suelto kardex {suffix}",
                    "brand": "marca test",
                    "unit_type": "l",
                    "sale_price": "3200.00",
                    "stock_qty": "5.0000",
                },
            )
            assert p_liters_res.status_code in (200, 201), p_liters_res.text
            p_liters = p_liters_res.json()
            created_product_ids.append(p_liters["id"])
            assert p_liters["unit_type"] == "LITROS"

            # 3. Rechazar decimal en UNIDAD -> 422
            bad_unit = client.post(
                f"{BASE_URL}/tenant/stock/adjustments",
                headers=headers,
                json={
                    "items": [
                        {
                            "product_id": p_unit["id"],
                            "mode": "DELTA",
                            "value": "1.5",
                            "reason_code": "error_decimal",
                        }
                    ]
                },
            )
            assert bad_unit.status_code == 422

            # 4. Rechazar stock negativo cuando allow_negative_stock=False -> 409 (atomicidad)
            neg_res = client.post(
                f"{BASE_URL}/tenant/stock/adjustments",
                headers=headers,
                json={
                    "items": [
                        {
                            "product_id": p_liters["id"],
                            "mode": "DELTA",
                            "value": "1.25",
                            "reason_code": "ingreso_parcial",
                        },
                        {
                            "product_id": p_unit["id"],
                            "mode": "DELTA",
                            "value": "-50",
                            "reason_code": "egreso_excesivo",
                        },
                    ]
                },
            )
            assert neg_res.status_code == 409

            # Verificar que p_liters NO se modificó (rollback atómico)
            k_check = client.get(
                f"{BASE_URL}/tenant/stock/kardex",
                headers=headers,
                params={"product_id": p_liters["id"]},
            )
            assert k_check.status_code == 200
            assert k_check.json()["total"] == 0
            assert Decimal(k_check.json()["opening_balance"]) == Decimal("5.0000")

            # 5. Lote válido: DELTA en UNIDAD (-2 -> 8) y DELTA decimal en LITROS (+2.75 -> 7.75)
            t_before = datetime.now(UTC) - timedelta(seconds=2)
            adj1 = client.post(
                f"{BASE_URL}/tenant/stock/adjustments",
                headers=headers,
                json={
                    "items": [
                        {
                            "product_id": p_unit["id"],
                            "mode": "DELTA",
                            "value": "-2",
                            "reason_code": "merma_rotura",
                            "notes": "botellas rotas en depósito",
                        },
                        {
                            "product_id": p_liters["id"],
                            "mode": "DELTA",
                            "value": "2.7500",
                            "reason_code": "compra_granel",
                            "notes": "bidón proveedor",
                        },
                    ]
                },
            )
            assert adj1.status_code == 200, adj1.text
            body1 = adj1.json()
            assert body1["adjusted_count"] == 2
            m_unit = next(m for m in body1["movements"] if m["product_id"] == p_unit["id"])
            m_liters = next(m for m in body1["movements"] if m["product_id"] == p_liters["id"])
            assert m_unit["movement_type"] == "MANUAL_DELTA_OUT"
            assert Decimal(m_unit["previous_stock"]) == Decimal("10.0000")
            assert Decimal(m_unit["quantity_delta"]) == Decimal("-2.0000")
            assert Decimal(m_unit["resulting_stock"]) == Decimal("8.0000")
            assert m_unit["reason_code"] == "MERMA_ROTURA"
            assert m_unit["notes"] == "BOTELLAS ROTAS EN DEPÓSITO"
            assert m_unit["barcode"] is None

            assert m_liters["movement_type"] == "MANUAL_DELTA_IN"
            assert Decimal(m_liters["resulting_stock"]) == Decimal("7.7500")
            assert m_liters["unit_type"] == "LITROS"

            # 6. Segundo ajuste: SET_STOCK en LITROS a 6.2500 (delta = -1.5000)
            adj2 = client.post(
                f"{BASE_URL}/tenant/stock/adjustments",
                headers=headers,
                json={
                    "items": [
                        {
                            "product_id": p_liters["id"],
                            "mode": "SET_STOCK",
                            "value": "6.25",
                            "reason_code": "inventario_fisico",
                            "notes": "control balanza",
                        }
                    ]
                },
            )
            assert adj2.status_code == 200, adj2.text
            m_set = adj2.json()["movements"][0]
            assert m_set["movement_type"] == "MANUAL_SET_STOCK"
            assert Decimal(m_set["previous_stock"]) == Decimal("7.7500")
            assert Decimal(m_set["quantity_delta"]) == Decimal("-1.5000")
            assert Decimal(m_set["resulting_stock"]) == Decimal("6.2500")

            t_after = datetime.now(UTC) + timedelta(seconds=2)

            # 7. Consulta Kardex por product_id + rango de fechas (opening=5.0000, closing=6.2500)
            k_liters = client.get(
                f"{BASE_URL}/tenant/stock/kardex",
                headers=headers,
                params={
                    "product_id": p_liters["id"],
                    "date_from": t_before.isoformat(),
                    "date_to": t_after.isoformat(),
                },
            )
            assert k_liters.status_code == 200, k_liters.text
            kl = k_liters.json()
            assert kl["total"] == 2
            assert Decimal(kl["opening_balance"]) == Decimal("5.0000")
            assert Decimal(kl["closing_balance"]) == Decimal("6.2500")
            # Más reciente primero: MANUAL_SET_STOCK antes que MANUAL_DELTA_IN
            assert kl["items"][0]["movement_type"] == "MANUAL_SET_STOCK"
            assert kl["items"][1]["movement_type"] == "MANUAL_DELTA_IN"

            # 8. Filtros insensibles a mayúsculas/minúsculas y tildes (q, unit_type, movement_type)
            k_search = client.get(
                f"{BASE_URL}/tenant/stock/kardex",
                headers=headers,
                params={"q": "deposito", "unit_type": "unidad"},
            )
            assert k_search.status_code == 200, k_search.text
            assert any(m["product_id"] == p_unit["id"] for m in k_search.json()["items"])

            k_mt = client.get(
                f"{BASE_URL}/tenant/stock/kardex",
                headers=headers,
                params={
                    "product_id": p_liters["id"],
                    "movement_type": "manual_set_stock",
                    "unit_type": "litros",
                },
            )
            assert k_mt.status_code == 200
            assert k_mt.json()["total"] == 1

            k_bad_unit = client.get(
                f"{BASE_URL}/tenant/stock/kardex",
                headers=headers,
                params={"unit_type": "toneladas"},
            )
            assert k_bad_unit.status_code == 422

            # 9. Exportación CSV por artículo y rango de fechas
            csv_res = client.get(
                f"{BASE_URL}/tenant/stock/kardex/export",
                headers=headers,
                params={
                    "product_id": p_liters["id"],
                    "date_from": t_before.isoformat(),
                    "date_to": t_after.isoformat(),
                },
            )
            assert csv_res.status_code == 200, csv_res.text
            assert "text/csv" in csv_res.headers.get("content-type", "")
            text_csv = csv_res.content.decode("utf-8-sig")
            parsed_rows = list(csv.DictReader(io.StringIO(text_csv)))
            assert len(parsed_rows) == 2
            assert parsed_rows[0]["tipo_movimiento"] == "MANUAL_SET_STOCK"
            assert parsed_rows[0]["stock_resultante"] == "6.2500"
            assert parsed_rows[1]["tipo_movimiento"] == "MANUAL_DELTA_IN"
        finally:
            # Limpieza de artículos de prueba (CASCADE elimina sus movimientos de kardex_movements)
            for pid in created_product_ids:
                client.delete(f"{BASE_URL}/merchant/catalog/products/{pid}", headers=headers)
