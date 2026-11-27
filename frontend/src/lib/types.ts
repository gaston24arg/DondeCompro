export type GlobalRole = "GLOBAL_ADMIN" | "DB_ADMIN" | "MERCHANT" | "CONSUMER";
export type OperatingMode = "DIRECTORY" | "POS_FULL";
export type BusinessActivity =
  | "VENTA_ARTICULOS"
  | "SERVICIOS"
  | "ARTICULOS_Y_SERVICIOS"
  | "ALQUILER"
  | "ALQUILER_Y_SERVICIOS";

export const BUSINESS_ACTIVITY_OPTIONS: { value: BusinessActivity; label: string }[] = [
  { value: "VENTA_ARTICULOS", label: "Venta de Artículos" },
  { value: "SERVICIOS", label: "Servicios" },
  { value: "ARTICULOS_Y_SERVICIOS", label: "Artículos y Servicios" },
  { value: "ALQUILER", label: "Alquiler" },
  { value: "ALQUILER_Y_SERVICIOS", label: "Alquiler y Servicios" },
];
export type CategoryScope = "PRODUCT" | "SERVICE" | "BOTH";
export type AuthProvider = "LOCAL" | "GOOGLE" | "APPLE";
export type MerchantApprovalStatus = "PENDING_APPROVAL" | "APPROVED" | "REJECTED";

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  phone: string | null;
  global_role: GlobalRole;
  auth_provider: AuthProvider;
  email_verified: boolean;
  is_active: boolean;
  merchant_memberships: {
    merchant_id: string;
    role: string;
    is_active: boolean;
  }[];
}

export interface Rubro {
  id: string;
  name: string;
  slug: string;
  description: string | null;
  is_active: boolean;
}

export interface Category {
  id: string;
  parent_id: string | null;
  scope: CategoryScope;
  name: string;
  slug: string;
  icon: string | null;
  is_active: boolean;
}

export interface MasterProduct {
  id: string;
  category_id: string;
  rubro_id: string | null;
  rubro_name: string | null;
  name: string;
  brand: string | null;
  model: string | null;
  description: string | null;
  ean_barcode: string | null;
  unit_measure: string;
  synonyms: string[];
  status: string;
}

export interface MasterService {
  id: string;
  category_id: string;
  rubro_id: string | null;
  rubro_name: string | null;
  name: string;
  description: string | null;
  billing_unit: string;
  default_duration_minutes: number | null;
  is_home_service_eligible: boolean;
  synonyms: string[];
  status: string;
}

export interface MerchantHour {
  id?: string;
  day_of_week: number;
  open_time: string | null;
  close_time: string | null;
  is_closed: boolean;
}

export interface Merchant {
  id: string;
  business_name: string;
  display_name?: string | null;
  invoice_business_name?: string | null;
  storefront_image_url?: string | null;
  logo_image_url?: string | null;
  slug: string;
  tax_id: string | null;
  description: string | null;
  address_text: string;
  city: string;
  province: string;
  latitude: number;
  longitude: number;
  whatsapp_number: string;
  whatsapp_url: string;
  operating_mode: OperatingMode;
  business_activity?: BusinessActivity;
  show_prices: boolean;
  rating_avg: string;
  review_count: number;
  is_verified: boolean;
  is_active: boolean;
  activo: boolean;
  en_funcionamiento: boolean;
  approval_status: MerchantApprovalStatus;
  vendedor_can_see_daily_earnings: boolean;
  vendedor_can_see_monthly_earnings: boolean;
  my_role?: "OWNER" | "SUPERVISOR" | "VENDEDOR" | "MANAGER" | "CASHIER" | null;
  is_open_now: boolean;
  today_hours: { open: string; close: string }[];
  rubros: Rubro[];
  hours: MerchantHour[];
}

export interface MatchedOffering {
  query_term: string;
  item_kind: "PRODUCT" | "SERVICE";
  merchant_item_id: string;
  master_id: string;
  name: string;
  brand: string | null;
  visible_price: string | null;
  currency: string;
  price_on_request: boolean;
  price_type: string | null;
}

export interface ConsumerMerchantMatch {
  merchant_id: string;
  business_name: string;
  business_activity?: string;
  storefront_image_url?: string | null;
  logo_image_url?: string | null;
  slug: string;
  address_text: string;
  city: string;
  latitude: number;
  longitude: number;
  distance_meters: number;
  distance_km: number;
  matched_count: number;
  total_queries: number;
  marker_color: "orange";
  marker_badge_count: number;
  rating_avg: string;
  review_count: number;
  show_prices: boolean;
  whatsapp_number: string;
  whatsapp_inquiry_url: string;
  is_open_now: boolean;
  today_hours: { open: string; close: string }[];
  matched_items: MatchedOffering[];
}

export interface ConsumerSearchResponse {
  queries: string[];
  total_merchants: number;
  sort_by: "matches" | "distance" | "rating";
  results: ConsumerMerchantMatch[];
}

export interface ReviewItem {
  id: string;
  merchant_id: string;
  consumer_id: string;
  consumer_name: string;
  sale_id: string | null;
  rating: number;
  comment: string | null;
  is_verified_purchase: boolean;
  merchant_reply: string | null;
  replied_at: string | null;
  created_at: string;
}

export interface MerchantReviewsResponse {
  merchant_id: string;
  rating_avg: string;
  review_count: number;
  reviews: ReviewItem[];
}

export const UNIT_TYPE_OPTIONS = [
  "UNIDAD",
  "LITROS",
  "CENTIMETROS",
  "METROS CUADRADOS",
  "GRAMOS",
  "MILIGRAMOS",
  "MILILITROS",
] as const;

export type UnitTypeOption = (typeof UNIT_TYPE_OPTIONS)[number];

export interface MerchantProduct {
  id: string;
  merchant_id: string;
  master_product_id: string;
  master_name: string;
  master_brand: string | null;
  master_ean_barcode: string | null;
  master_unit_measure: string;
  unit_type?: string;
  internal_sku: string | null;
  sale_price: string | null;
  cost_price: string | null;
  currency: string;
  stock_qty: string;
  min_stock_alert: string;
  track_stock: boolean;
  is_available: boolean;
  show_price_override: boolean | null;
  updated_at: string;
}

export interface MerchantService {
  id: string;
  merchant_id: string;
  master_service_id: string;
  master_name: string;
  master_billing_unit: string;
  price: string | null;
  price_type: "FIXED" | "FROM" | "QUOTE_ONLY";
  currency: string;
  duration_minutes: number | null;
  offers_home_service: boolean;
  is_available: boolean;
  show_price_override: boolean | null;
  merchant_notes: string | null;
  updated_at: string;
}

export interface StockMovement {
  id: string;
  merchant_product_id: string;
  movement_type: string;
  qty_delta: string;
  balance_after: string;
  reference_type: string;
  notes: string | null;
  created_at: string;
}

export interface SaleItem {
  id: string;
  item_kind: string;
  item_name_snapshot: string;
  qty: string;
  unit_price: string;
  line_total: string;
}

export interface SalePayment {
  id: string;
  method: string;
  amount: string;
  status: string;
  mp_external_reference: string | null;
  mp_payment_id: string | null;
  created_at: string;
}

export interface Sale {
  id: string;
  sale_number: string;
  customer_name: string | null;
  subtotal: string;
  discount_amount: string;
  total_amount: string;
  paid_amount: string;
  balance_due: string;
  status: string;
  review_token: string;
  created_at: string;
  items: SaleItem[];
  payments: SalePayment[];
}

export interface Quote {
  id: string;
  quote_number: string;
  customer_name: string | null;
  customer_phone: string | null;
  total_amount: string;
  valid_until: string | null;
  status: string;
  converted_sale_id: string | null;
  whatsapp_share_url: string | null;
  created_at: string;
  items: {
    id: string;
    item_kind: string;
    item_name_snapshot: string;
    qty: string;
    unit_price: string;
    line_total: string;
  }[];
}

export interface SubscriptionPlan {
  id: string;
  code: string;
  name: string;
  monthly_price: string;
  currency: string;
  allowed_mode: OperatingMode;
  features: Record<string, unknown>;
}

export interface MpConfig {
  merchant_id: string;
  mp_user_id: string | null;
  mp_store_id: string | null;
  mp_pos_id: string | null;
  mp_qr_external_id: string | null;
  point_devices: { id: string; name?: string }[] | null;
  is_connected: boolean;
}

export interface MpCollections {
  total_approved_amount: string;
  total_pending_amount: string;
  count: number;
  items: {
    payment_id: string;
    sale_id: string;
    method: string;
    amount: string;
    status: string;
    mp_external_reference: string | null;
    created_at: string;
  }[];
}

export interface MembershipPricing {
  id: string;
  monthly_price: string;
  annual_price: string;
  currency: string;
  updated_at: string;
}

export interface MembresiaItem {
  id: string;
  merchant_id: string;
  merchant_name: string | null;
  billing_cycle: "MONTHLY" | "ANNUAL";
  amount: string;
  currency: string;
  status: string;
  period_start: string;
  period_end: string;
  payment_method: string;
  payment_reference: string | null;
  notes: string | null;
  paid_at: string | null;
  created_at: string;
}

export interface AdminMerchantSummary {
  id: string;
  business_name: string;
  address_text: string;
  city: string;
  province: string;
  latitude: number;
  longitude: number;
  whatsapp_number: string;
  operating_mode: OperatingMode;
  business_activity?: BusinessActivity;
  show_prices: boolean;
  activo: boolean;
  en_funcionamiento: boolean;
  approval_status: MerchantApprovalStatus;
  rating_avg: string;
  review_count: number;
  owner_name: string | null;
  owner_email: string | null;
  created_at: string;
}

export interface AdminConsumer {
  id: string;
  email: string;
  full_name: string;
  phone: string | null;
  auth_provider: AuthProvider;
  email_verified: boolean;
  is_active: boolean;
  created_at: string;
}

export interface StaffMember {
  id: string;
  user_id: string;
  full_name: string;
  email: string;
  phone: string | null;
  role: "SUPERVISOR" | "VENDEDOR" | "MANAGER" | "CASHIER";
  is_active: boolean;
  created_at: string;
}

export interface StaffListResponse {
  max_subusers: number;
  max_supervisors: number;
  used_subusers: number;
  used_supervisors: number;
  members: StaffMember[];
}

export interface SalesSummary {
  total_sales_count: number;
  paid_sales_count: number;
  total_revenue: string;
  by_payment_method: Record<string, string>;
}

export interface EarningsPeriod {
  sales_count: number;
  revenue: string;
  profit: string;
}

export interface EarningsOverview {
  can_see_daily: boolean;
  can_see_monthly: boolean;
  today: EarningsPeriod | null;
  month: EarningsPeriod | null;
}

export interface PlatformPayoutPublic {
  account_holder_name: string;
  tax_id: string | null;
  bank_name: string | null;
  cbu_cvu: string | null;
  alias: string | null;
  mp_collector_email: string | null;
  support_email: string | null;
}

export interface PlatformPayoutAdmin extends PlatformPayoutPublic {
  id: string;
  mp_public_key: string | null;
  has_mp_access_token: boolean;
  updated_at: string;
}

export interface MerchantBillingMethod {
  id: string;
  merchant_id: string;
  method_type: "DEBIT_CARD" | "CREDIT_CARD" | "MERCADOPAGO_ACCOUNT";
  auto_debit_enabled: boolean;
  billing_cycle: "MONTHLY" | "ANNUAL";
  card_brand: string | null;
  card_last4: string | null;
  card_holder_name: string | null;
  card_exp_month: number | null;
  card_exp_year: number | null;
  mp_payer_email: string | null;
  mp_preapproval_id: string | null;
  status: string;
  next_billing_date: string | null;
  updated_at: string;
}

export interface KardexMovementItem {
  id: string;
  tenant_id: string;
  product_id: string;
  barcode: string | null;
  product_name: string;
  unit_type: string;
  movement_type: string;
  quantity_delta: string;
  previous_stock: string;
  resulting_stock: string;
  reason_code: string;
  notes: string | null;
  user_id: string | null;
  created_at: string;
}

export interface KardexListResponse {
  items: KardexMovementItem[];
  total: number;
  page: number;
  page_size: number;
  opening_balance: string | null;
  closing_balance: string | null;
}
