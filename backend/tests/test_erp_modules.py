"""Pruebas unitarias y E2E para ERP Comercio: Compras, Cuentas Corrientes y Facturación ARCA."""

from __future__ import annotations

import base64
import json
import os
from datetime import date
from decimal import Decimal

import httpx

from app.routers.tenant_erp import build_afip_qr_url, validate_cuit_mod11

BASE_URL = os.getenv("TEST_API_BASE_URL", "http://localhost:8000/api/v1")


def test_build_afip_qr_url_decodes_valid_json() -> None:
    url = build_afip_qr_url(
        cuit="20123456789",
        punto_venta=1,
        invoice_type="C",
        cbte_numero=42,
        total_amount=Decimal("15000.50"),
        receptor_doc_tipo=99,
        receptor_doc_nro="0",
        cae="74123456789012",
        issue_date=date(2026, 11, 27),
    )
    assert url.startswith("https://www.afip.gob.ar/fe/qr/?p=")
    b64 = url.split("?p=", 1)[1]
    decoded = json.loads(base64.b64decode(b64).decode("utf-8"))
    assert decoded["cuit"] == 20123456789
    assert decoded["tipoCmp"] == 11
    assert decoded["nroCmp"] == 42
    assert decoded["importe"] == 15000.5


def test_e2e_erp_customer_accounts_and_afip_homologacion() -> None:
    with httpx.Client(timeout=15.0) as client:
        login = client.post(
            f"{BASE_URL}/auth/login",
            json={"email": "pruebacomercio@dondecompro.app", "password": "123456"},
        )
        assert login.status_code == 200
        token = login.json()["access_token"]
        mine = client.get(
            f"{BASE_URL}/merchants/mine", headers={"Authorization": f"Bearer {token}"}
        )
        mid = mine.json()[0]["id"]
        hdr = {"Authorization": f"Bearer {token}", "X-Merchant-ID": mid}

        # 1. Cuenta corriente: crear, cargar deuda, bloquear exceso límite, pagar
        acc_res = client.post(
            f"{BASE_URL}/tenant/customer-accounts",
            headers=hdr,
            json={"full_name": "cliente prueba cc", "credit_limit": "5000.00"},
        )
        assert acc_res.status_code == 201, acc_res.text
        acc = acc_res.json()
        assert acc["full_name"] == "CLIENTE PRUEBA CC"

        chg = client.post(
            f"{BASE_URL}/tenant/customer-accounts/{acc['id']}/movements",
            headers=hdr,
            json={"movement_type": "CHARGE_SALE", "amount": "3000.00"},
        )
        assert chg.status_code == 201
        assert Decimal(chg.json()["balance_after"]) == Decimal("3000.00")

        # Exceder límite de crédito -> 409
        over = client.post(
            f"{BASE_URL}/tenant/customer-accounts/{acc['id']}/movements",
            headers=hdr,
            json={"movement_type": "CHARGE_SALE", "amount": "3000.00"},
        )
        assert over.status_code == 409

        pay = client.post(
            f"{BASE_URL}/tenant/customer-accounts/{acc['id']}/movements",
            headers=hdr,
            json={"movement_type": "PAYMENT_IN", "amount": "3000.00"},
        )
        assert pay.status_code == 201
        assert Decimal(pay.json()["balance_after"]) == Decimal("0.00")

        # 2. AFIP / ARCA Homologación: configurar y emitir Factura B (desglosa IVA 21%)
        cfg = client.put(
            f"{BASE_URL}/tenant/afip/config",
            headers=hdr,
            json={
                "cuit": "20123456789",
                "punto_venta": 1,
                "iva_condition": "RESPONSABLE_INSCRIPTO",
                "environment": "HOMOLOGACION",
            },
        )
        assert cfg.status_code == 200, cfg.text

        inv = client.post(
            f"{BASE_URL}/tenant/afip/invoices",
            headers=hdr,
            json={
                "invoice_type": "B",
                "receptor_name": "juan perez",
                "total_amount": "1210.00",
                "iva_rate": "21.0",
            },
        )
        assert inv.status_code == 201, inv.text
        inv_data = inv.json()
        assert inv_data["receptor_name"] == "JUAN PEREZ"
        assert Decimal(inv_data["net_amount"]) == Decimal("1000.00")
        assert Decimal(inv_data["iva_amount"]) == Decimal("210.00")
        assert inv_data["qr_url"].startswith("https://www.afip.gob.ar/fe/qr/?p=")

        # 3. Parte 2 ARCA: Configurar Padrón y consultar CUIT de proveedor
        assert validate_cuit_mod11("30500010912") is True
        assert validate_cuit_mod11("30500010919") is False

        pad_cfg = client.put(
            f"{BASE_URL}/tenant/afip/padron-config",
            headers=hdr,
            json={
                "cuit": "20123456789",
                "padron_enabled": True,
                "padron_service": "ws_sr_constancia_inscripcion",
                "padron_environment": "HOMOLOGACION",
                "padron_use_same_cert": True,
            },
        )
        assert pad_cfg.status_code == 200, pad_cfg.text
        assert pad_cfg.json()["padron_enabled"] is True

        # CUIT inválido -> 422
        bad_cuit = client.get(f"{BASE_URL}/tenant/afip/padron/30500010919", headers=hdr)
        assert bad_cuit.status_code == 422

        # CUIT válido -> autocompleta razón social en MAYÚSCULA
        ok_cuit = client.get(f"{BASE_URL}/tenant/afip/padron/30500010912", headers=hdr)
        assert ok_cuit.status_code == 200, ok_cuit.text
        pdata = ok_cuit.json()
        assert pdata["cuit"] == "30500010912"
        assert pdata["razon_social"] == pdata["razon_social"].upper()
        assert pdata["condicion_iva"] == "RESPONSABLE INSCRIPTO"
