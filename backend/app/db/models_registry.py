"""Importa todos los modelos ORM para registrarlos en Base.metadata (Alembic y relaciones)."""

from app.modules.auth.models import EmailVerificationCode, MerchantUser, User
from app.modules.catalog.global_models import (
    CatalogCategory,
    CatalogRubro,
    CatalogSubcategory,
    GlobalCatalogProduct,
)
from app.modules.catalog.models import Category, MasterProduct, MasterService, Rubro
from app.modules.geo.models import GeocodingCache, SearchDemandLog, SearchFeedbackLog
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
from app.modules.inventory.models import (
    MerchantProduct,
    MerchantService,
    PriceUpdateLog,
    StockMovement,
)
from app.modules.inventory.price_adjustment_models import (
    PriceAdjustmentBatch,
    PriceAdjustmentItem,
)
from app.modules.inventory.system_models import (
    AuditHistoryLog,
    RentalBooking,
    RentalItem,
    SystemBrandingConfig,
)
from app.modules.memberships.models import (
    MembershipPricing,
    Membresia,
    MerchantBillingMethod,
    PlatformPayoutConfig,
)
from app.modules.merchants.models import Merchant, MerchantHour, MerchantRubro, MerchantSpecialHour
from app.modules.payments_mp.models import MerchantMpConfig, MpWebhookEvent
from app.modules.quotes.models import Quote, QuoteItem
from app.modules.reviews.models import Review
from app.modules.sales.models import Sale, SaleItem, SalePayment
from app.modules.subscriptions.models import MerchantSubscription, SubscriptionPlan
from app.modules.supplier_import.models import CatalogImportBatch

__all__ = [
    "User",
    "EmailVerificationCode",
    "MerchantUser",
    "Category",
    "Rubro",
    "CatalogRubro",
    "CatalogCategory",
    "CatalogSubcategory",
    "GlobalCatalogProduct",
    "MasterProduct",
    "MasterService",
    "Merchant",
    "MerchantRubro",
    "MerchantHour",
    "MerchantSpecialHour",
    "MerchantProduct",
    "MerchantService",
    "KardexMovement",
    "Supplier",
    "SupplierPurchase",
    "SupplierPurchaseItem",
    "CustomerAccount",
    "CustomerAccountMovement",
    "MerchantAfipConfig",
    "FiscalInvoice",
    "SystemBrandingConfig",
    "AuditHistoryLog",
    "RentalItem",
    "RentalBooking",
    "StockMovement",
    "PriceUpdateLog",
    "PriceAdjustmentBatch",
    "PriceAdjustmentItem",
    "MembershipPricing",
    "Membresia",
    "PlatformPayoutConfig",
    "MerchantBillingMethod",
    "Quote",
    "QuoteItem",
    "Sale",
    "SaleItem",
    "SalePayment",
    "MerchantMpConfig",
    "MpWebhookEvent",
    "Review",
    "SubscriptionPlan",
    "MerchantSubscription",
    "GeocodingCache",
    "SearchDemandLog",
    "SearchFeedbackLog",
    "CatalogImportBatch",
]
