"""Tests E2E completos de Etapas 2, 3 y 4: POS, Stock, Presupuestos, MP, Planes y Reseñas."""

from decimal import Decimal
from uuid import uuid4

import httpx
import pytest

BASE_URL = "http://localhost:8000/api/v1"


@pytest.mark.asyncio
async def test_etapas_2_3_4_pos_mp_subscriptions_reviews():
    suffix = str(uuid4())[:8]

    async with httpx.AsyncClient(base_url=BASE_URL, timeout=15.0) as client:
        # 1. Registrar dueño de comercio y consumidor
        merchant_email = f"pos_owner_{suffix}@comercios.app"
        consumer_email = f"comprador_{suffix}@consumidores.app"

        assert (
            await client.post(
                "/auth/register",
                json={
                    "email": merchant_email,
                    "password": "Password123!",
                    "full_name": "Laura Comercio",
                    "role": "MERCHANT",
                },
            )
        ).status_code == 201
        assert (
            await client.post(
                "/auth/register",
                json={
                    "email": consumer_email,
                    "password": "Password123!",
                    "full_name": "Martín Comprador",
                    "role": "CONSUMER",
                },
            )
        ).status_code == 201

        m_token = (
            await client.post(
                "/auth/login",
                json={"email": merchant_email, "password": "Password123!"},
            )
        ).json()["access_token"]
        c_token = (
            await client.post(
                "/auth/login",
                json={"email": consumer_email, "password": "Password123!"},
            )
        ).json()["access_token"]

        m_auth = {"Authorization": f"Bearer {m_token}"}
        c_auth = {"Authorization": f"Bearer {c_token}"}

        # 2. Crear comercio inicialmente en modo DIRECTORY
        r_m = await client.post(
            "/merchants",
            headers=m_auth,
            json={
                "business_name": f"Corralón POS {suffix}",
                "address_text": "Av. Rivadavia 3500",
                "city": "CABA",
                "province": "Buenos Aires",
                "latitude": -34.6115,
                "longitude": -58.4165,
                "whatsapp_number": "+5491133339999",
                "operating_mode": "DIRECTORY",
                "show_prices": True,
            },
        )
        assert r_m.status_code == 201, r_m.text
        merchant_id = r_m.json()["id"]
        m_headers = {**m_auth, "X-Merchant-ID": merchant_id}

        # Verificar feature gating: en modo DIRECTORY no puede usar POS
        r_blocked = await client.get("/merchant/sales", headers=m_headers)
        assert r_blocked.status_code == 403

        # 3. Suscripciones: listar planes y subir a POS_FULL
        plans = (await client.get("/subscriptions/plans")).json()
        assert any(p["code"] == "POS_FULL" for p in plans)

        r_up = await client.post(
            "/merchant/subscription/change-plan",
            headers=m_headers,
            json={"plan_code": "POS_FULL"},
        )
        assert r_up.status_code == 200, r_up.text
        assert r_up.json()["plan"]["code"] == "POS_FULL"

        # 4. Seleccionar 1 producto y 1 servicio del catálogo maestro
        prods = (await client.get("/catalog/products")).json()
        svcs = (await client.get("/catalog/services")).json()
        cemento_master_id = next(p["id"] for p in prods if "Cemento" in p["name"])
        elec_master_id = next(s["id"] for s in svcs if "Eléctrica" in s["name"])

        r_mp = await client.post(
            "/merchant/catalog/products/bulk-select",
            headers=m_headers,
            json={
                "items": [
                    {
                        "master_product_id": cemento_master_id,
                        "sale_price": "10000.00",
                        "cost_price": "7000.00",
                        "stock_qty": "10",
                        "min_stock_alert": "5",
                        "track_stock": True,
                    }
                ]
            },
        )
        assert r_mp.status_code == 200, r_mp.text
        mp_id = r_mp.json()[0]["id"]

        r_ms = await client.post(
            "/merchant/catalog/services/bulk-select",
            headers=m_headers,
            json={
                "items": [
                    {
                        "master_service_id": elec_master_id,
                        "price": "25000.00",
                        "price_type": "FIXED",
                    }
                ]
            },
        )
        assert r_ms.status_code == 200, r_ms.text
        ms_id = r_ms.json()[0]["id"]

        # 5. Ajuste de stock (+5 ingreso) y actualización masiva de precios (+10% redondeado a 100)
        r_adj = await client.post(
            "/merchant/inventory/stock/adjust",
            headers=m_headers,
            json={
                "merchant_product_id": mp_id,
                "movement_type": "IN_PURCHASE",
                "qty": "5",
                "notes": "Compra proveedor",
            },
        )
        assert r_adj.status_code == 201, r_adj.text
        assert Decimal(r_adj.json()["balance_after"]) == Decimal("15.000")

        r_bulk = await client.post(
            "/merchant/inventory/prices/bulk-update",
            headers=m_headers,
            json={"target": "PRODUCT", "percent_delta": "10", "round_to": 100},
        )
        assert r_bulk.status_code == 200, r_bulk.text
        assert r_bulk.json()["updated_products"] == 1

        # 6. Presupuesto mixto (2 bolsas cemento a $11000 + 1 servicio + flete custom) -> convertir
        r_q = await client.post(
            "/merchant/quotes",
            headers=m_headers,
            json={
                "customer_name": "Martín Comprador",
                "customer_phone": "+5491166667777",
                "items": [
                    {"item_kind": "PRODUCT", "merchant_product_id": mp_id, "qty": "2"},
                    {"item_kind": "SERVICE", "merchant_service_id": ms_id, "qty": "1"},
                    {
                        "item_kind": "CUSTOM",
                        "custom_name": "Flete local",
                        "qty": "1",
                        "unit_price": "3000.00",
                    },
                ],
            },
        )
        assert r_q.status_code == 201, r_q.text
        quote = r_q.json()
        assert Decimal(quote["total_amount"]) == Decimal("50000.00")
        assert "wa.me/5491166667777" in quote["whatsapp_share_url"]

        r_conv = await client.post(
            f"/merchant/quotes/{quote['id']}/convert-to-sale",
            headers=m_headers,
            json={"payments": [{"method": "CASH", "amount": "20000.00"}]},
        )
        assert r_conv.status_code == 200, r_conv.text
        sale = r_conv.json()
        assert sale["status"] == "PARTIALLY_PAID"
        assert Decimal(sale["balance_due"]) == Decimal("30000.00")
        review_token = sale["review_token"]

        # Stock debe haber bajado de 15 a 13
        prods_after = (await client.get("/merchant/catalog/products", headers=m_headers)).json()
        assert Decimal(prods_after[0]["stock_qty"]) == Decimal("13.000")

        # 7. Mercado Pago: OAuth callback sandbox -> QR ($15000) + Point ($15000) -> Webhooks
        oauth_info = (await client.get("/merchant/payments/mp/oauth/url", headers=m_headers)).json()
        r_cb = await client.get(
            "/payments/mp/oauth/callback",
            params={"code": "DEV_AUTH_CODE", "state": oauth_info["state"]},
        )
        assert r_cb.status_code == 200, r_cb.text
        assert r_cb.json()["is_connected"] is True

        r_qr = await client.post(
            "/merchant/payments/mp/qr",
            headers=m_headers,
            json={"sale_id": sale["id"], "amount": "15000.00"},
        )
        assert r_qr.status_code == 201, r_qr.text
        qr_ref = r_qr.json()["mp_external_reference"]

        r_pt = await client.post(
            "/merchant/payments/mp/point",
            headers=m_headers,
            json={
                "sale_id": sale["id"],
                "device_id": "PAX_A910__SMARTPOS123",
                "amount": "15000.00",
            },
        )
        assert r_pt.status_code == 201, r_pt.text
        pt_ref = r_pt.json()["mp_external_reference"]

        # Webhooks idempotentes aprueban QR y Point -> venta pasa a PAID
        wh_qr_id = f"ev-qr-{suffix}"
        r_wh1 = await client.post(
            "/webhooks/mercadopago",
            json={
                "id": wh_qr_id,
                "topic": "payment",
                "external_reference": qr_ref,
                "status": "approved",
                "data": {"payment_id": "9990001"},
            },
        )
        assert r_wh1.status_code == 200 and r_wh1.json()["status"] == "processed"

        # Reenvío duplicado del mismo webhook -> idempotencia
        r_wh1_dup = await client.post(
            "/webhooks/mercadopago",
            json={"id": wh_qr_id, "topic": "payment", "external_reference": qr_ref},
        )
        assert r_wh1_dup.json()["status"] == "already_processed"

        r_wh2 = await client.post(
            "/webhooks/mercadopago",
            json={
                "id": f"ev-pt-{suffix}",
                "topic": "point_integration_wh",
                "external_reference": pt_ref,
                "status": "approved",
                "data": {"payment_id": "9990002"},
            },
        )
        assert r_wh2.status_code == 200

        sale_paid = (await client.get(f"/merchant/sales/{sale['id']}", headers=m_headers)).json()
        assert sale_paid["status"] == "PAID"
        assert Decimal(sale_paid["balance_due"]) == Decimal("0.00")

        cols = (await client.get("/merchant/payments/mp/collections", headers=m_headers)).json()
        assert Decimal(cols["total_approved_amount"]) == Decimal("30000.00")

        # 8. Reseña verificada del consumidor usando review_token + respuesta del comercio
        r_rev = await client.post(
            "/reviews",
            headers=c_auth,
            json={
                "merchant_id": merchant_id,
                "rating": 5,
                "comment": "Excelente atención y entrega rápida.",
                "review_token": review_token,
            },
        )
        assert r_rev.status_code == 201, r_rev.text
        rev = r_rev.json()
        assert rev["is_verified_purchase"] is True

        r_reply = await client.post(
            f"/merchant/reviews/{rev['id']}/reply",
            headers=m_headers,
            json={"reply": "¡Muchas gracias Martín por tu compra!"},
        )
        assert r_reply.status_code == 200
        assert r_reply.json()["merchant_reply"] is not None

        rev_list = (await client.get(f"/merchants/{merchant_id}/reviews")).json()
        assert rev_list["review_count"] == 1
        assert Decimal(rev_list["rating_avg"]) == Decimal("5.00")
