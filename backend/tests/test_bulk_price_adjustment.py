"""Tests unitarios y de integración para Remarcación Masiva de Precios por Porcentaje."""

from __future__ import annotations

import os
from decimal import Decimal

import httpx
import pytest

from app.services.bulk_price_adjustment import (
    apply_rounding,
    calculate_adjusted_prices,
    compute_sale_diff,
)

BASE_URL = os.getenv("TEST_API_BASE_URL", "http://localhost:8000/api/v1")


# ==============================================================================
# TESTS UNITARIOS: DECIMAL, REDONDEO $10/$50/$100, SALE_PRICE Y COST_PRICE
# ==============================================================================


@pytest.mark.parametrize(
    ("amount", "mode", "expected"),
    [
        (Decimal("1633.50"), "none", Decimal("1633.50")),
        (Decimal("1633.50"), "round_10", Decimal("1630.00")),
        (Decimal("1635.00"), "round_10", Decimal("1640.00")),
        (Decimal("1625.00"), "round_50", Decimal("1650.00")),
        (Decimal("1624.99"), "round_50", Decimal("1600.00")),
        (Decimal("1650.00"), "round_100", Decimal("1700.00")),
        (Decimal("1649.99"), "round_100", Decimal("1600.00")),
    ],
)
def test_apply_rounding_decimal_half_up(
    amount: Decimal, mode: str, expected: Decimal
) -> None:
    assert apply_rounding(amount, mode) == expected  # type: ignore[arg-type]


def test_calculate_adjusted_prices_sale_and_cost_modes() -> None:
    # 1. Aumento +12.5% sobre sale_price con redondeo a $50
    new_cost, new_sale, ok = calculate_adjusted_prices(
        previous_cost=Decimal("1000.00"),
        previous_sale=Decimal("1500.00"),
        percentage=Decimal("12.5"),
        apply_to="sale_price",
        rounding_mode="round_50",
    )
    assert ok is True
    assert new_cost == Decimal("1000.00")
    # 1500 * 1.125 = 1687.50 -> round_50 = 1700.00
    assert new_sale == Decimal("1700.00")
    diff_amt, diff_pct = compute_sale_diff(Decimal("1500.00"), new_sale)
    assert diff_amt == Decimal("200.00")
    assert diff_pct == Decimal("13.33")

    # 2. Descuento -8% sobre sale_price con redondeo a $100
    _, disc_sale, ok2 = calculate_adjusted_prices(
        previous_cost=Decimal("1000.00"),
        previous_sale=Decimal("2000.00"),
        percentage=Decimal("-8.0"),
        apply_to="sale_price",
        rounding_mode="round_100",
    )
    assert ok2 is True
    # 2000 * 0.92 = 1840 -> round_100 = 1800.00
    assert disc_sale == Decimal("1800.00")

    # 3. Aumento +10% sobre cost_price manteniendo margen actual (1500/1000 = 1.5x)
    c_new, s_new, ok3 = calculate_adjusted_prices(
        previous_cost=Decimal("1000.00"),
        previous_sale=Decimal("1500.00"),
        percentage=Decimal("10.0"),
        apply_to="cost_price",
        target_margin_percent=None,
        rounding_mode="round_50",
    )
    assert ok3 is True
    assert c_new == Decimal("1100.00")
    # 1100 * 1.5 = 1650.00
    assert s_new == Decimal("1650.00")

    # 4. Aumento +10% sobre cost_price con target_margin_percent=40% y redondeo $100
    c_new2, s_new2, ok4 = calculate_adjusted_prices(
        previous_cost=Decimal("1000.00"),
        previous_sale=Decimal("1500.00"),
        percentage=Decimal("10.0"),
        apply_to="cost_price",
        target_margin_percent=Decimal("40.0"),
        rounding_mode="round_100",
    )
    assert ok4 is True
    assert c_new2 == Decimal("1100.00")
    # 1100 * 1.40 = 1540 -> round_100 = 1500.00
    assert s_new2 == Decimal("1500.00")


# ==============================================================================
# TEST DE INTEGRACIÓN E2E: PREVIEW -> COMMIT -> HISTORY -> REVERT
# ==============================================================================


def test_e2e_bulk_price_preview_commit_history_and_revert() -> None:
    with httpx.Client(timeout=15.0) as client:
        login = client.post(
            f"{BASE_URL}/auth/login",
            json={"email": "pruebacomercio@dondecompro.app", "password": "123456"},
        )
        assert login.status_code == 200, login.text
        token = login.json()["access_token"]

        mine = client.get(
            f"{BASE_URL}/merchants/mine", headers={"Authorization": f"Bearer {token}"}
        )
        assert mine.status_code == 200
        merchant_id = mine.json()[0]["id"]
        headers = {"Authorization": f"Bearer {token}", "X-Merchant-ID": merchant_id}

        # Tomar los precios actuales del comercio para contrastar antes y después
        prods_before = {
            p["id"]: Decimal(str(p["sale_price"]))
            for p in client.get(f"{BASE_URL}/merchant/catalog/products", headers=headers).json()
            if p.get("sale_price") is not None and p.get("is_available")
        }
        assert len(prods_before) >= 1

        # 1. PREVIEW (+15% sobre sale_price con redondeo a $50)
        prev_res = client.post(
            f"{BASE_URL}/tenant/prices/bulk-adjust/preview",
            headers=headers,
            json={
                "percentage": "15.00",
                "apply_to": "sale_price",
                "rounding_mode": "round_50",
                "only_active": True,
            },
        )
        assert prev_res.status_code == 200, prev_res.text
        prev = prev_res.json()
        assert prev["status"] == "PREVIEW"
        assert prev["affected_count"] >= 1
        batch_id = prev["batch_id"]

        sample_item = prev["items"][0]
        sample_pid = sample_item["product_id"]
        expected_new_sale = Decimal(str(sample_item["new_sale_price"]))
        original_sale = Decimal(str(sample_item["previous_sale_price"]))
        assert original_sale == prods_before[sample_pid]

        # 2. COMMIT atómico (FOR UPDATE)
        commit_res = client.post(
            f"{BASE_URL}/tenant/prices/bulk-adjust/{batch_id}/commit",
            headers=headers,
        )
        assert commit_res.status_code == 200, commit_res.text
        cm = commit_res.json()
        assert cm["status"] == "COMMITTED"
        assert cm["affected_count"] == prev["affected_count"]

        # Verificar que el precio realmente cambió en el inventario del comercio
        prods_after_commit = {
            p["id"]: Decimal(str(p["sale_price"]))
            for p in client.get(f"{BASE_URL}/merchant/catalog/products", headers=headers).json()
            if p.get("sale_price") is not None
        }
        assert prods_after_commit[sample_pid] == expected_new_sale

        # 3. HISTORY debe listar el lote COMMITTED
        hist_res = client.get(
            f"{BASE_URL}/tenant/prices/bulk-adjust/history?limit=10&offset=0",
            headers=headers,
        )
        assert hist_res.status_code == 200, hist_res.text
        hist = hist_res.json()
        assert any(
            h["batch_id"] == batch_id and h["status"] == "COMMITTED" for h in hist["items"]
        )

        # 4. REVERT atómico -> debe restaurar exactamente el precio original
        rev_res = client.post(
            f"{BASE_URL}/tenant/prices/bulk-adjust/{batch_id}/revert",
            headers=headers,
        )
        assert rev_res.status_code == 200, rev_res.text
        rev = rev_res.json()
        assert rev["status"] == "REVERTED"
        assert rev["reverted_count"] == cm["affected_count"]

        prods_after_revert = {
            p["id"]: Decimal(str(p["sale_price"]))
            for p in client.get(f"{BASE_URL}/merchant/catalog/products", headers=headers).json()
            if p.get("sale_price") is not None
        }
        assert prods_after_revert[sample_pid] == original_sale

        # Re-intentar revert sobre un lote ya REVERTED debe devolver 409 Conflict
        rev_again = client.post(
            f"{BASE_URL}/tenant/prices/bulk-adjust/{batch_id}/revert",
            headers=headers,
        )
        assert rev_again.status_code == 409
