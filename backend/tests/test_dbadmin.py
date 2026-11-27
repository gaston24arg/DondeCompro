"""Pruebas de permisos del nuevo perfil DBAdmin (acceso catálogo/comercios, sin acceso a pagos)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.core.dependencies import require_db_admin_or_global_admin, require_global_admin
from app.routers.dbadmin import DbAdminMerchantOut
from app.shared.enums import GlobalRole


@pytest.mark.asyncio
async def test_dbadmin_role_permissions_matrix() -> None:
    db_admin_user = SimpleNamespace(global_role=GlobalRole.DB_ADMIN)
    global_admin_user = SimpleNamespace(global_role=GlobalRole.GLOBAL_ADMIN)
    merchant_user = SimpleNamespace(global_role=GlobalRole.MERCHANT)

    # DB_ADMIN y GLOBAL_ADMIN pueden entrar a endpoints DBAdmin / Catálogo
    assert await require_db_admin_or_global_admin(db_admin_user) is db_admin_user
    assert await require_db_admin_or_global_admin(global_admin_user) is global_admin_user

    # MERCHANT es rechazado en DBAdmin
    with pytest.raises(HTTPException) as exc_m:
        await require_db_admin_or_global_admin(merchant_user)
    assert exc_m.value.status_code == 403

    # DB_ADMIN es rechazado en endpoints exclusivos de GLOBAL_ADMIN (pagos, payout, membresías)
    with pytest.raises(HTTPException) as exc_d:
        await require_global_admin(db_admin_user)
    assert exc_d.value.status_code == 403


def test_dbadmin_merchant_schema_excludes_payment_secrets() -> None:
    fields = set(DbAdminMerchantOut.model_fields.keys())
    forbidden = {
        "mp_access_token",
        "cbu_cvu",
        "card_last4",
        "owner_email",
        "mp_public_key",
        "billing_method",
    }
    assert fields.isdisjoint(forbidden)
