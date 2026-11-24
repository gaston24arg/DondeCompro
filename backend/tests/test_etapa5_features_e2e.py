"""Tests E2E y de Seguridad (Etapa 5): Rate limiting, headers, Rubros N:M, Staff y Membresías."""

from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.core.config import Settings, settings
from app.core.rate_limit import enforce_rate_limit
from app.modules.payments_mp.service import verify_mp_webhook_signature

BASE_URL = "http://localhost:8000/api/v1"


# =====================================================================
# 1. PRUEBAS DE SEGURIDAD (ejecutan siempre en memoria, sin depender de Docker)
# =====================================================================


def test_production_config_rejects_default_secrets() -> None:
    """Impide arrancar en producción con secretos por defecto o DEBUG=True."""
    with pytest.raises(ValueError, match="DEBUG"):
        Settings(ENVIRONMENT="production", DEBUG=True)

    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        Settings(ENVIRONMENT="production", DEBUG=False)

    with pytest.raises(ValueError, match="MP_TOKEN_ENCRYPTION_KEY"):
        Settings(
            ENVIRONMENT="production",
            DEBUG=False,
            JWT_SECRET_KEY="A" * 48,
            MP_TOKEN_ENCRYPTION_KEY="",
        )

    with pytest.raises(ValueError, match="MP_WEBHOOK_SECRET"):
        Settings(
            ENVIRONMENT="production",
            DEBUG=False,
            JWT_SECRET_KEY="A" * 48,
            MP_TOKEN_ENCRYPTION_KEY="custom_non_dev_fernet_key_placeholder_32b=",
            MP_WEBHOOK_SECRET="",
        )


@pytest.mark.asyncio
async def test_rate_limiter_blocks_after_max_requests() -> None:
    """Verifica que el rate limiter bloquee con 429 y Retry-After al superar el umbral."""
    scope_id = f"test_rl_{uuid4().hex[:8]}"
    req = Request({"type": "http", "headers": [], "client": ("127.0.0.88", 55555)})

    for _ in range(3):
        await enforce_rate_limit(
            req, scope=scope_id, max_requests=3, window_seconds=60, identifier="user@test.app"
        )

    with pytest.raises(HTTPException) as exc_info:
        await enforce_rate_limit(
            req, scope=scope_id, max_requests=3, window_seconds=60, identifier="user@test.app"
        )

    assert exc_info.value.status_code == 429
    assert exc_info.value.headers is not None
    assert "Retry-After" in exc_info.value.headers


def test_mp_webhook_signature_mandatory_in_production() -> None:
    """En staging/production, un webhook sin MP_WEBHOOK_SECRET debe responder 503."""
    orig_env = settings.ENVIRONMENT
    orig_secret = settings.MP_WEBHOOK_SECRET
    try:
        settings.ENVIRONMENT = "production"
        settings.MP_WEBHOOK_SECRET = ""
        with pytest.raises(HTTPException) as exc_info:
            verify_mp_webhook_signature(b'{"id":"1"}', None)
        assert exc_info.value.status_code == 503
    finally:
        settings.ENVIRONMENT = orig_env
        settings.MP_WEBHOOK_SECRET = orig_secret


# =====================================================================
# 2. PRUEBAS E2E CONTRA LA API EN VIVO (se omiten si localhost:8000 no está arriba)
# =====================================================================


@pytest.mark.asyncio
async def test_etapa5_live_security_headers_payout_and_billing() -> None:
    """Valida cabeceras HTTP de seguridad, cuenta receptora Admin, rubros y débito automático."""
    try:
        async with httpx.AsyncClient(timeout=5.0) as probe:
            health = await probe.get("http://localhost:8000/health")
    except httpx.ConnectError:
        pytest.skip("Backend no está corriendo en localhost:8000 (Docker apagado).")

    assert health.status_code == 200
    assert health.headers.get("x-content-type-options") == "nosniff"
    assert health.headers.get("x-frame-options") == "DENY"
    assert health.headers.get("referrer-policy") == "strict-origin-when-cross-origin"

    async with httpx.AsyncClient(base_url=BASE_URL, timeout=15.0) as client:
        # 1. Cuenta receptora pública y admin
        pub_payout = await client.get("/memberships/payout-info")
        assert pub_payout.status_code == 200
        assert "account_holder_name" in pub_payout.json()

        admin_login = await client.post(
            "/auth/login",
            json={"email": settings.SEED_ADMIN_EMAIL, "password": settings.SEED_ADMIN_PASSWORD},
        )
        assert admin_login.status_code == 200, admin_login.text
        admin_tokens = admin_login.json()
        admin_headers = {"Authorization": f"Bearer {admin_tokens['access_token']}"}

        # Verificar refresh token funciona
        refreshed = await client.post(
            "/auth/refresh", json={"refresh_token": admin_tokens["refresh_token"]}
        )
        assert refreshed.status_code == 200
        assert "access_token" in refreshed.json()

        # Consultar config de cuenta de cobro como Admin Global
        admin_payout = await client.get("/admin/payout-config", headers=admin_headers)
        assert admin_payout.status_code == 200
        assert "has_mp_access_token" in admin_payout.json()

        # 2. Rubros disponibles
        rubros_resp = await client.get("/catalog/rubros")
        assert rubros_resp.status_code == 200
        rubros = rubros_resp.json()
        assert len(rubros) >= 1

        # 3. Comercio demo: forma de pago con débito automático (PCI-safe)
        m_login = await client.post(
            "/auth/login",
            json={"email": "comercio.nqn@dondecompro.app", "password": "Neuquen1234!"},
        )
        if m_login.status_code != 200:
            pytest.skip("Comercio demo no sembrado en la base actual.")

        m_auth = {"Authorization": f"Bearer {m_login.json()['access_token']}"}
        mine = (await client.get("/merchants/mine", headers=m_auth)).json()
        assert len(mine) >= 1
        merchant_id = mine[0]["id"]
        m_headers = {**m_auth, "X-Merchant-ID": merchant_id}

        # Guardar tarjeta de débito PCI-safe con débito automático
        bm_resp = await client.put(
            "/merchant/memberships/payment-method",
            headers=m_headers,
            json={
                "method_type": "DEBIT_CARD",
                "auto_debit_enabled": True,
                "billing_cycle": "MONTHLY",
                "card_brand": "Visa",
                "card_last4": "4242",
                "card_holder_name": "Comercio Neuquen Test",
                "card_exp_month": 12,
                "card_exp_year": 2028,
            },
        )
        assert bm_resp.status_code == 200, bm_resp.text
        bm_data = bm_resp.json()
        assert bm_data["method_type"] == "DEBIT_CARD"
        assert bm_data["card_last4"] == "4242"
        assert bm_data["auto_debit_enabled"] is True

        # Verificar listado de catálogo maestro filtrado por rubros del comercio
        avail_prods = await client.get(
            "/merchant/catalog/available-master-products?limit=20", headers=m_headers
        )
        assert avail_prods.status_code == 200
