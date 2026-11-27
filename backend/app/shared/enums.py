from enum import StrEnum


class GlobalRole(StrEnum):
    GLOBAL_ADMIN = "GLOBAL_ADMIN"
    DB_ADMIN = "DB_ADMIN"
    MERCHANT = "MERCHANT"
    CONSUMER = "CONSUMER"


class AuthProvider(StrEnum):
    LOCAL = "LOCAL"
    GOOGLE = "GOOGLE"
    APPLE = "APPLE"


class MerchantApprovalStatus(StrEnum):
    PENDING_APPROVAL = "PENDING_APPROVAL"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class MembershipBillingCycle(StrEnum):
    MONTHLY = "MONTHLY"
    ANNUAL = "ANNUAL"


class MembershipPaymentStatus(StrEnum):
    PENDING = "PENDING"
    PAID = "PAID"
    EXPIRED = "EXPIRED"
    CANCELLED = "CANCELLED"


class BillingMethodType(StrEnum):
    DEBIT_CARD = "DEBIT_CARD"
    CREDIT_CARD = "CREDIT_CARD"
    MERCADOPAGO_ACCOUNT = "MERCADOPAGO_ACCOUNT"


class MerchantRole(StrEnum):
    OWNER = "OWNER"
    SUPERVISOR = "SUPERVISOR"
    VENDEDOR = "VENDEDOR"
    MANAGER = "MANAGER"
    CASHIER = "CASHIER"


class OperatingMode(StrEnum):
    DIRECTORY = "DIRECTORY"
    POS_FULL = "POS_FULL"


class BusinessActivity(StrEnum):
    """Modalidad comercial del local (en MAYÚSCULAS)."""

    VENTA_ARTICULOS = "VENTA_ARTICULOS"
    SERVICIOS = "SERVICIOS"
    ARTICULOS_Y_SERVICIOS = "ARTICULOS_Y_SERVICIOS"
    ALQUILER = "ALQUILER"
    ALQUILER_Y_SERVICIOS = "ALQUILER_Y_SERVICIOS"


class CategoryScope(StrEnum):
    PRODUCT = "PRODUCT"
    SERVICE = "SERVICE"
    BOTH = "BOTH"


class CatalogStatus(StrEnum):
    ACTIVE = "ACTIVE"
    PENDING_REVIEW = "PENDING_REVIEW"
    ARCHIVED = "ARCHIVED"


class UnitMeasure(StrEnum):
    UNIT = "UNIT"
    KG = "KG"
    GR = "GR"
    LT = "LT"
    ML = "ML"
    MT = "MT"
    PACK = "PACK"


class ServiceBillingUnit(StrEnum):
    FIXED = "FIXED"
    HOUR = "HOUR"
    DAY = "DAY"
    PROJECT = "PROJECT"
    VISIT = "VISIT"


class ServicePriceType(StrEnum):
    FIXED = "FIXED"
    FROM = "FROM"
    QUOTE_ONLY = "QUOTE_ONLY"


class ItemKind(StrEnum):
    PRODUCT = "PRODUCT"
    SERVICE = "SERVICE"
    CUSTOM = "CUSTOM"


class StockMovementType(StrEnum):
    IN_PURCHASE = "IN_PURCHASE"
    OUT_SALE = "OUT_SALE"
    ADJUSTMENT_IN = "ADJUSTMENT_IN"
    ADJUSTMENT_OUT = "ADJUSTMENT_OUT"
    RETURN = "RETURN"


class StockReferenceType(StrEnum):
    SALE = "SALE"
    MANUAL = "MANUAL"
    IMPORT = "IMPORT"


class PriceUpdateReason(StrEnum):
    MANUAL = "MANUAL"
    BULK_PERCENT = "BULK_PERCENT"
    IMPORT = "IMPORT"


class QuoteStatus(StrEnum):
    DRAFT = "DRAFT"
    SENT = "SENT"
    ACCEPTED = "ACCEPTED"
    CONVERTED = "CONVERTED"
    EXPIRED = "EXPIRED"
    CANCELLED = "CANCELLED"


class SaleStatus(StrEnum):
    PENDING_PAYMENT = "PENDING_PAYMENT"
    PARTIALLY_PAID = "PARTIALLY_PAID"
    PAID = "PAID"
    CANCELLED = "CANCELLED"
    REFUNDED = "REFUNDED"


class PaymentMethod(StrEnum):
    CASH = "CASH"
    MP_QR = "MP_QR"
    MP_POSNET = "MP_POSNET"
    MP_TRANSFER = "MP_TRANSFER"
    CARD_OTHER = "CARD_OTHER"


class PaymentStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    REFUNDED = "REFUNDED"
    CANCELLED = "CANCELLED"


class ReviewStatus(StrEnum):
    PUBLISHED = "PUBLISHED"
    FLAGGED = "FLAGGED"
    HIDDEN = "HIDDEN"


class SubscriptionStatus(StrEnum):
    TRIAL = "TRIAL"
    ACTIVE = "ACTIVE"
    PAST_DUE = "PAST_DUE"
    CANCELLED = "CANCELLED"
