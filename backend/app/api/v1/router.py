from fastapi import APIRouter

from app.modules.auth.router import router as auth_router
from app.modules.catalog.router import router as catalog_router
from app.modules.consumer_search.router import router as consumer_search_router
from app.modules.geo.router import router as geo_router
from app.modules.inventory.router import pos_inventory_router
from app.modules.inventory.router import router as inventory_router
from app.modules.memberships.router import router as memberships_router
from app.modules.merchants.router import router as merchants_router
from app.modules.payments_mp.router import public_mp_router
from app.modules.payments_mp.router import router as payments_mp_router
from app.modules.quotes.router import router as quotes_router
from app.modules.reviews.router import router as reviews_router
from app.modules.sales.router import router as sales_router
from app.modules.subscriptions.router import router as subscriptions_router
from app.modules.supplier_import.router import router as supplier_import_router
from app.routers.admin_system import router as admin_system_router
from app.routers.catalog_autocomplete import router as catalog_autocomplete_router
from app.routers.consumer_feedback import router as consumer_feedback_router
from app.routers.dbadmin import router as dbadmin_router
from app.routers.moderation import router as moderation_router
from app.routers.tenant_erp import router as tenant_erp_router
from app.routers.tenant_kardex import router as tenant_kardex_router
from app.routers.tenant_price_adjustments import router as tenant_price_adjustments_router

api_router = APIRouter()
api_router.include_router(auth_router)
api_router.include_router(catalog_router)
api_router.include_router(catalog_autocomplete_router)
api_router.include_router(supplier_import_router)
api_router.include_router(tenant_price_adjustments_router)
api_router.include_router(tenant_kardex_router)
api_router.include_router(moderation_router)
api_router.include_router(dbadmin_router)
api_router.include_router(consumer_feedback_router)
api_router.include_router(tenant_erp_router)
api_router.include_router(admin_system_router)
api_router.include_router(merchants_router)
api_router.include_router(inventory_router)
api_router.include_router(pos_inventory_router)
api_router.include_router(quotes_router)
api_router.include_router(sales_router)
api_router.include_router(payments_mp_router)
api_router.include_router(public_mp_router)
api_router.include_router(subscriptions_router)
api_router.include_router(memberships_router)
api_router.include_router(reviews_router)
api_router.include_router(consumer_search_router)
api_router.include_router(geo_router)
