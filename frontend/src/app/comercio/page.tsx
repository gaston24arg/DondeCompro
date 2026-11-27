"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  BarChart3,
  Boxes,
  CheckCircle2,
  CreditCard,
  FileText,
  PackagePlus,
  Percent,
  Plus,
  QrCode,
  Search,
  ShoppingCart,
  Sliders,
  Smartphone,
  Store,
  Trash2,
  Users,
  X,
} from "lucide-react";
import BarcodeCameraModal from "@/components/BarcodeCameraModal";
import ConfirmDialog from "@/components/ConfirmDialog";
import { useToast } from "@/components/ToastProvider";
import VendedorPosView from "@/components/VendedorPosView";
import AnalyticsTab from "@/components/comercio/AnalyticsTab";
import BulkPriceAdjustmentModal from "@/components/comercio/BulkPriceAdjustmentModal";
import ConfigMembershipTab from "@/components/comercio/ConfigMembershipTab";
import ErpTab from "@/components/comercio/ErpTab";
import KardexTab from "@/components/comercio/KardexTab";
import SupplierImportModal from "@/components/comercio/SupplierImportModal";
import {
  lookupBarcode,
  normalizeBarcodeInput,
  playScanBeep,
  useBarcodeScanner,
} from "@/hooks/useBarcodeScanner";
import MpSetupTab from "@/components/comercio/MpSetupTab";
import StaffTab from "@/components/comercio/StaffTab";
import {
  apiFetch,
  formatARS,
  getActiveMerchantId,
  getToken,
  setActiveMerchantId,
} from "@/lib/api";
import { downloadCsv } from "@/lib/csv";
import { geocodeExactAddress } from "@/lib/locations";
import {
  buildReceiptWhatsAppUrl,
  printFiscalInvoice,
  printSaleReceipt,
  type PrintableFiscalInvoice,
} from "@/lib/receipt";
import {
  BUSINESS_ACTIVITY_OPTIONS,
  UNIT_TYPE_OPTIONS,
  type BusinessActivity,
} from "@/lib/types";
import type {
  EarningsOverview,
  MasterProduct,
  MasterService,
  MembershipPricing,
  MembresiaItem,
  Merchant,
  MerchantBillingMethod,
  MerchantProduct,
  MerchantService,
  MpCollections,
  MpConfig,
  PlatformPayoutPublic,
  Quote,
  Rubro,
  Sale,
  StaffListResponse,
  StockMovement,
  SubscriptionPlan,
} from "@/lib/types";

type TabId =
  | "config"
  | "catalog"
  | "stock"
  | "pos"
  | "quotes"
  | "erp"
  | "analytics"
  | "mp_setup"
  | "staff";

interface CartLine {
  key: string;
  item_kind: "PRODUCT" | "SERVICE" | "CUSTOM";
  merchant_product_id?: string;
  merchant_service_id?: string;
  name: string;
  qty: number;
  unit_price: number;
}

export default function MerchantPortalPage() {
  const { toastSuccess, toastError } = useToast();
  const [hasToken, setHasToken] = useState(false);
  const [isCheckingOut, setIsCheckingOut] = useState(false);
  const [confirmState, setConfirmState] = useState<{
    title: string;
    description: string;
    confirmLabel?: string;
    onConfirm: () => void;
  } | null>(null);
  const [merchants, setMerchants] = useState<Merchant[]>([]);
  const [activeMerchant, setActiveMerchant] = useState<Merchant | null>(null);
  const [tab, setTab] = useState<TabId>("catalog");
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [showCreateMerchant, setShowCreateMerchant] = useState(false);

  // Datos del local
  const [myProducts, setMyProducts] = useState<MerchantProduct[]>([]);
  const [myServices, setMyServices] = useState<MerchantService[]>([]);
  const [masterProducts, setMasterProducts] = useState<MasterProduct[]>([]);
  const [masterServices, setMasterServices] = useState<MasterService[]>([]);
  const [allRubros, setAllRubros] = useState<Rubro[]>([]);
  const [selectedRubroIds, setSelectedRubroIds] = useState<string[]>([]);
  const [newRubroIds, setNewRubroIds] = useState<string[]>([]);
  const [plans, setPlans] = useState<SubscriptionPlan[]>([]);
  const [movements, setMovements] = useState<StockMovement[]>([]);
  const [sales, setSales] = useState<Sale[]>([]);
  const [quotes, setQuotes] = useState<Quote[]>([]);
  const [mpConfig, setMpConfig] = useState<MpConfig | null>(null);
  const [mpCollections, setMpCollections] = useState<MpCollections | null>(null);
  const [earnings, setEarnings] = useState<EarningsOverview | null>(null);
  const [membershipPricing, setMembershipPricing] = useState<MembershipPricing | null>(null);
  const [myMemberships, setMyMemberships] = useState<MembresiaItem[]>([]);
  const [payoutInfo, setPayoutInfo] = useState<PlatformPayoutPublic | null>(null);
  const [billingMethod, setBillingMethod] = useState<MerchantBillingMethod | null>(null);
  const [staffData, setStaffData] = useState<StaffListResponse | null>(null);

  // Form nuevo comercio (por defecto Neuquén Capital CP 8300)
  const [newBizName, setNewBizName] = useState("");
  const [newAddress, setNewAddress] = useState("Av. Argentina 450 (CP 8300)");
  const [newCity, setNewCity] = useState("Neuquén");
  const [newProvince, setNewProvince] = useState("Neuquén");
  const [newLat, setNewLat] = useState("-38.9516");
  const [newLon, setNewLon] = useState("-68.0591");
  const [newWhatsapp, setNewWhatsapp] = useState("+5492994550000");
  const [newMode, setNewMode] = useState<"DIRECTORY" | "POS_FULL">("POS_FULL");
  const [newBusinessActivity, setNewBusinessActivity] =
    useState<BusinessActivity>("ARTICULOS_Y_SERVICIOS");
  const [newShowPrices, setNewShowPrices] = useState(true);

  // Selección rápida desde catálogo maestro
  const [masterSearch, setMasterSearch] = useState("");
  const [onlyLowStock, setOnlyLowStock] = useState(false);
  const [myUnitFilter, setMyUnitFilter] = useState("");
  const [priceInputs, setPriceInputs] = useState<Record<string, string>>({});
  const [stockInputs, setStockInputs] = useState<Record<string, string>>({});

  // Actualización masiva de precios
  const [bulkPercent, setBulkPercent] = useState("10");
  const [bulkRound, setBulkRound] = useState("100");
  const [bulkTarget, setBulkTarget] = useState<"PRODUCT" | "SERVICE" | "ALL">("PRODUCT");
  const [showBulkModal, setShowBulkModal] = useState(false);
  const [bulkModalTab, setBulkModalTab] = useState<"new" | "history">("new");
  const [showSupplierImportModal, setShowSupplierImportModal] = useState(false);
  const [recentBulkUndo, setRecentBulkUndo] = useState<{
    batchId: string;
    affectedCount: number;
    percentage: string;
  } | null>(null);

  // Ajuste de stock
  const [adjProductId, setAdjProductId] = useState("");
  const [adjType, setAdjType] = useState<"IN_PURCHASE" | "ADJUSTMENT_IN" | "ADJUSTMENT_OUT">(
    "IN_PURCHASE"
  );
  const [adjQty, setAdjQty] = useState("10");
  const [adjNotes, setAdjNotes] = useState("");

  // Carrito POS / Presupuesto
  const [cart, setCart] = useState<CartLine[]>([]);
  const [posSearch, setPosSearch] = useState("");
  const [posCameraOpen, setPosCameraOpen] = useState(false);
  const [posScanNotice, setPosScanNotice] = useState<{
    type: "global" | "not_found";
    barcode: string;
    name?: string;
    brand?: string | null;
  } | null>(null);
  const [customerName, setCustomerName] = useState("");
  const [customerPhone, setCustomerPhone] = useState("");
  const [payMethod, setPayMethod] = useState<"CASH" | "MP_TRANSFER" | "MP_QR" | "MP_POSNET">(
    "CASH"
  );
  const [emitFiscalInvoice, setEmitFiscalInvoice] = useState(false);
  const [fiscalInvoiceType, setFiscalInvoiceType] = useState<"C" | "B" | "A">("C");
  const [fiscalReceptorDoc, setFiscalReceptorDoc] = useState("");
  const [lastFiscalInvoice, setLastFiscalInvoice] = useState<{
    invoice: PrintableFiscalInvoice;
    items: { name: string; qty: number; subtotal: number }[];
  } | null>(null);
  const [activeQr, setActiveQr] = useState<{
    qr_data: string;
    mp_external_reference: string;
    amount: string;
    sale_id: string;
  } | null>(null);

  const notify = (msg: string) => {
    setErrorMsg(null);
    setStatusMsg(msg);
    toastSuccess(msg);
  };
  const fail = (err: unknown) => {
    setStatusMsg(null);
    const msg = err instanceof Error ? err.message : "Ocurrió un error.";
    setErrorMsg(msg);
    toastError(msg);
  };

  const loadMerchantData = useCallback(async (merchant: Merchant) => {
    setActiveMerchantId(merchant.id);
    setActiveMerchant(merchant);

    // Si el perfil es VENDEDOR, VendedorPosView gestiona su propia carga ligera de mostrador
    if (merchant.my_role === "VENDEDOR" || merchant.my_role === "CASHIER") {
      return;
    }

    try {
      const [
        mProds,
        mSvcs,
        allP,
        allS,
        rubrosList,
        allPlans,
        pricing,
        memHistory,
        payoutPub,
        billMethod,
        staffRes,
      ] = await Promise.all([
        apiFetch<MerchantProduct[]>("/merchant/catalog/products", { merchantId: merchant.id }),
        apiFetch<MerchantService[]>("/merchant/catalog/services", { merchantId: merchant.id }),
        apiFetch<MasterProduct[]>("/merchant/catalog/available-master-products?limit=500", {
          merchantId: merchant.id,
        }),
        apiFetch<MasterService[]>("/merchant/catalog/available-master-services?limit=150", {
          merchantId: merchant.id,
        }),
        apiFetch<Rubro[]>("/catalog/rubros", { auth: false, merchantId: null }),
        apiFetch<SubscriptionPlan[]>("/subscriptions/plans", { auth: false, merchantId: null }),
        apiFetch<MembershipPricing>("/memberships/pricing", { auth: false, merchantId: null }),
        apiFetch<MembresiaItem[]>("/merchant/memberships", { merchantId: merchant.id }),
        apiFetch<PlatformPayoutPublic>("/memberships/payout-info", {
          auth: false,
          merchantId: null,
        }),
        apiFetch<MerchantBillingMethod | null>("/merchant/memberships/payment-method", {
          merchantId: merchant.id,
        }),
        apiFetch<StaffListResponse>("/merchants/current/staff", { merchantId: merchant.id }),
      ]);
      setMyProducts(mProds);
      setMyServices(mSvcs);
      setMasterProducts(allP);
      setMasterServices(allS);
      setAllRubros(rubrosList);
      setSelectedRubroIds((merchant.rubros || []).map((r) => r.id));
      setPlans(allPlans);
      setMembershipPricing(pricing);
      setMyMemberships(memHistory);
      setPayoutInfo(payoutPub);
      setBillingMethod(billMethod);
      setStaffData(staffRes);
      if (mProds.length > 0 && !adjProductId) {
        setAdjProductId(mProds[0].id);
      }

      if (merchant.operating_mode === "POS_FULL" && merchant.en_funcionamiento) {
        const [movs, saleList, quoteList, mpCfg, mpCols, earnData] = await Promise.all([
          apiFetch<StockMovement[]>("/merchant/inventory/stock/movements?limit=30", {
            merchantId: merchant.id,
          }),
          apiFetch<Sale[]>("/merchant/sales?limit=25", { merchantId: merchant.id }),
          apiFetch<Quote[]>("/merchant/quotes?limit=25", { merchantId: merchant.id }),
          apiFetch<MpConfig>("/merchant/payments/mp/config", { merchantId: merchant.id }),
          apiFetch<MpCollections>("/merchant/payments/mp/collections?limit=30", {
            merchantId: merchant.id,
          }),
          apiFetch<EarningsOverview>("/merchant/sales/earnings-overview", {
            merchantId: merchant.id,
          }),
        ]);
        setMovements(movs);
        setSales(saleList);
        setQuotes(quoteList);
        setMpConfig(mpCfg);
        setMpCollections(mpCols);
        setEarnings(earnData);
      } else {
        setMovements([]);
        setSales([]);
        setQuotes([]);
        setMpConfig(null);
        setMpCollections(null);
        setEarnings(null);
      }
    } catch (err) {
      fail(err);
    }
  }, [adjProductId]);

  const loadMerchants = useCallback(async () => {
    if (!getToken()) {
      setHasToken(false);
      return;
    }
    setHasToken(true);
    try {
      const [list, rubrosList] = await Promise.all([
        apiFetch<Merchant[]>("/merchants/mine", { merchantId: null }),
        apiFetch<Rubro[]>("/catalog/rubros", { auth: false, merchantId: null }),
      ]);
      setMerchants(list);
      setAllRubros(rubrosList);
      if (list.length > 0) {
        const saved = getActiveMerchantId();
        const found = list.find((m) => m.id === saved) || list[0];
        await loadMerchantData(found);
      } else {
        setShowCreateMerchant(true);
      }
    } catch (err) {
      fail(err);
    }
  }, [loadMerchantData]);

  useEffect(() => {
    loadMerchants();
  }, [loadMerchants]);

  const handleCreateMerchant = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const created = await apiFetch<Merchant>("/merchants", {
        method: "POST",
        merchantId: null,
        body: JSON.stringify({
          business_name: newBizName,
          address_text: newAddress,
          city: newCity,
          province: newProvince,
          latitude: parseFloat(newLat),
          longitude: parseFloat(newLon),
          whatsapp_number: newWhatsapp,
          operating_mode: newMode,
          business_activity: newBusinessActivity,
          show_prices: newShowPrices,
          rubro_ids: newRubroIds,
          hours: [
            { day_of_week: 0, open_time: "09:00:00", close_time: "13:00:00" },
            { day_of_week: 0, open_time: "16:30:00", close_time: "20:30:00" },
            { day_of_week: 1, open_time: "09:00:00", close_time: "20:00:00" },
            { day_of_week: 2, open_time: "09:00:00", close_time: "20:00:00" },
            { day_of_week: 3, open_time: "09:00:00", close_time: "20:00:00" },
            { day_of_week: 4, open_time: "09:00:00", close_time: "20:00:00" },
            { day_of_week: 5, open_time: "09:00:00", close_time: "14:00:00" },
          ],
        }),
      });
      setShowCreateMerchant(false);
      setNewBizName("");
      notify(`Comercio "${created.business_name}" creado correctamente.`);
      await loadMerchants();
    } catch (err) {
      fail(err);
    }
  };

  const toggleShowPrices = async () => {
    if (!activeMerchant) return;
    try {
      const updated = await apiFetch<Merchant>("/merchants/current", {
        method: "PATCH",
        merchantId: activeMerchant.id,
        body: JSON.stringify({ show_prices: !activeMerchant.show_prices }),
      });
      notify(
        updated.show_prices
          ? "Ahora los consumidores verán los precios de tus productos."
          : "Precios ocultos: los consumidores verán disponibilidad + botón de WhatsApp."
      );
      await loadMerchantData(updated);
    } catch (err) {
      fail(err);
    }
  };

  const handleChangePlan = async (planCode: string) => {
    if (!activeMerchant) return;
    try {
      await apiFetch("/merchant/subscription/change-plan", {
        method: "POST",
        merchantId: activeMerchant.id,
        body: JSON.stringify({ plan_code: planCode }),
      });
      const updated = await apiFetch<Merchant>("/merchants/current", {
        merchantId: activeMerchant.id,
      });
      notify(`Plan actualizado a ${planCode} (Modo: ${updated.operating_mode}).`);
      await loadMerchantData(updated);
    } catch (err) {
      fail(err);
    }
  };

  const handleSelectMasterProduct = async (mp: MasterProduct) => {
    if (!activeMerchant) return;
    const priceVal = priceInputs[mp.id] || "10000";
    const stockVal = stockInputs[mp.id] || "20";
    try {
      await apiFetch("/merchant/catalog/products/bulk-select", {
        method: "POST",
        merchantId: activeMerchant.id,
        body: JSON.stringify({
          items: [
            {
              master_product_id: mp.id,
              sale_price: priceVal,
              stock_qty: stockVal,
              is_available: true,
            },
          ],
        }),
      });
      notify(`"${mp.name}" agregado a tu catálogo.`);
      await loadMerchantData(activeMerchant);
    } catch (err) {
      fail(err);
    }
  };

  const handleSelectMasterService = async (ms: MasterService) => {
    if (!activeMerchant) return;
    const priceVal = priceInputs[ms.id];
    try {
      await apiFetch("/merchant/catalog/services/bulk-select", {
        method: "POST",
        merchantId: activeMerchant.id,
        body: JSON.stringify({
          items: [
            {
              master_service_id: ms.id,
              price: priceVal || null,
              price_type: priceVal ? "FIXED" : "QUOTE_ONLY",
              offers_home_service: ms.is_home_service_eligible,
              is_available: true,
            },
          ],
        }),
      });
      notify(`Servicio "${ms.name}" agregado a tu oferta.`);
      await loadMerchantData(activeMerchant);
    } catch (err) {
      fail(err);
    }
  };

  const handleBulkPriceUpdate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeMerchant) return;
    try {
      const res = await apiFetch<{ total_updated: number }>(
        "/merchant/inventory/prices/bulk-update",
        {
          method: "POST",
          merchantId: activeMerchant.id,
          body: JSON.stringify({
            target: bulkTarget,
            percent_delta: bulkPercent,
            round_to: bulkRound ? Number(bulkRound) : null,
          }),
        }
      );
      notify(`Precios actualizados masivamente (${res.total_updated} ítems modificados).`);
      await loadMerchantData(activeMerchant);
    } catch (err) {
      fail(err);
    }
  };

  const handleStockAdjust = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeMerchant || !adjProductId) return;
    try {
      await apiFetch("/merchant/inventory/stock/adjust", {
        method: "POST",
        merchantId: activeMerchant.id,
        body: JSON.stringify({
          merchant_product_id: adjProductId,
          movement_type: adjType,
          qty: adjQty,
          notes: adjNotes || null,
        }),
      });
      setAdjNotes("");
      notify("Movimiento de stock registrado en Kardex.");
      await loadMerchantData(activeMerchant);
    } catch (err) {
      fail(err);
    }
  };

  const addToCartProduct = (p: MerchantProduct) => {
    const unit = parseFloat(p.sale_price || "0");
    setCart((prev) => {
      const existing = prev.find((l) => l.key === `P-${p.id}`);
      if (existing) {
        return prev.map((l) => (l.key === `P-${p.id}` ? { ...l, qty: l.qty + 1 } : l));
      }
      return [
        ...prev,
        {
          key: `P-${p.id}`,
          item_kind: "PRODUCT",
          merchant_product_id: p.id,
          name: p.master_name,
          qty: 1,
          unit_price: unit,
        },
      ];
    });
  };

  const addToCartService = (s: MerchantService) => {
    const unit = parseFloat(s.price || "0");
    setCart((prev) => [
      ...prev,
      {
        key: `S-${s.id}-${Date.now()}`,
        item_kind: "SERVICE",
        merchant_service_id: s.id,
        name: s.master_name,
        qty: 1,
        unit_price: unit,
      },
    ]);
  };

  const handleOwnerPosScan = useCallback(
    async (rawCode: string) => {
      if (!activeMerchant) return;
      const clean = normalizeBarcodeInput(rawCode);
      if (!clean) return;
      setPosScanNotice(null);

      const localMatch = myProducts.find(
        (p) =>
          (p.master_ean_barcode && p.master_ean_barcode.toUpperCase() === clean) ||
          (p.internal_sku && p.internal_sku.toUpperCase() === clean)
      );
      if (localMatch) {
        addToCartProduct(localMatch);
        playScanBeep("ok");
        notify(`+1 ${localMatch.master_name.toUpperCase()} (${formatARS(localMatch.sale_price)})`);
        setPosSearch("");
        return;
      }

      try {
        const res = await lookupBarcode(clean, activeMerchant.id);
        if (res.found_in_merchant && res.merchant_product) {
          const mp = res.merchant_product;
          setCart((prev) => {
            const key = `P-${mp.merchant_product_id}`;
            const exists = prev.find((l) => l.key === key);
            if (exists) {
              return prev.map((l) => (l.key === key ? { ...l, qty: l.qty + 1 } : l));
            }
            return [
              ...prev,
              {
                key,
                item_kind: "PRODUCT",
                merchant_product_id: mp.merchant_product_id,
                name: mp.name.toUpperCase(),
                qty: 1,
                unit_price: parseFloat(mp.sale_price || "0"),
              },
            ];
          });
          playScanBeep("ok");
          notify(`+1 ${mp.name.toUpperCase()} (${formatARS(mp.sale_price)})`);
          setPosSearch("");
          return;
        }
        if (res.found_in_global && res.global_product) {
          playScanBeep("warn");
          setPosScanNotice({
            type: "global",
            barcode: clean,
            name: res.global_product.canonical_name.toUpperCase(),
            brand: res.global_product.brand?.toUpperCase() || null,
          });
          return;
        }
        playScanBeep("warn");
        setPosScanNotice({ type: "not_found", barcode: clean });
      } catch (err) {
        playScanBeep("error");
        fail(err);
      }
    },
    [activeMerchant, myProducts, notify, fail]
  );

  useBarcodeScanner({
    enabled: Boolean(activeMerchant) && tab === "pos" && !posCameraOpen,
    onScan: (code) => {
      void handleOwnerPosScan(code);
    },
  });

  const cartTotal = cart.reduce((acc, l) => acc + l.qty * l.unit_price, 0);

  const handleCheckoutSale = async () => {
    if (!activeMerchant || cart.length === 0 || isCheckingOut) return;
    setIsCheckingOut(true);
    setActiveQr(null);
    try {
      const isInstant = payMethod === "CASH" || payMethod === "MP_TRANSFER";
      const sale = await apiFetch<Sale>("/merchant/sales", {
        method: "POST",
        merchantId: activeMerchant.id,
        body: JSON.stringify({
          customer_name: customerName || null,
          items: cart.map((l) => ({
            item_kind: l.item_kind,
            merchant_product_id: l.merchant_product_id,
            merchant_service_id: l.merchant_service_id,
            qty: l.qty,
            unit_price: l.unit_price,
          })),
          payments: isInstant ? [{ method: payMethod, amount: cartTotal }] : [],
        }),
      });

      if (payMethod === "MP_QR") {
        // Asegurar conexión MP (en dev habilita simulación si hace falta)
        if (!mpConfig?.is_connected) {
          await apiFetch("/merchant/payments/mp/config", {
            method: "PATCH",
            merchantId: activeMerchant.id,
            body: JSON.stringify({ enable_dev_simulation: true }),
          });
        }
        const qr = await apiFetch<{
          qr_data: string;
          mp_external_reference: string;
          amount: string;
          sale_id: string;
        }>("/merchant/payments/mp/qr", {
          method: "POST",
          merchantId: activeMerchant.id,
          body: JSON.stringify({ sale_id: sale.id }),
        });
        setActiveQr(qr);
        notify(`Venta ${sale.sale_number} creada. QR de Mercado Pago listo para escanear.`);
      } else if (payMethod === "MP_POSNET") {
        if (!mpConfig?.is_connected) {
          await apiFetch("/merchant/payments/mp/config", {
            method: "PATCH",
            merchantId: activeMerchant.id,
            body: JSON.stringify({ enable_dev_simulation: true }),
          });
        }
        await apiFetch("/merchant/payments/mp/point", {
          method: "POST",
          merchantId: activeMerchant.id,
          body: JSON.stringify({ sale_id: sale.id, device_id: "PAX_A910__DEMO" }),
        });
        notify(`Venta ${sale.sale_number} enviada al POSNET / Point de Mercado Pago.`);
      } else {
        notify(`Venta ${sale.sale_number} cobrada correctamente (${payMethod}).`);
      }

      if (emitFiscalInvoice) {
        try {
          const cleanDoc = fiscalReceptorDoc.replace(/\D/g, "");
          const docTipo = cleanDoc.length === 11 ? 80 : cleanDoc.length >= 7 ? 96 : 99;
          const inv = await apiFetch<PrintableFiscalInvoice>("/tenant/afip/invoices", {
            method: "POST",
            merchantId: activeMerchant.id,
            body: JSON.stringify({
              sale_id: sale.id,
              invoice_type: fiscalInvoiceType,
              receptor_doc_tipo: docTipo,
              receptor_doc_nro: cleanDoc || "0",
              receptor_name: customerName.trim() || "CONSUMIDOR FINAL",
              total_amount: cartTotal.toFixed(2),
            }),
          });
          const invItems = cart.map((l) => ({
            name: l.name,
            qty: l.qty,
            subtotal: l.qty * l.unit_price,
          }));
          setLastFiscalInvoice({ invoice: inv, items: invItems });
          notify(`Factura ${inv.invoice_type} emitida en ARCA (CAE: ${inv.cae}).`);
        } catch (afipErr) {
          fail(afipErr);
        }
      } else {
        setLastFiscalInvoice(null);
      }

      setCart([]);
      setCustomerName("");
      setFiscalReceptorDoc("");
      await loadMerchantData(activeMerchant);
    } catch (err) {
      fail(err);
    } finally {
      setIsCheckingOut(false);
    }
  };

  const handleSimulateMpWebhook = async (extRef: string) => {
    if (!activeMerchant) return;
    try {
      await apiFetch("/webhooks/mercadopago", {
        method: "POST",
        auth: false,
        merchantId: null,
        body: JSON.stringify({
          id: `sim-${Date.now()}`,
          topic: "payment",
          external_reference: extRef,
          status: "approved",
          data: { payment_id: String(Date.now()) },
        }),
      });
      setActiveQr(null);
      notify("¡Cobro confirmado por webhook de Mercado Pago! La venta pasó a PAID.");
      await loadMerchantData(activeMerchant);
    } catch (err) {
      fail(err);
    }
  };

  const handleCreateQuoteFromCart = async () => {
    if (!activeMerchant || cart.length === 0) return;
    try {
      const q = await apiFetch<Quote>("/merchant/quotes", {
        method: "POST",
        merchantId: activeMerchant.id,
        body: JSON.stringify({
          customer_name: customerName || "Cliente",
          customer_phone: customerPhone || null,
          items: cart.map((l) => ({
            item_kind: l.item_kind,
            merchant_product_id: l.merchant_product_id,
            merchant_service_id: l.merchant_service_id,
            qty: l.qty,
            unit_price: l.unit_price,
          })),
        }),
      });
      setCart([]);
      notify(`Presupuesto ${q.quote_number} emitido por ${formatARS(q.total_amount)}.`);
      setTab("quotes");
      await loadMerchantData(activeMerchant);
    } catch (err) {
      fail(err);
    }
  };

  const handleCancelSale = (sale: Sale) => {
    if (!activeMerchant) return;
    setConfirmState({
      title: `Anular venta ${sale.sale_number}`,
      description: `¿Seguro que querés anular la venta ${sale.sale_number} (${formatARS(sale.total_amount)})? El stock de los productos vendidos se devolverá automáticamente al Kardex.`,
      confirmLabel: "Sí, anular venta",
      onConfirm: async () => {
        setConfirmState(null);
        try {
          await apiFetch(`/merchant/sales/${sale.id}/cancel`, {
            method: "POST",
            merchantId: activeMerchant.id,
          });
          notify(`Venta ${sale.sale_number} anulada y stock devuelto al Kardex.`);
          await loadMerchantData(activeMerchant);
        } catch (err) {
          fail(err);
        }
      },
    });
  };

  const handleToggleProductAvailable = async (p: MerchantProduct) => {
    if (!activeMerchant) return;
    try {
      await apiFetch(`/merchant/catalog/products/${p.id}`, {
        method: "PATCH",
        merchantId: activeMerchant.id,
        body: JSON.stringify({ is_available: !p.is_available }),
      });
      notify(`"${p.master_name}" ahora está ${!p.is_available ? "Disponible" : "Pausado"}.`);
      await loadMerchantData(activeMerchant);
    } catch (err) {
      fail(err);
    }
  };

  const handleDeleteMyProduct = (p: MerchantProduct) => {
    if (!activeMerchant) return;
    setConfirmState({
      title: "Quitar producto del local",
      description: `¿Seguro que querés quitar "${p.master_name}" de tu oferta activa?`,
      confirmLabel: "Quitar producto",
      onConfirm: async () => {
        setConfirmState(null);
        try {
          await apiFetch(`/merchant/catalog/products/${p.id}`, {
            method: "DELETE",
            merchantId: activeMerchant.id,
          });
          notify(`"${p.master_name}" quitado de tu catálogo.`);
          await loadMerchantData(activeMerchant);
        } catch (err) {
          fail(err);
        }
      },
    });
  };

  const handleToggleServiceAvailable = async (s: MerchantService) => {
    if (!activeMerchant) return;
    try {
      await apiFetch(`/merchant/catalog/services/${s.id}`, {
        method: "PATCH",
        merchantId: activeMerchant.id,
        body: JSON.stringify({ is_available: !s.is_available }),
      });
      notify(`Servicio "${s.master_name}" ahora está ${!s.is_available ? "Activo" : "Pausado"}.`);
      await loadMerchantData(activeMerchant);
    } catch (err) {
      fail(err);
    }
  };

  const handleDeleteMyService = (s: MerchantService) => {
    if (!activeMerchant) return;
    setConfirmState({
      title: "Quitar servicio del local",
      description: `¿Seguro que querés quitar "${s.master_name}" de tu oferta?`,
      confirmLabel: "Quitar servicio",
      onConfirm: async () => {
        setConfirmState(null);
        try {
          await apiFetch(`/merchant/catalog/services/${s.id}`, {
            method: "DELETE",
            merchantId: activeMerchant.id,
          });
          notify(`Servicio "${s.master_name}" quitado de tu oferta.`);
          await loadMerchantData(activeMerchant);
        } catch (err) {
          fail(err);
        }
      },
    });
  };

  const handleConvertQuote = async (quoteId: string) => {
    if (!activeMerchant) return;
    try {
      const sale = await apiFetch<Sale>(`/merchant/quotes/${quoteId}/convert-to-sale`, {
        method: "POST",
        merchantId: activeMerchant.id,
        body: JSON.stringify({ payments: [] }),
      });
      notify(`Presupuesto convertido en venta ${sale.sale_number} (stock descontado).`);
      setTab("pos");
      await loadMerchantData(activeMerchant);
    } catch (err) {
      fail(err);
    }
  };

  if (!hasToken) {
    return (
      <div className="flex-1 flex items-center justify-center p-6">
        <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-8 max-w-md w-full text-center space-y-4 shadow-sm">
          <Store className="w-12 h-12 text-[var(--color-primary)] mx-auto" />
          <h1 className="text-xl font-extrabold">Portal del Comercio</h1>
          <p className="text-sm text-[var(--color-text-muted)]">
            Iniciá sesión o registrá una cuenta de comercio para administrar tu directorio, stock,
            presupuestos, ventas POS y cobros con Mercado Pago.
          </p>
          <Link
            href="/login"
            className="inline-block w-full py-2.5 rounded-xl font-bold text-sm bg-[var(--color-primary)] hover:bg-[var(--color-primary-hover)] text-white"
          >
            Ingresar / Registrar Comercio
          </Link>
        </div>
      </div>
    );
  }

  const handlePayMembership = async (cycle: "MONTHLY" | "ANNUAL", paymentMethod: string) => {
    if (!activeMerchant) return;
    try {
      await apiFetch("/merchant/memberships/pay", {
        method: "POST",
        merchantId: activeMerchant.id,
        body: JSON.stringify({
          billing_cycle: cycle,
          payment_method: paymentMethod,
        }),
      });
      const updated = await apiFetch<Merchant>("/merchants/current", {
        merchantId: activeMerchant.id,
      });
      notify(
        `¡Membresía ${cycle === "ANNUAL" ? "Anual" : "Mensual"} acreditada! Tu local ya está EnFuncionamiento.`
      );
      await loadMerchantData(updated);
    } catch (err) {
      fail(err);
    }
  };

  const handleDeleteStaff = (memberId: string) => {
    if (!activeMerchant) return;
    const member = staffData?.members.find((m) => m.id === memberId);
    setConfirmState({
      title: "Eliminar sub-usuario",
      description: `¿Seguro que querés eliminar a ${member?.full_name || "este usuario"} del equipo de ${activeMerchant.business_name}? Perderá el acceso inmediatamente.`,
      confirmLabel: "Sí, eliminar",
      onConfirm: async () => {
        setConfirmState(null);
        try {
          await apiFetch(`/merchants/current/staff/${memberId}`, {
            method: "DELETE",
            merchantId: activeMerchant.id,
          });
          notify("Sub-usuario eliminado del equipo.");
          await loadMerchantData(activeMerchant);
        } catch (err) {
          fail(err);
        }
      },
    });
  };

  const saveMerchantRubrosList = async (nextIds: string[], feedback: string) => {
    if (!activeMerchant) return;
    try {
      const updated = await apiFetch<Merchant>("/merchants/current/rubros", {
        method: "PUT",
        merchantId: activeMerchant.id,
        body: JSON.stringify(nextIds),
      });
      setSelectedRubroIds(nextIds);
      notify(feedback);
      await loadMerchantData(updated);
    } catch (err) {
      fail(err);
    }
  };

  const handleAddRubroById = async (rubroId: string) => {
    if (selectedRubroIds.includes(rubroId)) return;
    const nextIds = [...selectedRubroIds, rubroId];
    const rubroObj = allRubros.find((r) => r.id === rubroId);
    await saveMerchantRubrosList(
      nextIds,
      `Rubro "${rubroObj?.name || ""}" agregado al comercio.`
    );
  };

  const handleRemoveRubro = (rubroId: string) => {
    const rubroObj = allRubros.find((r) => r.id === rubroId);
    setConfirmState({
      title: "Quitar rubro del comercio",
      description: `¿Seguro que querés quitar el rubro "${rubroObj?.name || ""}"? Dejarás de ver los artículos y servicios maestros de este rubro.`,
      confirmLabel: "Quitar rubro",
      onConfirm: async () => {
        setConfirmState(null);
        const nextIds = selectedRubroIds.filter((id) => id !== rubroId);
        await saveMerchantRubrosList(
          nextIds,
          `Rubro "${rubroObj?.name || ""}" eliminado del comercio.`
        );
      },
    });
  };

  const handleToggleEarningsVisibility = async (
    field: "vendedor_can_see_daily_earnings" | "vendedor_can_see_monthly_earnings",
    nextVal: boolean
  ) => {
    if (!activeMerchant) return;
    try {
      const updated = await apiFetch<Merchant>("/merchants/current", {
        method: "PATCH",
        merchantId: activeMerchant.id,
        body: JSON.stringify({ [field]: nextVal }),
      });
      notify("Permisos de visualización de ganancias para Vendedores actualizados.");
      await loadMerchantData(updated);
    } catch (err) {
      fail(err);
    }
  };

  if (
    activeMerchant &&
    (activeMerchant.my_role === "VENDEDOR" || activeMerchant.my_role === "CASHIER")
  ) {
    return <VendedorPosView merchant={activeMerchant} />;
  }

  const isPosMode = activeMerchant?.operating_mode === "POS_FULL";
  const isOperational = Boolean(activeMerchant?.en_funcionamiento);
  const canUsePosFeatures = isPosMode && isOperational;
  const selectedProdIds = new Set(myProducts.map((p) => p.master_product_id));
  const selectedSvcIds = new Set(myServices.map((s) => s.master_service_id));

  return (
    <div className="flex-1 flex flex-col lg:flex-row">
      {/* Sidebar Azul Oscuro (#04134D) */}
      <aside className="lg:w-64 bg-[var(--color-secondary-dark)] text-white p-4 flex flex-col gap-4 shrink-0">
        <div className="space-y-2">
          <label className="text-[11px] uppercase tracking-wider text-blue-300 font-bold">
            Comercio Activo
          </label>
          <select
            value={activeMerchant?.id || ""}
            onChange={(e) => {
              const found = merchants.find((m) => m.id === e.target.value);
              if (found) loadMerchantData(found);
            }}
            className="w-full bg-white/10 border border-white/20 rounded-xl px-3 py-2 text-sm font-semibold text-white focus:outline-none"
          >
            {merchants.map((m) => (
              <option key={m.id} value={m.id} className="text-slate-900">
                {m.business_name}
              </option>
            ))}
          </select>
          <button
            type="button"
            onClick={() => setShowCreateMerchant(true)}
            className="w-full inline-flex items-center justify-center gap-1.5 py-2 rounded-xl text-xs font-bold bg-white/10 hover:bg-white/20 text-[var(--color-accent)] cursor-pointer"
          >
            <Plus className="w-3.5 h-3.5" /> Nuevo comercio
          </button>
        </div>

        {activeMerchant && (
          <div className="bg-white/5 border border-white/10 rounded-xl p-3 text-xs space-y-1.5">
            <div className="flex items-center justify-between">
              <span className="text-blue-200">Aprobación:</span>
              <span
                className={`px-2 py-0.5 rounded-full font-bold text-[10px] ${
                  activeMerchant.approval_status === "APPROVED"
                    ? "bg-emerald-500/20 text-emerald-300"
                    : activeMerchant.approval_status === "REJECTED"
                      ? "bg-red-500/20 text-red-300"
                      : "bg-amber-400/20 text-amber-300"
                }`}
              >
                {activeMerchant.approval_status === "APPROVED"
                  ? "Aprobado"
                  : activeMerchant.approval_status === "REJECTED"
                    ? "Rechazado"
                    : "Pendiente Admin"}
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-blue-200">Membresía:</span>
              <span
                className={`px-2 py-0.5 rounded-full font-bold text-[10px] ${
                  activeMerchant.en_funcionamiento
                    ? "bg-emerald-500/20 text-emerald-300"
                    : "bg-orange-500/20 text-orange-300"
                }`}
              >
                {activeMerchant.en_funcionamiento ? "Paga (EnFuncionamiento)" : "Pendiente de pago"}
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-blue-200">Modo:</span>
              <span className="px-2 py-0.5 rounded-full font-bold bg-[var(--color-accent)] text-slate-950 text-[10px]">
                {activeMerchant.operating_mode === "POS_FULL" ? "Stock-Ventas POS" : "Directorio"}
              </span>
            </div>
          </div>
        )}

        <nav className="flex lg:flex-col gap-1.5 overflow-x-auto">
          {(
            [
              { id: "catalog", label: "Catálogo y Precios", icon: PackagePlus, posOnly: false },
              { id: "pos", label: "POS y Ventas", icon: ShoppingCart, posOnly: true },
              { id: "stock", label: "Stock y Kardex", icon: Boxes, posOnly: true },
              { id: "quotes", label: "Presupuestos", icon: FileText, posOnly: true },
              { id: "erp", label: "Compras, Ctas Ctes y ARCA", icon: CreditCard, posOnly: false },
              { id: "analytics", label: "Estadísticas y Radar", icon: BarChart3, posOnly: true },
              { id: "mp_setup", label: "Configurar Mercado Pago", icon: QrCode, posOnly: true },
              { id: "staff", label: "Equipo (Sub-usuarios)", icon: Users, posOnly: false },
              { id: "config", label: "Mi Local y Membresía", icon: Sliders, posOnly: false },
            ] as const
          ).map((item) => {
            const Icon = item.icon;
            const disabled = item.posOnly && !canUsePosFeatures;
            return (
              <button
                key={item.id}
                type="button"
                disabled={disabled}
                title={
                  disabled
                    ? "Requiere membresía paga (EnFuncionamiento) y modo POS_FULL"
                    : undefined
                }
                onClick={() => setTab(item.id)}
                className={`flex items-center gap-2.5 px-3 py-2.5 rounded-xl text-sm font-semibold whitespace-nowrap transition-colors cursor-pointer ${
                  tab === item.id
                    ? "bg-[var(--color-primary)] text-white shadow-sm"
                    : disabled
                      ? "text-blue-300/40 cursor-not-allowed"
                      : "text-blue-100 hover:bg-white/10"
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>
      </aside>

      {/* Contenido Principal */}
      <div className="flex-1 p-5 max-w-6xl w-full mx-auto space-y-5">
        {/* Vista Rápida Superior: Ganancias del Día y del Mes */}
        {activeMerchant && canUsePosFeatures && earnings && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="bg-gradient-to-r from-[var(--color-secondary)] to-[var(--color-secondary-dark)] text-white rounded-2xl p-4 shadow-sm flex items-center justify-between gap-3">
              <div>
                <p className="text-[11px] uppercase tracking-wider font-bold text-[var(--color-accent)]">
                  Ganancia del Día
                </p>
                <p className="text-2xl font-extrabold mt-0.5">
                  {formatARS(earnings.today?.profit ?? 0)}
                </p>
                <p className="text-[11px] text-blue-200 mt-0.5">
                  Facturado hoy: {formatARS(earnings.today?.revenue ?? 0)} ·{" "}
                  {earnings.today?.sales_count ?? 0} ventas
                </p>
              </div>
              <span className="px-2.5 py-1 rounded-lg bg-white/10 text-[10px] font-bold">
                HOY
              </span>
            </div>

            <div className="bg-[var(--color-surface)] border-2 border-[var(--color-primary)]/30 rounded-2xl p-4 shadow-sm flex items-center justify-between gap-3">
              <div>
                <p className="text-[11px] uppercase tracking-wider font-bold text-[var(--color-primary)]">
                  Ganancia del Mes
                </p>
                <p className="text-2xl font-extrabold text-[var(--color-secondary)] mt-0.5">
                  {formatARS(earnings.month?.profit ?? 0)}
                </p>
                <p className="text-[11px] text-[var(--color-text-muted)] mt-0.5">
                  Facturado mes: {formatARS(earnings.month?.revenue ?? 0)} ·{" "}
                  {earnings.month?.sales_count ?? 0} ventas
                </p>
              </div>
              <span className="px-2.5 py-1 rounded-lg bg-orange-100 text-[var(--color-primary)] text-[10px] font-bold">
                MES ACTUAL
              </span>
            </div>
          </div>
        )}

        {/* Banners de Aprobación Admin y Membresía */}
        {activeMerchant && activeMerchant.approval_status !== "APPROVED" && (
          <div className="bg-amber-50 border border-amber-300 text-amber-900 text-xs px-4 py-3 rounded-xl flex items-center justify-between gap-3">
            <span>
              <strong>Comercio pendiente de aprobación:</strong> ya podés configurar tus datos y
              catálogo, pero tu local aparecerá en la App del Consumidor cuando un Administrador lo
              apruebe y tengas la membresía activa.
            </span>
          </div>
        )}
        {activeMerchant && !activeMerchant.en_funcionamiento && (
          <div className="bg-orange-50 border-2 border-[var(--color-primary)]/40 text-slate-900 text-xs px-4 py-3 rounded-xl flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="font-bold text-[var(--color-primary)] text-sm">
                Membresía pendiente de pago (EnFuncionamiento = No)
              </p>
              <p className="text-slate-600 mt-0.5">
                Mientras no abones tu membresía mensual o anual, podés configurar tu comercio y
                catálogo, pero <strong>ventas, stock y Mercado Pago permanecen deshabilitados</strong>.
              </p>
            </div>
            <button
              type="button"
              onClick={() => setTab("config")}
              className="px-4 py-2 rounded-xl font-bold bg-[var(--color-primary)] hover:bg-[var(--color-primary-hover)] text-white cursor-pointer shrink-0"
            >
              Abonar Membresía
            </button>
          </div>
        )}

        {statusMsg && (
          <div className="bg-emerald-50 border border-emerald-200 text-emerald-800 text-sm px-4 py-2.5 rounded-xl flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            <span>{statusMsg}</span>
          </div>
        )}
        {errorMsg && (
          <div className="bg-red-50 border border-red-200 text-red-700 text-sm px-4 py-2.5 rounded-xl">
            {errorMsg}
          </div>
        )}

        {/* Modal / Formulario Crear Comercio */}
        {showCreateMerchant && (
          <form
            onSubmit={handleCreateMerchant}
            className="bg-[var(--color-surface)] border-2 border-[var(--color-primary)] rounded-2xl p-5 shadow-md space-y-4"
          >
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-extrabold text-[var(--color-secondary)]">
                Registrar nuevo comercio
              </h2>
              {merchants.length > 0 && (
                <button
                  type="button"
                  onClick={() => setShowCreateMerchant(false)}
                  className="text-xs text-slate-500 hover:text-slate-800 cursor-pointer"
                >
                  Cancelar
                </button>
              )}
            </div>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <input
                required
                value={newBizName}
                onChange={(e) => setNewBizName(e.target.value)}
                placeholder="Nombre del local (ej: Ferretería Norte)"
                className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
              <div className="flex gap-1.5">
                <input
                  required
                  value={newAddress}
                  onChange={(e) => setNewAddress(e.target.value)}
                  placeholder="Calle y altura (ej: Av. Argentina 450)"
                  className="flex-1 rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
                <button
                  type="button"
                  onClick={async () => {
                    try {
                      const cands = await geocodeExactAddress(newAddress, newCity || "8300");
                      setNewLat(cands[0].latitude.toFixed(6));
                      setNewLon(cands[0].longitude.toFixed(6));
                      notify(`Coordenadas exactas ubicadas para ${cands[0].label}`);
                    } catch (err) {
                      fail(err);
                    }
                  }}
                  title="Calcular coordenadas exactas por calle y altura"
                  className="px-3 py-2 rounded-xl text-xs font-bold bg-[var(--color-secondary)] text-white hover:bg-[var(--color-secondary-dark)] cursor-pointer shrink-0"
                >
                  Ubicar
                </button>
              </div>
              <input
                required
                value={newWhatsapp}
                onChange={(e) => setNewWhatsapp(e.target.value)}
                placeholder="WhatsApp (+54911...)"
                className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
              <input
                required
                value={newCity}
                onChange={(e) => setNewCity(e.target.value)}
                placeholder="Ciudad"
                className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
              <input
                required
                value={newLat}
                onChange={(e) => setNewLat(e.target.value)}
                placeholder="Latitud (ej: -34.6040)"
                className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
              <input
                required
                value={newLon}
                onChange={(e) => setNewLon(e.target.value)}
                placeholder="Longitud (ej: -58.3870)"
                className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
              <select
                value={newMode}
                onChange={(e) => setNewMode(e.target.value as "DIRECTORY" | "POS_FULL")}
                className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="POS_FULL">Modo Stock-Ventas (POS + MP)</option>
                <option value="DIRECTORY">Modo Directorio Simple</option>
              </select>
              <select
                value={newBusinessActivity}
                onChange={(e) => setNewBusinessActivity(e.target.value as BusinessActivity)}
                className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
              >
                {BUSINESS_ACTIVITY_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    Actividad: {opt.label}
                  </option>
                ))}
              </select>
              <label className="flex items-center gap-2 text-sm px-2">
                <input
                  type="checkbox"
                  checked={newShowPrices}
                  onChange={(e) => setNewShowPrices(e.target.checked)}
                  className="accent-[var(--color-primary)]"
                />
                Mostrar precios al consumidor
              </label>
              <button
                type="submit"
                className="py-2 rounded-xl font-bold text-sm bg-[var(--color-primary)] hover:bg-[var(--color-primary-hover)] text-white cursor-pointer"
              >
                Crear comercio
              </button>
            </div>
            {allRubros.length > 0 && (
              <div className="space-y-1.5 pt-2 border-t border-slate-100">
                <p className="text-xs font-bold text-[var(--color-secondary)]">
                  Seleccioná uno o más Rubros del comercio:
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {allRubros.map((r) => {
                    const active = newRubroIds.includes(r.id);
                    return (
                      <button
                        key={r.id}
                        type="button"
                        onClick={() =>
                          setNewRubroIds((prev) =>
                            active ? prev.filter((id) => id !== r.id) : [...prev, r.id]
                          )
                        }
                        className={`px-3 py-1 rounded-full text-xs font-semibold border cursor-pointer transition-colors ${
                          active
                            ? "bg-[var(--color-primary)] text-white border-[var(--color-primary)]"
                            : "bg-slate-50 text-slate-700 border-slate-300 hover:bg-slate-100"
                        }`}
                      >
                        {active ? "✓ " : "+ "}
                        {r.name}
                      </button>
                    );
                  })}
                </div>
              </div>
            )}
          </form>
        )}

        {/* TAB 1: CATÁLOGO Y ACTUALIZACIÓN MASIVA DE PRECIOS */}
        {activeMerchant && tab === "catalog" && (
          <div className="space-y-6">
            {/* Banner temporal "Deshacer ahora" tras confirmar una remarcación masiva */}
            {recentBulkUndo && (
              <div className="bg-emerald-50 border border-emerald-300 rounded-2xl px-4 py-3 flex flex-wrap items-center justify-between gap-3 shadow-xs">
                <p className="text-xs font-bold text-emerald-900">
                  Remarcación aplicada ({Number(recentBulkUndo.percentage) > 0 ? `+${recentBulkUndo.percentage}%` : `${recentBulkUndo.percentage}%`} en {recentBulkUndo.affectedCount} artículos).
                </p>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={async () => {
                      try {
                        await apiFetch(
                          `/tenant/prices/bulk-adjust/${recentBulkUndo.batchId}/revert`,
                          { method: "POST", merchantId: activeMerchant.id }
                        );
                        setRecentBulkUndo(null);
                        notify("Remarcación revertida. Se restauraron los precios anteriores.");
                        await loadMerchantData(activeMerchant);
                      } catch (err) {
                        fail(err);
                      }
                    }}
                    className="px-3 py-1.5 rounded-lg text-xs font-extrabold bg-emerald-700 hover:bg-emerald-800 text-white cursor-pointer"
                  >
                    Deshacer ahora
                  </button>
                  <button
                    type="button"
                    onClick={() => setRecentBulkUndo(null)}
                    className="text-xs font-semibold text-emerald-700 hover:underline cursor-pointer"
                  >
                    Cerrar
                  </button>
                </div>
              </div>
            )}

            {/* Remarcación Masiva Inteligente (Preview + Commit + Reversión) */}
            <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-4 shadow-xs flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-xl bg-[var(--color-accent)]/20 text-[var(--color-secondary)] flex items-center justify-center shrink-0">
                  <Percent className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="font-extrabold text-sm text-[var(--color-secondary)]">
                    Remarcación Masiva de Precios por Porcentaje
                  </h3>
                  <p className="text-xs text-[var(--color-text-muted)]">
                    Filtrá por rubro, categoría, subcategoría o marca, previsualizá los cambios con
                    redondeo comercial y revertí en 1 clic si lo necesitás.
                  </p>
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => setShowSupplierImportModal(true)}
                  className="px-3.5 py-2 rounded-xl text-xs font-extrabold bg-[#072083] hover:bg-[#04134D] text-white shadow-sm cursor-pointer"
                >
                  Importar Excel / CSV
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setBulkModalTab("history");
                    setShowBulkModal(true);
                  }}
                  className="px-3.5 py-2 rounded-xl text-xs font-bold border border-slate-300 hover:bg-slate-100 text-[var(--color-secondary)] cursor-pointer"
                >
                  Historial y Reversiones
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setBulkModalTab("new");
                    setShowBulkModal(true);
                  }}
                  className="px-4 py-2 rounded-xl text-xs font-extrabold bg-[var(--color-primary)] hover:bg-[var(--color-primary-hover)] text-white shadow-sm cursor-pointer"
                >
                  Remarcar Precios
                </button>
              </div>
            </div>

            {/* Selección desde Tablas Generales (Productos y Servicios) */}
            <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-5 shadow-xs space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                <div>
                  <h2 className="font-extrabold text-base text-[var(--color-secondary)]">
                    Seleccionar desde Catálogo Maestro (filtrado por tus Rubros)
                  </h2>
                  <p className="text-xs text-[var(--color-text-muted)]">
                    Rubros activos:{" "}
                    <strong>
                      {activeMerchant.rubros && activeMerchant.rubros.length > 0
                        ? activeMerchant.rubros.map((r) => r.name).join(", ")
                        : "Sin rubros asignados (asigná rubros en 'Mi Local y Membresía')"}
                    </strong>
                  </p>
                </div>
                <input
                  type="text"
                  value={masterSearch}
                  onChange={(e) => setMasterSearch(e.target.value)}
                  placeholder="Filtrar catálogo maestro..."
                  className="rounded-xl border border-slate-300 px-3 py-1.5 text-xs w-full sm:w-64"
                />
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="space-y-2">
                  <h3 className="text-xs font-bold uppercase text-[var(--color-primary)]">
                    Productos Maestros ({masterProducts.length})
                  </h3>
                  {masterProducts
                    .filter((p) => {
                      const norm = (s: string) =>
                        s
                          .normalize("NFD")
                          .replace(/[\u0300-\u036f]/g, "")
                          .toLowerCase();
                      const qNorm = norm(masterSearch.trim());
                      if (!qNorm) return true;
                      return (
                        norm(p.name).includes(qNorm) ||
                        norm(p.brand || "").includes(qNorm) ||
                        (p.ean_barcode || "").includes(qNorm)
                      );
                    })
                    .slice(0, masterSearch.trim() ? 100 : 40)
                    .map((p) => {
                      const already = selectedProdIds.has(p.id);
                      return (
                        <div
                          key={p.id}
                          className="border border-slate-200 rounded-xl p-3 flex flex-wrap items-center justify-between gap-2"
                        >
                          <div className="min-w-0">
                            <p className="font-semibold text-sm">{p.name}</p>
                            <p className="text-[11px] text-[var(--color-text-muted)]">
                              {p.brand || "Genérico"} · {p.unit_measure}
                            </p>
                          </div>
                          <div className="flex items-center gap-1.5">
                            <input
                              type="number"
                              placeholder="Precio"
                              value={priceInputs[p.id] ?? ""}
                              onChange={(e) =>
                                setPriceInputs((prev) => ({ ...prev, [p.id]: e.target.value }))
                              }
                              className="w-20 rounded-lg border border-slate-300 px-2 py-1 text-xs"
                            />
                            {isPosMode && (
                              <input
                                type="number"
                                placeholder="Stock"
                                value={stockInputs[p.id] ?? ""}
                                onChange={(e) =>
                                  setStockInputs((prev) => ({ ...prev, [p.id]: e.target.value }))
                                }
                                className="w-16 rounded-lg border border-slate-300 px-2 py-1 text-xs"
                              />
                            )}
                            <button
                              type="button"
                              onClick={() => handleSelectMasterProduct(p)}
                              className={`px-3 py-1.5 rounded-lg text-xs font-bold cursor-pointer ${
                                already
                                  ? "bg-emerald-100 text-emerald-700 hover:bg-emerald-200"
                                  : "bg-[var(--color-primary)] hover:bg-[var(--color-primary-hover)] text-white"
                              }`}
                            >
                              {already ? "Actualizar" : "+ Agregar"}
                            </button>
                          </div>
                        </div>
                      );
                    })}
                </div>

                <div className="space-y-2">
                  <h3 className="text-xs font-bold uppercase text-[var(--color-secondary)]">
                    Servicios Maestros ({masterServices.length})
                  </h3>
                  {masterServices
                    .filter((s) => s.name.toLowerCase().includes(masterSearch.toLowerCase()))
                    .map((s) => {
                      const already = selectedSvcIds.has(s.id);
                      return (
                        <div
                          key={s.id}
                          className="border border-slate-200 rounded-xl p-3 flex flex-wrap items-center justify-between gap-2"
                        >
                          <div className="min-w-0">
                            <p className="font-semibold text-sm">{s.name}</p>
                            <p className="text-[11px] text-[var(--color-text-muted)]">
                              Unidad: {s.billing_unit}
                            </p>
                          </div>
                          <div className="flex items-center gap-1.5">
                            <input
                              type="number"
                              placeholder="Tarifa (opc.)"
                              value={priceInputs[s.id] ?? ""}
                              onChange={(e) =>
                                setPriceInputs((prev) => ({ ...prev, [s.id]: e.target.value }))
                              }
                              className="w-24 rounded-lg border border-slate-300 px-2 py-1 text-xs"
                            />
                            <button
                              type="button"
                              onClick={() => handleSelectMasterService(s)}
                              className={`px-3 py-1.5 rounded-lg text-xs font-bold cursor-pointer ${
                                already
                                  ? "bg-emerald-100 text-emerald-700 hover:bg-emerald-200"
                                  : "bg-[var(--color-secondary)] hover:bg-[var(--color-secondary-dark)] text-white"
                              }`}
                            >
                              {already ? "Actualizar" : "+ Agregar"}
                            </button>
                          </div>
                        </div>
                      );
                    })}
                </div>
              </div>
            </div>

            {/* Mi Oferta Actual */}
            <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-5 shadow-xs space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="font-bold text-sm">
                  Oferta activa de {activeMerchant.business_name} ({myProducts.length} productos ·{" "}
                  {myServices.length} servicios)
                </h3>
                <div className="flex flex-wrap items-center gap-2">
                  <select
                    value={myUnitFilter}
                    onChange={(e) => setMyUnitFilter(e.target.value)}
                    aria-label="Filtrar por tipo de unidad"
                    className="rounded-full border border-slate-300 bg-white px-3 py-1 text-xs font-semibold text-slate-700"
                  >
                    <option value="">Unidad: TODAS</option>
                    {UNIT_TYPE_OPTIONS.map((u) => (
                      <option key={u} value={u}>
                        {u}
                      </option>
                    ))}
                  </select>
                  {(() => {
                    const lowCount = myProducts.filter(
                      (p) => p.track_stock && Number(p.stock_qty) <= Number(p.min_stock_alert)
                    ).length;
                    return (
                      <button
                        type="button"
                        onClick={() => setOnlyLowStock((v) => !v)}
                        className={`px-3 py-1 rounded-full text-xs font-bold border cursor-pointer transition-colors ${
                          onlyLowStock
                            ? "bg-red-600 text-white border-red-600"
                            : lowCount > 0
                              ? "bg-amber-50 text-amber-800 border-amber-300 hover:bg-amber-100"
                              : "bg-slate-50 text-slate-600 border-slate-200"
                        }`}
                      >
                        {onlyLowStock
                          ? `Mostrando stock bajo (${lowCount}) · Ver todos`
                          : `Alertas de stock bajo: ${lowCount}`}
                      </button>
                    );
                  })()}
                </div>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="bg-slate-50 text-[var(--color-text-muted)] uppercase">
                    <tr>
                      <th className="p-2.5">Tipo</th>
                      <th className="p-2.5">Nombre</th>
                      <th className="p-2.5">Unidad</th>
                      <th className="p-2.5">Precio</th>
                      <th className="p-2.5">Stock</th>
                      <th className="p-2.5">Estado</th>
                      <th className="p-2.5">Acciones</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {myProducts
                      .filter((p) =>
                        onlyLowStock
                          ? p.track_stock && Number(p.stock_qty) <= Number(p.min_stock_alert)
                          : true
                      )
                      .filter((p) =>
                        myUnitFilter
                          ? (p.unit_type || "UNIDAD").toUpperCase() === myUnitFilter.toUpperCase()
                          : true
                      )
                      .map((p) => {
                        const isLow =
                          p.track_stock && Number(p.stock_qty) <= Number(p.min_stock_alert);
                        return (
                          <tr key={p.id} className={isLow ? "bg-red-50/40" : ""}>
                            <td className="p-2.5 font-bold text-[var(--color-primary)]">
                              Producto
                            </td>
                            <td className="p-2.5 font-semibold">{p.master_name}</td>
                            <td className="p-2.5">
                              <span className="inline-flex px-2 py-0.5 rounded-full text-[10px] font-bold bg-[#072083]/10 text-[#072083]">
                                {p.unit_type || "UNIDAD"}
                              </span>
                            </td>
                            <td className="p-2.5 font-bold">{formatARS(p.sale_price)}</td>
                            <td className="p-2.5">
                              {p.track_stock ? (
                                <span
                                  className={
                                    isLow ? "font-extrabold text-red-600" : "font-semibold"
                                  }
                                >
                                  {Number(p.stock_qty)}
                                  {isLow ? " (Stock bajo)" : ""}
                                </span>
                              ) : (
                                "Sin control"
                              )}
                            </td>
                            <td className="p-2.5">
                              <span
                                className={`px-2 py-0.5 rounded-full font-semibold ${
                                  p.is_available
                                    ? "bg-emerald-100 text-emerald-700"
                                    : "bg-slate-200 text-slate-600"
                                }`}
                              >
                                {p.is_available ? "Disponible" : "Pausado"}
                              </span>
                            </td>
                            <td className="p-2.5">
                              <div className="flex items-center gap-1.5">
                                <button
                                  type="button"
                                  onClick={() => handleToggleProductAvailable(p)}
                                  className="px-2 py-1 rounded-md bg-slate-100 hover:bg-slate-200 font-bold cursor-pointer"
                                >
                                  {p.is_available ? "Pausar" : "Activar"}
                                </button>
                                <button
                                  type="button"
                                  onClick={() => handleDeleteMyProduct(p)}
                                  className="px-2 py-1 rounded-md bg-red-50 hover:bg-red-100 text-red-600 font-bold cursor-pointer"
                                >
                                  Quitar
                                </button>
                              </div>
                            </td>
                          </tr>
                        );
                      })}
                    {!onlyLowStock &&
                      !myUnitFilter &&
                      myServices.map((s) => (
                        <tr key={s.id}>
                          <td className="p-2.5 font-bold text-[var(--color-secondary)]">
                            Servicio
                          </td>
                          <td className="p-2.5 font-semibold">{s.master_name}</td>
                          <td className="p-2.5 text-slate-400">—</td>
                          <td className="p-2.5 font-bold">
                            {s.price_type === "QUOTE_ONLY" ? "A presupuestar" : formatARS(s.price)}
                          </td>
                          <td className="p-2.5">—</td>
                          <td className="p-2.5">
                            <span
                              className={`px-2 py-0.5 rounded-full font-semibold ${
                                s.is_available
                                  ? "bg-blue-100 text-blue-700"
                                  : "bg-slate-200 text-slate-600"
                              }`}
                            >
                              {s.is_available ? "Activo" : "Pausado"}
                            </span>
                          </td>
                          <td className="p-2.5">
                            <div className="flex items-center gap-1.5">
                              <button
                                type="button"
                                onClick={() => handleToggleServiceAvailable(s)}
                                className="px-2 py-1 rounded-md bg-slate-100 hover:bg-slate-200 font-bold cursor-pointer"
                              >
                                {s.is_available ? "Pausar" : "Activar"}
                              </button>
                              <button
                                type="button"
                                onClick={() => handleDeleteMyService(s)}
                                className="px-2 py-1 rounded-md bg-red-50 hover:bg-red-100 text-red-600 font-bold cursor-pointer"
                              >
                                Quitar
                              </button>
                            </div>
                          </td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}

        {/* TAB 2: PUNTO DE VENTA (POS) Y MERCADO PAGO */}
        {activeMerchant && tab === "pos" && canUsePosFeatures && (
          <div className="space-y-5">
            {/* Resumen Cobros Mercado Pago */}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-4 shadow-xs">
                <p className="text-xs text-[var(--color-text-muted)]">Cobros MP Aprobados</p>
                <p className="text-2xl font-extrabold text-emerald-600 mt-1">
                  {formatARS(mpCollections?.total_approved_amount ?? 0)}
                </p>
              </div>
              <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-4 shadow-xs">
                <p className="text-xs text-[var(--color-text-muted)]">Cobros MP Pendientes</p>
                <p className="text-2xl font-extrabold text-[var(--color-primary)] mt-1">
                  {formatARS(mpCollections?.total_pending_amount ?? 0)}
                </p>
              </div>
              <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-4 shadow-xs flex items-center justify-between">
                <div>
                  <p className="text-xs text-[var(--color-text-muted)]">Cuenta Mercado Pago</p>
                  <p className="text-sm font-bold mt-1">
                    {mpConfig?.is_connected ? "Conectada" : "Sin vincular"}
                  </p>
                </div>
                {!mpConfig?.is_connected && (
                  <button
                    type="button"
                    onClick={async () => {
                      await apiFetch("/merchant/payments/mp/config", {
                        method: "PATCH",
                        merchantId: activeMerchant.id,
                        body: JSON.stringify({ enable_dev_simulation: true }),
                      });
                      notify("Mercado Pago conectado en modo sandbox/desarrollo.");
                      await loadMerchantData(activeMerchant);
                    }}
                    className="px-3 py-1.5 rounded-lg text-xs font-bold bg-[#009EE3] text-white cursor-pointer"
                  >
                    Conectar MP
                  </button>
                )}
              </div>
            </div>

            {/* Caja POS */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
              <div className="lg:col-span-7 bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="font-bold text-sm text-[var(--color-secondary)]">
                    Agregar productos o servicios (Lector USB / Cámara / Búsqueda)
                  </h3>
                </div>

                <div className="flex items-center gap-2">
                  <input
                    type="text"
                    value={posSearch}
                    onChange={(e) => setPosSearch(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && posSearch.trim()) {
                        e.preventDefault();
                        void handleOwnerPosScan(posSearch.trim());
                      }
                    }}
                    placeholder="Escanear con lector USB, escribir EAN o filtrar por nombre..."
                    className="flex-1 rounded-xl border border-slate-300 px-3 py-2 text-xs bg-white focus:outline-none focus:border-[var(--color-secondary)]"
                  />
                  <button
                    type="button"
                    onClick={() => setPosCameraOpen(true)}
                    className="px-3.5 py-2 rounded-xl text-xs font-extrabold bg-[#F85B1A] hover:bg-[#D9480F] text-white cursor-pointer shrink-0"
                  >
                    Cámara
                  </button>
                </div>

                {posScanNotice && (
                  <div
                    className={`rounded-xl p-3 border flex flex-wrap items-center justify-between gap-2 text-xs ${
                      posScanNotice.type === "global"
                        ? "bg-emerald-50 border-emerald-300 text-emerald-900"
                        : "bg-amber-50 border-amber-300 text-amber-900"
                    }`}
                  >
                    <div>
                      {posScanNotice.type === "global" ? (
                        <p className="font-bold">
                          Catálogo Maestro: {posScanNotice.name} (EAN {posScanNotice.barcode})
                        </p>
                      ) : (
                        <p className="font-bold">
                          Código {posScanNotice.barcode} no encontrado en tu inventario.
                        </p>
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={() => {
                        setMasterSearch(posScanNotice.barcode);
                        setPosScanNotice(null);
                        setTab("catalog");
                      }}
                      className="px-3 py-1.5 rounded-lg text-xs font-extrabold bg-[#072083] text-white cursor-pointer"
                    >
                      Ir a Mi Catálogo
                    </button>
                  </div>
                )}

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 max-h-[460px] overflow-y-auto">
                  {myProducts
                    .filter((p) => {
                      const qPos = posSearch.trim().toLowerCase();
                      if (!qPos) return true;
                      return (
                        p.master_name.toLowerCase().includes(qPos) ||
                        (p.master_ean_barcode || "").toLowerCase().includes(qPos) ||
                        (p.internal_sku || "").toLowerCase().includes(qPos)
                      );
                    })
                    .map((p) => (
                    <button
                      key={p.id}
                      type="button"
                      onClick={() => addToCartProduct(p)}
                      className="text-left p-3 rounded-xl border border-slate-200 hover:border-[var(--color-primary)] hover:bg-orange-50/40 transition-colors cursor-pointer"
                    >
                      <p className="font-semibold text-sm">{p.master_name}</p>
                      <div className="flex justify-between text-xs mt-1">
                        <span className="font-bold text-[var(--color-primary)]">
                          {formatARS(p.sale_price)}
                        </span>
                        <span className="text-[var(--color-text-muted)]">
                          Stock: {Number(p.stock_qty)}
                        </span>
                      </div>
                    </button>
                  ))}
                  {myServices.map((s) => (
                    <button
                      key={s.id}
                      type="button"
                      onClick={() => addToCartService(s)}
                      className="text-left p-3 rounded-xl border border-slate-200 hover:border-[var(--color-secondary)] hover:bg-blue-50/40 transition-colors cursor-pointer"
                    >
                      <p className="font-semibold text-sm">{s.master_name}</p>
                      <div className="flex justify-between text-xs mt-1">
                        <span className="font-bold text-[var(--color-secondary)]">
                          {formatARS(s.price)}
                        </span>
                        <span className="text-[var(--color-text-muted)]">Servicio</span>
                      </div>
                    </button>
                  ))}
                </div>
              </div>

              <div className="lg:col-span-5 bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-4 space-y-3">
                <h3 className="font-bold text-sm">Ticket Actual</h3>
                <div className="grid grid-cols-2 gap-2">
                  <input
                    value={customerName}
                    onChange={(e) => setCustomerName(e.target.value)}
                    placeholder="Cliente (opcional)"
                    className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                  />
                  <input
                    value={customerPhone}
                    onChange={(e) => setCustomerPhone(e.target.value)}
                    placeholder="WhatsApp (para presupuesto)"
                    className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                  />
                </div>

                {cart.length === 0 ? (
                  <p className="text-xs text-[var(--color-text-muted)] py-6 text-center">
                    Tocá un producto o servicio para sumarlo al ticket.
                  </p>
                ) : (
                  <div className="space-y-2">
                    {cart.map((l) => (
                      <div
                        key={l.key}
                        className="flex items-center justify-between text-xs bg-slate-50 px-2.5 py-2 rounded-lg"
                      >
                        <div>
                          <p className="font-semibold">{l.name}</p>
                          <p className="text-[var(--color-text-muted)]">
                            {l.qty} × {formatARS(l.unit_price)}
                          </p>
                        </div>
                        <div className="flex items-center gap-2">
                          <span className="font-bold">{formatARS(l.qty * l.unit_price)}</span>
                          <button
                            type="button"
                            onClick={() => setCart((prev) => prev.filter((x) => x.key !== l.key))}
                            className="text-red-500 hover:text-red-700 cursor-pointer"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                <div className="pt-2 border-t border-slate-200 flex items-center justify-between">
                  <span className="text-sm font-bold">Total</span>
                  <span className="text-xl font-extrabold text-[var(--color-secondary)]">
                    {formatARS(cartTotal)}
                  </span>
                </div>

                <div className="grid grid-cols-2 gap-1.5 text-xs">
                  {(
                    [
                      { id: "CASH", label: "Efectivo", icon: CreditCard },
                      { id: "MP_TRANSFER", label: "Transferencia MP", icon: CreditCard },
                      { id: "MP_QR", label: "QR Mercado Pago", icon: QrCode },
                      { id: "MP_POSNET", label: "POSNET / Point", icon: Smartphone },
                    ] as const
                  ).map((m) => {
                    const Icon = m.icon;
                    return (
                      <button
                        key={m.id}
                        type="button"
                        onClick={() => setPayMethod(m.id)}
                        className={`flex items-center justify-center gap-1.5 py-2 px-2 rounded-xl font-bold border cursor-pointer ${
                          payMethod === m.id
                            ? "border-[var(--color-primary)] bg-orange-50 text-[var(--color-primary)]"
                            : "border-slate-200 text-slate-600"
                        }`}
                      >
                        <Icon className="w-3.5 h-3.5" />
                        {m.label}
                      </button>
                    );
                  })}
                </div>

                {/* Opción: Facturar o NO en AFIP / ARCA */}
                <div className="rounded-xl border border-slate-200 bg-slate-50 p-2.5 space-y-2 text-xs">
                  <label className="flex items-center justify-between gap-2 cursor-pointer">
                    <span className="font-bold text-[var(--color-secondary)]">
                      Facturar esta venta en AFIP / ARCA
                    </span>
                    <input
                      type="checkbox"
                      checked={emitFiscalInvoice}
                      onChange={(e) => setEmitFiscalInvoice(e.target.checked)}
                      className="accent-[var(--color-primary)] w-4 h-4"
                    />
                  </label>
                  <p className="text-[10px] text-slate-500">
                    {emitFiscalInvoice
                      ? "Se emitirá comprobante fiscal con CAE y QR en ARCA al cobrar."
                      : "Venta interna sin informar a AFIP / ARCA."}
                  </p>
                  {emitFiscalInvoice && (
                    <div className="grid grid-cols-3 gap-1.5 pt-1">
                      <select
                        value={fiscalInvoiceType}
                        onChange={(e) => setFiscalInvoiceType(e.target.value as "C" | "B" | "A")}
                        className="rounded-lg border border-slate-300 bg-white px-2 py-1 text-xs font-bold"
                      >
                        <option value="C">Factura C</option>
                        <option value="B">Factura B</option>
                        <option value="A">Factura A</option>
                      </select>
                      <input
                        value={fiscalReceptorDoc}
                        onChange={(e) => setFiscalReceptorDoc(e.target.value.replace(/\D/g, ""))}
                        maxLength={11}
                        placeholder="DNI / CUIT (opcional)"
                        className="col-span-2 rounded-lg border border-slate-300 bg-white px-2 py-1 text-xs font-mono"
                      />
                    </div>
                  )}
                </div>

                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={cart.length === 0}
                    onClick={handleCheckoutSale}
                    className="flex-1 py-2.5 rounded-xl text-xs font-bold bg-[var(--color-primary)] hover:bg-[var(--color-primary-hover)] text-white disabled:opacity-40 cursor-pointer"
                  >
                    {emitFiscalInvoice ? "Cobrar y Facturar (ARCA)" : "Cobrar venta (Sin AFIP)"}
                  </button>
                  <button
                    type="button"
                    disabled={cart.length === 0}
                    onClick={handleCreateQuoteFromCart}
                    className="px-3 py-2.5 rounded-xl text-xs font-bold bg-slate-100 hover:bg-slate-200 text-[var(--color-secondary)] disabled:opacity-40 cursor-pointer"
                  >
                    Guardar Presupuesto
                  </button>
                </div>

                {lastFiscalInvoice && (
                  <div className="bg-emerald-50 border border-emerald-200 rounded-xl p-3 space-y-2 text-xs">
                    <p className="font-extrabold text-emerald-800">
                      Factura {lastFiscalInvoice.invoice.invoice_type} autorizada · CAE{" "}
                      <span className="font-mono">{lastFiscalInvoice.invoice.cae}</span>
                    </p>
                    <button
                      type="button"
                      onClick={() =>
                        printFiscalInvoice(
                          activeMerchant,
                          lastFiscalInvoice.invoice,
                          lastFiscalInvoice.items
                        )
                      }
                      className="w-full py-2 rounded-lg font-extrabold bg-[#072083] hover:bg-[#04134D] text-white cursor-pointer"
                    >
                      Imprimir Factura ARCA (con Logo y QR)
                    </button>
                  </div>
                )}

                {activeQr && (
                  <div className="bg-blue-50 border border-blue-200 rounded-xl p-3 space-y-2 text-xs">
                    <p className="font-bold text-[var(--color-secondary)] flex items-center gap-1.5">
                      <QrCode className="w-4 h-4" /> QR Dinámico generado ({formatARS(activeQr.amount)})
                    </p>
                    <p className="font-mono text-[10px] break-all bg-white p-2 rounded border border-blue-100">
                      {activeQr.qr_data}
                    </p>
                    <button
                      type="button"
                      onClick={() => handleSimulateMpWebhook(activeQr.mp_external_reference)}
                      className="w-full py-1.5 rounded-lg font-bold bg-emerald-600 hover:bg-emerald-700 text-white cursor-pointer"
                    >
                      Simular pago aprobado (Webhook MP)
                    </button>
                  </div>
                )}
              </div>
            </div>

            {/* Últimas Ventas */}
            <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="font-bold text-sm">Últimas Ventas ({sales.length})</h3>
                <button
                  type="button"
                  onClick={() =>
                    downloadCsv(
                      `ventas_${activeMerchant.slug}.csv`,
                      ["Nro Venta", "Fecha", "Cliente", "Total ARS", "Estado", "Codigo Resena"],
                      sales.map((s) => [
                        s.sale_number,
                        new Date(s.created_at).toLocaleString("es-AR"),
                        s.customer_name || "Consumidor final",
                        s.total_amount,
                        s.status,
                        s.review_token,
                      ])
                    )
                  }
                  className="px-3 py-1.5 rounded-lg text-xs font-bold bg-slate-100 hover:bg-slate-200 text-[var(--color-secondary)] cursor-pointer"
                >
                  Exportar CSV (Excel)
                </button>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="bg-slate-50 text-[var(--color-text-muted)] uppercase">
                    <tr>
                      <th className="p-2">N° Venta</th>
                      <th className="p-2">Cliente</th>
                      <th className="p-2">Total</th>
                      <th className="p-2">Estado</th>
                      <th className="p-2">Código Reseña</th>
                      <th className="p-2">Comprobante</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {sales.map((s) => (
                      <tr key={s.id}>
                        <td className="p-2 font-bold">{s.sale_number}</td>
                        <td className="p-2">{s.customer_name || "Consumidor final"}</td>
                        <td className="p-2 font-bold">{formatARS(s.total_amount)}</td>
                        <td className="p-2">
                          <span
                            className={`px-2 py-0.5 rounded-full font-bold ${
                              s.status === "PAID"
                                ? "bg-emerald-100 text-emerald-700"
                                : "bg-amber-100 text-amber-800"
                            }`}
                          >
                            {s.status}
                          </span>
                        </td>
                        <td className="p-2 font-mono text-[11px] text-[var(--color-secondary)]">
                          {s.review_token}
                        </td>
                        <td className="p-2">
                          <div className="flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => printSaleReceipt(activeMerchant, s)}
                              className="px-2 py-1 rounded-md bg-slate-100 hover:bg-slate-200 text-slate-800 font-bold cursor-pointer"
                            >
                              Imprimir
                            </button>
                            <a
                              href={buildReceiptWhatsAppUrl(activeMerchant, s)}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="px-2 py-1 rounded-md bg-emerald-600 hover:bg-emerald-700 text-white font-bold"
                            >
                              WhatsApp
                            </a>
                            {s.status !== "CANCELLED" && (
                              <button
                                type="button"
                                onClick={() => handleCancelSale(s)}
                                className="px-2 py-1 rounded-md bg-red-50 hover:bg-red-100 text-red-600 font-bold cursor-pointer"
                              >
                                Anular
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}

        {/* TAB 3: STOCK Y KARDEX AVANZADO */}
        {activeMerchant && tab === "stock" && canUsePosFeatures && (
          <KardexTab
            merchantId={activeMerchant.id}
            merchantSlug={activeMerchant.slug}
            products={myProducts}
            onAdjusted={() => loadMerchantData(activeMerchant)}
          />
        )}

        {/* TAB ERP: COMPRAS A PROVEEDORES, CUENTAS CORRIENTES Y AFIP/ARCA */}
        {activeMerchant && tab === "erp" && (
          <ErpTab
            merchant={activeMerchant}
            merchantId={activeMerchant.id}
            products={myProducts}
            onRefreshInventory={() => loadMerchantData(activeMerchant)}
          />
        )}

        {/* TAB 4: PRESUPUESTOS */}
        {activeMerchant && tab === "quotes" && canUsePosFeatures && (
          <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-5 space-y-3">
            <h3 className="font-bold text-sm">Presupuestos emitidos ({quotes.length})</h3>
            {quotes.length === 0 ? (
              <p className="text-xs text-[var(--color-text-muted)]">
                Armá un carrito en la pestaña POS y hacé clic en &ldquo;Guardar Presupuesto&rdquo;.
              </p>
            ) : (
              <div className="space-y-2.5">
                {quotes.map((q) => (
                  <div
                    key={q.id}
                    className="border border-slate-200 rounded-xl p-3 flex flex-wrap items-center justify-between gap-3"
                  >
                    <div>
                      <p className="font-bold text-sm">
                        {q.quote_number} — {q.customer_name || "Cliente"}
                      </p>
                      <p className="text-xs text-[var(--color-text-muted)]">
                        {q.items.length} ítems · Total:{" "}
                        <strong className="text-[var(--color-secondary)]">
                          {formatARS(q.total_amount)}
                        </strong>{" "}
                        · Estado: <strong>{q.status}</strong>
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      {q.whatsapp_share_url && (
                        <a
                          href={q.whatsapp_share_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="px-3 py-1.5 rounded-lg text-xs font-bold bg-emerald-600 text-white"
                        >
                          Enviar WhatsApp
                        </a>
                      )}
                      {q.status !== "CONVERTED" && (
                        <button
                          type="button"
                          onClick={() => handleConvertQuote(q.id)}
                          className="px-3 py-1.5 rounded-lg text-xs font-bold bg-[var(--color-primary)] hover:bg-[var(--color-primary-hover)] text-white cursor-pointer"
                        >
                          Convertir a Venta POS
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* TAB 4.5: ESTADÍSTICAS, ALERTAS, RADAR DE DEMANDA Y RESEÑAS */}
        {activeMerchant && tab === "analytics" && canUsePosFeatures && (
          <AnalyticsTab merchant={activeMerchant} onNotify={notify} onFail={fail} />
        )}

        {/* TAB 5: CONFIGURACIÓN MERCADO PAGO (CUENTA, QR Y POSNET) */}
        {activeMerchant && tab === "mp_setup" && canUsePosFeatures && (
          <MpSetupTab
            merchant={activeMerchant}
            mpConfig={mpConfig}
            onReload={loadMerchantData}
            onNotify={notify}
            onFail={fail}
          />
        )}

        {/* TAB 6: EQUIPO / SUB-USUARIOS (Máx. 6: 1 Supervisor + hasta 5 Vendedores) */}
        {activeMerchant && tab === "staff" && (
          <StaffTab
            merchant={activeMerchant}
            staffData={staffData}
            onReload={loadMerchantData}
            onToggleEarningsVisibility={handleToggleEarningsVisibility}
            onRequestDeleteStaff={handleDeleteStaff}
            onNotify={notify}
            onFail={fail}
          />
        )}

        {/* TAB 7: MI LOCAL Y MEMBRESÍA */}
        {activeMerchant && tab === "config" && (
          <ConfigMembershipTab
            merchant={activeMerchant}
            isPosMode={isPosMode}
            allRubros={allRubros}
            selectedRubroIds={selectedRubroIds}
            plans={plans}
            membershipPricing={membershipPricing}
            myMemberships={myMemberships}
            payoutInfo={payoutInfo}
            billingMethod={billingMethod}
            onAddRubro={handleAddRubroById}
            onRequestRemoveRubro={handleRemoveRubro}
            onToggleShowPrices={toggleShowPrices}
            onChangePlan={handleChangePlan}
            onPayMembership={handlePayMembership}
            onBillingMethodSaved={setBillingMethod}
            onReloadMerchant={loadMerchantData}
            onNotify={notify}
            onFail={fail}
          />
        )}

        {/* Modal Interactivo de Remarcación Masiva de Precios */}
        {activeMerchant && (
          <>
            <BulkPriceAdjustmentModal
              open={showBulkModal}
              initialTab={bulkModalTab}
              merchantId={activeMerchant.id}
              merchantName={activeMerchant.business_name}
              myProducts={myProducts}
              onClose={() => setShowBulkModal(false)}
              onCommitted={(batchId, affectedCount, percentage) => {
                setRecentBulkUndo({ batchId, affectedCount, percentage });
                setTimeout(() => {
                  setRecentBulkUndo((cur) => (cur?.batchId === batchId ? null : cur));
                }, 12000);
                void loadMerchantData(activeMerchant);
              }}
              onReverted={() => {
                setRecentBulkUndo(null);
                void loadMerchantData(activeMerchant);
              }}
            />
            <SupplierImportModal
              open={showSupplierImportModal}
              merchantId={activeMerchant.id}
              merchantName={activeMerchant.business_name}
              onClose={() => setShowSupplierImportModal(false)}
              onCommitted={() => void loadMerchantData(activeMerchant)}
              onGoToStockTab={() => setTab("stock")}
            />
            <BarcodeCameraModal
              open={posCameraOpen}
              onClose={() => setPosCameraOpen(false)}
              onDetected={(code) => void handleOwnerPosScan(code)}
              title="Escanear artículo para la caja POS"
            />
          </>
        )}
      </div>
      <ConfirmDialog
        open={Boolean(confirmState)}
        title={confirmState?.title || ""}
        description={confirmState?.description || ""}
        confirmLabel={confirmState?.confirmLabel}
        onConfirm={() => confirmState?.onConfirm()}
        onCancel={() => setConfirmState(null)}
      />
    </div>
  );
}
