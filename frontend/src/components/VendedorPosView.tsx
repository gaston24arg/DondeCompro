"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  Boxes,
  Camera,
  CheckCircle2,
  CreditCard,
  DollarSign,
  Minus,
  Plus,
  QrCode,
  Search,
  ShoppingCart,
  Smartphone,
  Sparkles,
  Trash2,
} from "lucide-react";
import BarcodeCameraModal from "@/components/BarcodeCameraModal";
import BarcodeScannerInput from "@/components/BarcodeScannerInput";
import { useToast } from "@/components/ToastProvider";
import {
  lookupBarcode,
  normalizeBarcodeInput,
  playScanBeep,
  useBarcodeScanner,
} from "@/hooks/useBarcodeScanner";
import { apiFetch, formatARS } from "@/lib/api";
import {
  buildReceiptWhatsAppUrl,
  printFiscalInvoice,
  printSaleReceipt,
  type PrintableFiscalInvoice,
} from "@/lib/receipt";
import {
  UNIT_TYPE_OPTIONS,
  type Category,
  type EarningsOverview,
  type Merchant,
  type MerchantProduct,
  type MerchantService,
  type Sale,
  type SalesSummary,
  type StockMovement,
} from "@/lib/types";

type VendedorTab = "vender" | "caja" | "stock" | "articulos";

interface CartLine {
  key: string;
  item_kind: "PRODUCT" | "SERVICE";
  merchant_product_id?: string;
  merchant_service_id?: string;
  name: string;
  qty: number;
  unit_price: number;
}

interface VendedorPosViewProps {
  merchant: Merchant;
}

export default function VendedorPosView({ merchant }: VendedorPosViewProps) {
  const { toastSuccess, toastError, toastInfo } = useToast();
  const searchInputRef = useRef<HTMLInputElement>(null);
  const [isSubmittingSale, setIsSubmittingSale] = useState(false);
  const [lastCompletedSale, setLastCompletedSale] = useState<Sale | null>(null);
  const [emitFiscal, setEmitFiscal] = useState(false);
  const [fiscalType, setFiscalType] = useState<"C" | "B" | "A">("C");
  const [fiscalDoc, setFiscalDoc] = useState("");
  const [lastFiscalInv, setLastFiscalInv] = useState<{
    invoice: PrintableFiscalInvoice;
    items: { name: string; qty: number; subtotal: number }[];
  } | null>(null);
  const [tab, setTab] = useState<VendedorTab>("vender");
  const [products, setProducts] = useState<MerchantProduct[]>([]);
  const [services, setServices] = useState<MerchantService[]>([]);
  const [sales, setSales] = useState<Sale[]>([]);
  const [summary, setSummary] = useState<SalesSummary | null>(null);
  const [earnings, setEarnings] = useState<EarningsOverview | null>(null);
  const [categories, setCategories] = useState<Category[]>([]);
  const [movements, setMovements] = useState<StockMovement[]>([]);

  // Form crear artículo nuevo (habilitado para Vendedor)
  const [showNewArticleForm, setShowNewArticleForm] = useState(false);
  const [newProdName, setNewProdName] = useState("");
  const [newProdBrand, setNewProdBrand] = useState("");
  const [newProdCatId, setNewProdCatId] = useState("");
  const [newProdRubroId, setNewProdRubroId] = useState(merchant.rubros?.[0]?.id || "");
  const [newProdEan, setNewProdEan] = useState("");
  const [newProdUnitType, setNewProdUnitType] = useState<string>("UNIDAD");
  const [newProdPrice, setNewProdPrice] = useState("");
  const [newProdCost, setNewProdCost] = useState("");
  const [newProdStock, setNewProdStock] = useState("10");
  const [unitFilter, setUnitFilter] = useState<string>("");

  const [searchTerm, setSearchTerm] = useState("");
  const [cart, setCart] = useState<CartLine[]>([]);
  const [customerName, setCustomerName] = useState("");
  const [payMethod, setPayMethod] = useState<"CASH" | "MP_TRANSFER" | "MP_QR" | "MP_POSNET">(
    "CASH"
  );
  const [activeQr, setActiveQr] = useState<{
    qr_data: string;
    mp_external_reference: string;
    amount: string;
  } | null>(null);

  // Cargar stock
  const [stockProdId, setStockProdId] = useState("");
  const [stockQty, setStockQty] = useState("10");
  const [stockNotes, setStockNotes] = useState("");

  const [okMsg, setOkMsg] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  // Escaneo dual USB + Cámara (POS y Alta Rápida)
  const [posCameraOpen, setPosCameraOpen] = useState(false);
  const [scanBanner, setScanBanner] = useState<{
    type: "global" | "not_found";
    barcode: string;
    globalName?: string;
    globalBrand?: string | null;
    globalRubro?: string | null;
  } | null>(null);
  const [formBarcodeLoading, setFormBarcodeLoading] = useState(false);
  const [formDuplicateWarning, setFormDuplicateWarning] = useState<{
    name: string;
    price: string | null;
  } | null>(null);

  const loadPosData = useCallback(async () => {
    try {
      const [prods, svcs, cats] = await Promise.all([
        apiFetch<MerchantProduct[]>("/merchant/catalog/products", { merchantId: merchant.id }),
        apiFetch<MerchantService[]>("/merchant/catalog/services", { merchantId: merchant.id }),
        apiFetch<Category[]>("/catalog/categories?scope=PRODUCT", { auth: false, merchantId: null }),
      ]);
      setProducts(prods);
      setServices(svcs);
      setCategories(cats);
      if (prods.length > 0 && !stockProdId) {
        setStockProdId(prods[0].id);
      }
      if (cats.length > 0 && !newProdCatId) {
        setNewProdCatId(cats[0].id);
      }

      if (merchant.en_funcionamiento && merchant.operating_mode === "POS_FULL") {
        const [saleList, sumData, earnData, movs] = await Promise.all([
          apiFetch<Sale[]>("/merchant/sales?limit=40", { merchantId: merchant.id }),
          apiFetch<SalesSummary>("/merchant/sales/summary", { merchantId: merchant.id }),
          apiFetch<EarningsOverview>("/merchant/sales/earnings-overview", {
            merchantId: merchant.id,
          }),
          apiFetch<StockMovement[]>("/merchant/inventory/stock/movements?limit=30", {
            merchantId: merchant.id,
          }),
        ]);
        setSales(saleList);
        setSummary(sumData);
        setEarnings(earnData);
        setMovements(movs);
      }
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : "Error cargando datos de mostrador.");
    }
  }, [merchant.id, merchant.en_funcionamiento, merchant.operating_mode, stockProdId, newProdCatId]);

  useEffect(() => {
    loadPosData();
  }, [loadPosData]);

  const addProductToCart = (p: MerchantProduct) => {
    const price = parseFloat(p.sale_price || "0");
    setCart((prev) => {
      const found = prev.find((l) => l.key === `P-${p.id}`);
      if (found) {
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
          unit_price: price,
        },
      ];
    });
  };

  const addServiceToCart = (s: MerchantService) => {
    const price = parseFloat(s.price || "0");
    setCart((prev) => [
      ...prev,
      {
        key: `S-${s.id}-${Date.now()}`,
        item_kind: "SERVICE",
        merchant_service_id: s.id,
        name: s.master_name,
        qty: 1,
        unit_price: price,
      },
    ]);
  };

  const updateCartQty = (key: string, delta: number) => {
    setCart((prev) =>
      prev
        .map((l) => (l.key === key ? { ...l, qty: l.qty + delta } : l))
        .filter((l) => l.qty > 0)
    );
  };

  const cartTotal = cart.reduce((acc, l) => acc + l.qty * l.unit_price, 0);

  const handleCompleteSale = async () => {
    if (cart.length === 0 || isSubmittingSale) return;
    setIsSubmittingSale(true);
    setErrMsg(null);
    setOkMsg(null);
    setActiveQr(null);
    try {
      const isInstant = payMethod === "CASH" || payMethod === "MP_TRANSFER";
      const sale = await apiFetch<Sale>("/merchant/sales", {
        method: "POST",
        merchantId: merchant.id,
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
        const qr = await apiFetch<{
          qr_data: string;
          mp_external_reference: string;
          amount: string;
        }>("/merchant/payments/mp/qr", {
          method: "POST",
          merchantId: merchant.id,
          body: JSON.stringify({ sale_id: sale.id }),
        });
        setActiveQr(qr);
        const msg = `Venta ${sale.sale_number} generada. Mostrá el QR al cliente.`;
        setOkMsg(msg);
        toastInfo(msg);
      } else if (payMethod === "MP_POSNET") {
        await apiFetch("/merchant/payments/mp/point", {
          method: "POST",
          merchantId: merchant.id,
          body: JSON.stringify({ sale_id: sale.id, device_id: "PAX_A910__DEMO" }),
        });
        const msg = `Venta ${sale.sale_number} enviada al POSNET / Point.`;
        setOkMsg(msg);
        toastInfo(msg);
      } else {
        const msg = `Venta ${sale.sale_number} cobrada (${formatARS(sale.total_amount)}).`;
        setOkMsg(msg);
        toastSuccess(msg);
      }

      if (emitFiscal) {
        try {
          const cleanDoc = fiscalDoc.replace(/\D/g, "");
          const docTipo = cleanDoc.length === 11 ? 80 : cleanDoc.length >= 7 ? 96 : 99;
          const inv = await apiFetch<PrintableFiscalInvoice>("/tenant/afip/invoices", {
            method: "POST",
            merchantId: merchant.id,
            body: JSON.stringify({
              sale_id: sale.id,
              invoice_type: fiscalType,
              receptor_doc_tipo: docTipo,
              receptor_doc_nro: cleanDoc || "0",
              receptor_name: customerName.trim() || "CONSUMIDOR FINAL",
              total_amount: cartTotal.toFixed(2),
            }),
          });
          setLastFiscalInv({
            invoice: inv,
            items: cart.map((l) => ({ name: l.name, qty: l.qty, subtotal: l.qty * l.unit_price })),
          });
          toastSuccess(`Factura ${inv.invoice_type} emitida en ARCA (CAE: ${inv.cae}).`);
        } catch (afipErr) {
          toastError(
            afipErr instanceof Error ? afipErr.message : "No se pudo emitir factura ARCA."
          );
        }
      } else {
        setLastFiscalInv(null);
      }
      setFiscalDoc("");

      setLastCompletedSale(sale);
      setCart([]);
      setCustomerName("");
      await loadPosData();
    } catch (e) {
      const msg = e instanceof Error ? e.message : "No se pudo registrar la venta.";
      setErrMsg(msg);
      toastError(msg);
    } finally {
      setIsSubmittingSale(false);
    }
  };

  // Atajos de teclado de mostrador: F2 busca artículo, F4 confirma la venta
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (tab !== "vender") return;
      if (e.key === "F2") {
        e.preventDefault();
        searchInputRef.current?.focus();
      } else if (e.key === "F4" && cart.length > 0 && !isSubmittingSale) {
        e.preventDefault();
        void handleCompleteSale();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  });

  const openQuickCreatePrefilled = (
    barcode: string,
    name?: string,
    brand?: string | null
  ) => {
    setNewProdEan(barcode);
    setNewProdName((name || "").toUpperCase());
    setNewProdBrand((brand || "").toUpperCase());
    setFormDuplicateWarning(null);
    setScanBanner(null);
    setTab("articulos");
    setShowNewArticleForm(true);
  };

  const handlePosBarcodeScan = useCallback(
    async (rawCode: string) => {
      const clean = normalizeBarcodeInput(rawCode);
      if (!clean) return;
      setScanBanner(null);

      // 1. Búsqueda instantánea en el inventario ya cargado en memoria
      const localMatch = products.find(
        (p) =>
          (p.master_ean_barcode && p.master_ean_barcode.toUpperCase() === clean) ||
          (p.internal_sku && p.internal_sku.toUpperCase() === clean)
      );
      if (localMatch) {
        addProductToCart(localMatch);
        playScanBeep("ok");
        toastSuccess(
          `+1 ${localMatch.master_name.toUpperCase()} (${formatARS(localMatch.sale_price)})`
        );
        setSearchTerm("");
        return;
      }

      // 2. Fallback al endpoint unificado (inventario comercio -> Catálogo Maestro Global)
      try {
        const res = await lookupBarcode(clean, merchant.id);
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
          toastSuccess(`+1 ${mp.name.toUpperCase()} (${formatARS(mp.sale_price)})`);
          setSearchTerm("");
          return;
        }

        if (res.found_in_global && res.global_product) {
          playScanBeep("warn");
          setScanBanner({
            type: "global",
            barcode: clean,
            globalName: res.global_product.canonical_name.toUpperCase(),
            globalBrand: res.global_product.brand?.toUpperCase() || null,
            globalRubro: res.global_product.rubro?.name || null,
          });
          toastInfo(
            `Encontrado en Catálogo Maestro: ${res.global_product.canonical_name.toUpperCase()}`
          );
          return;
        }

        playScanBeep("warn");
        setScanBanner({ type: "not_found", barcode: clean });
        toastInfo(`Código ${clean} no está cargado. Podés darlo de alta ahora.`);
      } catch (e) {
        playScanBeep("error");
        toastError(e instanceof Error ? e.message : "Error consultando código de barras.");
      }
    },
    [merchant.id, products, toastError, toastInfo, toastSuccess]
  );

  useBarcodeScanner({
    enabled: tab === "vender" && !posCameraOpen,
    onScan: (code) => {
      void handlePosBarcodeScan(code);
    },
  });

  const handleFormBarcodeResolve = async (rawCode: string) => {
    const clean = normalizeBarcodeInput(rawCode);
    if (!clean) return;
    setFormBarcodeLoading(true);
    setFormDuplicateWarning(null);
    try {
      const res = await lookupBarcode(clean, merchant.id);
      if (res.found_in_merchant && res.merchant_product) {
        playScanBeep("error");
        setFormDuplicateWarning({
          name: res.merchant_product.name.toUpperCase(),
          price: res.merchant_product.sale_price,
        });
        toastError(
          `El código ${clean} ya existe en tu local: ${res.merchant_product.name.toUpperCase()}.`
        );
      } else if (res.found_in_global && res.global_product) {
        playScanBeep("ok");
        setNewProdName(res.global_product.canonical_name.toUpperCase());
        setNewProdBrand((res.global_product.brand || "").toUpperCase());
        if (res.global_product.unit_type) {
          setNewProdUnitType(res.global_product.unit_type);
        }
        toastSuccess("Autocompletado desde Catálogo Maestro. Solo cargá precio y stock.");
      } else {
        playScanBeep("warn");
        toastInfo(`Código ${clean} disponible para alta nueva.`);
      }
    } catch (e) {
      toastError(e instanceof Error ? e.message : "No se pudo consultar el código.");
    } finally {
      setFormBarcodeLoading(false);
    }
  };

  const handleCreateNewProduct = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newProdCatId) return;
    if (formDuplicateWarning) {
      toastError("Ese código de barras ya está registrado en tu local. No se puede duplicar.");
      return;
    }
    setErrMsg(null);
    setOkMsg(null);
    try {
      await apiFetch("/merchant/catalog/products/create-new", {
        method: "POST",
        merchantId: merchant.id,
        body: JSON.stringify({
          category_id: newProdCatId,
          rubro_id: newProdRubroId || merchant.rubros?.[0]?.id || null,
          name: newProdName.trim().toUpperCase(),
          brand: newProdBrand.trim() ? newProdBrand.trim().toUpperCase() : null,
          ean_barcode: normalizeBarcodeInput(newProdEan),
          unit_type: newProdUnitType,
          sale_price: newProdPrice,
          cost_price: newProdCost || null,
          stock_qty: newProdStock || "0",
        }),
      });
      setNewProdName("");
      setNewProdBrand("");
      setNewProdEan("");
      setNewProdUnitType("UNIDAD");
      setNewProdPrice("");
      setNewProdCost("");
      setNewProdStock("10");
      setFormDuplicateWarning(null);
      setShowNewArticleForm(false);
      setOkMsg("¡Artículo nuevo creado y cargado al stock! Ya podés venderlo en caja.");
      await loadPosData();
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : "No se pudo crear el artículo.");
    }
  };

  const handleLoadStock = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!stockProdId) return;
    setErrMsg(null);
    setOkMsg(null);
    try {
      await apiFetch("/merchant/inventory/stock/adjust", {
        method: "POST",
        merchantId: merchant.id,
        body: JSON.stringify({
          merchant_product_id: stockProdId,
          movement_type: "IN_PURCHASE",
          qty: stockQty,
          notes: stockNotes || "Ingreso cargado por Vendedor",
        }),
      });
      setStockNotes("");
      setOkMsg(`Stock ingresado correctamente (+${stockQty}).`);
      await loadPosData();
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : "No se pudo cargar stock.");
    }
  };

  const q = searchTerm.trim().toLowerCase();
  const filteredProducts = products.filter((p) => {
    if (
      unitFilter &&
      (p.unit_type || "UNIDAD").toUpperCase() !== unitFilter.toUpperCase()
    ) {
      return false;
    }
    return (
      !q ||
      p.master_name.toLowerCase().includes(q) ||
      (p.master_ean_barcode || "").toLowerCase().includes(q) ||
      (p.internal_sku || "").toLowerCase().includes(q)
    );
  });
  const filteredServices = services.filter(
    (s) => !q || s.master_name.toLowerCase().includes(q)
  );

  if (!merchant.en_funcionamiento || merchant.operating_mode !== "POS_FULL") {
    return (
      <div className="flex-1 flex items-center justify-center p-6">
        <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-8 max-w-md text-center space-y-3 shadow-sm">
          <ShoppingCart className="w-12 h-12 text-slate-400 mx-auto" />
          <h2 className="text-lg font-extrabold text-[var(--color-secondary)]">
            Caja de Ventas no disponible
          </h2>
          <p className="text-xs text-[var(--color-text-muted)]">
            El comercio <strong>{merchant.business_name}</strong> debe tener la membresía paga y
            el modo POS activo para habilitar la pantalla diaria de ventas. Contactá a tu
            Supervisor.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="flex-1 flex flex-col">
      {/* Barra superior de Mostrador / Vendedor */}
      <div className="bg-[var(--color-secondary-dark)] text-white px-4 py-3 border-b border-white/10">
        <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-3">
          <div>
            <span className="text-[10px] uppercase tracking-wider font-bold text-[var(--color-accent)]">
              Perfil Vendedor · Mostrador Diario
            </span>
            <h1 className="text-lg font-extrabold leading-tight">{merchant.business_name}</h1>
          </div>

          <div className="flex items-center gap-1.5 flex-wrap">
            {(
              [
                { id: "vender", label: "Vender (POS)", icon: ShoppingCart },
                { id: "caja", label: `Caja $ (${formatARS(summary?.total_revenue ?? 0)})`, icon: DollarSign },
                { id: "stock", label: "Cargar Stock", icon: Boxes },
                { id: "articulos", label: "Consultar Artículos", icon: Search },
              ] as const
            ).map((item) => {
              const Icon = item.icon;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setTab(item.id)}
                  className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-bold transition-colors cursor-pointer ${
                    tab === item.id
                      ? "bg-[var(--color-primary)] text-white shadow-sm"
                      : "bg-white/10 text-blue-100 hover:bg-white/20"
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  {item.label}
                </button>
              );
            })}
          </div>
        </div>
      </div>

      <div className="max-w-7xl w-full mx-auto px-4 py-5 space-y-4">
        {/* Panel Rápido Superior de Ganancias (habilitado según configuración del Supervisor) */}
        {earnings && (earnings.can_see_daily || earnings.can_see_monthly) && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {earnings.can_see_daily && earnings.today && (
              <div className="bg-gradient-to-r from-[var(--color-secondary)] to-[var(--color-secondary-dark)] text-white rounded-2xl p-4 shadow-xs flex items-center justify-between">
                <div>
                  <p className="text-[11px] uppercase font-bold text-[var(--color-accent)]">
                    Ganancia del Día
                  </p>
                  <p className="text-2xl font-extrabold mt-0.5">
                    {formatARS(earnings.today.profit)}
                  </p>
                  <p className="text-[11px] text-blue-200">
                    Facturado hoy: {formatARS(earnings.today.revenue)} ·{" "}
                    {earnings.today.sales_count} ventas
                  </p>
                </div>
                <span className="px-2.5 py-1 rounded-lg bg-white/10 text-[10px] font-bold">
                  HOY
                </span>
              </div>
            )}
            {earnings.can_see_monthly && earnings.month && (
              <div className="bg-[var(--color-surface)] border-2 border-[var(--color-primary)]/30 rounded-2xl p-4 shadow-xs flex items-center justify-between">
                <div>
                  <p className="text-[11px] uppercase font-bold text-[var(--color-primary)]">
                    Ganancia del Mes
                  </p>
                  <p className="text-2xl font-extrabold text-[var(--color-secondary)] mt-0.5">
                    {formatARS(earnings.month.profit)}
                  </p>
                  <p className="text-[11px] text-slate-500">
                    Facturado mes: {formatARS(earnings.month.revenue)} ·{" "}
                    {earnings.month.sales_count} ventas
                  </p>
                </div>
                <span className="px-2.5 py-1 rounded-lg bg-orange-100 text-[var(--color-primary)] text-[10px] font-bold">
                  MES
                </span>
              </div>
            )}
          </div>
        )}

        {okMsg && (
          <div className="bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs px-4 py-2.5 rounded-xl flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            <span>{okMsg}</span>
          </div>
        )}
        {errMsg && (
          <div className="bg-red-50 border border-red-200 text-red-700 text-xs px-4 py-2.5 rounded-xl">
            {errMsg}
          </div>
        )}

        {/* 1. PANTALLA DIARIA DE VENTAS */}
        {tab === "vender" && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            <div className="lg:col-span-7 bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-4 space-y-3 shadow-xs">
              <div className="flex items-center gap-2">
                <div className="flex-1 flex items-center gap-2 bg-slate-100 rounded-xl px-3 py-2">
                  <Search className="w-4 h-4 text-slate-400 shrink-0" />
                  <input
                    ref={searchInputRef}
                    type="text"
                    value={searchTerm}
                    onChange={(e) => setSearchTerm(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && searchTerm.trim()) {
                        e.preventDefault();
                        const raw = searchTerm.trim();
                        if (/^[0-9]{6,14}$/.test(raw)) {
                          void handlePosBarcodeScan(raw);
                          return;
                        }
                        const qLower = raw.toLowerCase();
                        const exact = products.find(
                          (p) =>
                            (p.master_ean_barcode &&
                              p.master_ean_barcode.toLowerCase() === qLower) ||
                            (p.internal_sku && p.internal_sku.toLowerCase() === qLower)
                        );
                        const target =
                          exact || (filteredProducts.length === 1 ? filteredProducts[0] : null);
                        if (target) {
                          addProductToCart(target);
                          playScanBeep("ok");
                          setSearchTerm("");
                          toastSuccess(`+1 ${target.master_name.toUpperCase()} agregado al ticket`);
                        } else {
                          void handlePosBarcodeScan(raw);
                        }
                      }
                    }}
                    placeholder="Buscar o escanear USB/EAN (F2 enfoca · Enter agrega · F4 cobra)..."
                    className="w-full bg-transparent text-sm focus:outline-none"
                  />
                </div>
                <button
                  type="button"
                  onClick={() => setPosCameraOpen(true)}
                  title="Escanear código de barras con cámara"
                  className="inline-flex items-center gap-1.5 px-3.5 py-2.5 rounded-xl text-xs font-extrabold bg-[#F85B1A] hover:bg-[#D9480F] text-white shadow-xs cursor-pointer shrink-0"
                >
                  <Camera className="w-4 h-4" />
                  <span className="hidden sm:inline">Cámara</span>
                </button>
              </div>

              {scanBanner && (
                <div
                  className={`rounded-xl p-3 border flex flex-wrap items-center justify-between gap-2 text-xs ${
                    scanBanner.type === "global"
                      ? "bg-emerald-50 border-emerald-300 text-emerald-900"
                      : "bg-amber-50 border-amber-300 text-amber-900"
                  }`}
                >
                  <div className="min-w-0">
                    {scanBanner.type === "global" ? (
                      <>
                        <p className="font-extrabold flex items-center gap-1">
                          <Sparkles className="w-3.5 h-3.5 text-emerald-600" />
                          Encontrado en Catálogo Maestro: {scanBanner.globalName}
                        </p>
                        <p className="text-[11px] opacity-80">
                          EAN {scanBanner.barcode}
                          {scanBanner.globalBrand ? ` · ${scanBanner.globalBrand}` : ""}
                          {scanBanner.globalRubro ? ` · ${scanBanner.globalRubro}` : ""}
                        </p>
                      </>
                    ) : (
                      <>
                        <p className="font-extrabold">
                          Código {scanBanner.barcode} no encontrado en tu local ni en el Catálogo
                          Maestro
                        </p>
                        <p className="text-[11px] opacity-80">
                          Podés darlo de alta ahora mismo con el código precargado.
                        </p>
                      </>
                    )}
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      openQuickCreatePrefilled(
                        scanBanner.barcode,
                        scanBanner.globalName,
                        scanBanner.globalBrand
                      )
                    }
                    className="px-3 py-1.5 rounded-lg text-xs font-extrabold bg-[#072083] hover:bg-[#04134D] text-white cursor-pointer shrink-0"
                  >
                    {scanBanner.type === "global"
                      ? "Agregar al catálogo y vender"
                      : "Cargar artículo nuevo"}
                  </button>
                </div>
              )}

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 max-h-[520px] overflow-y-auto pr-1">
                {filteredProducts.map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => addProductToCart(p)}
                    className="text-left p-3.5 rounded-xl border border-slate-200 hover:border-[var(--color-primary)] hover:bg-orange-50/40 transition-all cursor-pointer"
                  >
                    <p className="font-bold text-sm text-[var(--color-text-main)]">{p.master_name}</p>
                    <div className="flex items-center justify-between text-xs mt-1.5">
                      <span className="font-extrabold text-[var(--color-primary)] text-sm">
                        {formatARS(p.sale_price)}
                      </span>
                      <span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-600 font-semibold">
                        Stock: {Number(p.stock_qty)}
                      </span>
                    </div>
                  </button>
                ))}
                {filteredServices.map((s) => (
                  <button
                    key={s.id}
                    type="button"
                    onClick={() => addServiceToCart(s)}
                    className="text-left p-3.5 rounded-xl border border-slate-200 hover:border-[var(--color-secondary)] hover:bg-blue-50/40 transition-all cursor-pointer"
                  >
                    <p className="font-bold text-sm text-[var(--color-text-main)]">{s.master_name}</p>
                    <div className="flex items-center justify-between text-xs mt-1.5">
                      <span className="font-extrabold text-[var(--color-secondary)] text-sm">
                        {formatARS(s.price)}
                      </span>
                      <span className="px-2 py-0.5 rounded-full bg-blue-50 text-[var(--color-secondary)] font-semibold">
                        Servicio
                      </span>
                    </div>
                  </button>
                ))}
              </div>
            </div>

            {/* Ticket de Caja */}
            <div className="lg:col-span-5 bg-[var(--color-surface)] border-2 border-[var(--color-secondary)]/15 rounded-2xl p-4 flex flex-col justify-between gap-4 shadow-sm">
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <h2 className="font-extrabold text-base text-[var(--color-secondary)]">
                    Ticket de Venta
                  </h2>
                  {cart.length > 0 && (
                    <button
                      type="button"
                      onClick={() => setCart([])}
                      className="text-xs text-red-600 hover:underline cursor-pointer"
                    >
                      Vaciar
                    </button>
                  )}
                </div>

                <input
                  value={customerName}
                  onChange={(e) => setCustomerName(e.target.value)}
                  placeholder="Nombre del cliente (opcional)"
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
                />

                {cart.length === 0 ? (
                  <div className="py-12 text-center text-xs text-slate-400">
                    Seleccioná artículos de la izquierda para armar la venta.
                  </div>
                ) : (
                  <div className="space-y-2 max-h-64 overflow-y-auto">
                    {cart.map((l) => (
                      <div
                        key={l.key}
                        className="flex items-center justify-between gap-2 bg-slate-50 px-3 py-2 rounded-xl text-xs"
                      >
                        <div className="min-w-0">
                          <p className="font-bold truncate">{l.name}</p>
                          <p className="text-slate-500">{formatARS(l.unit_price)} c/u</p>
                        </div>
                        <div className="flex items-center gap-1.5 shrink-0">
                          <button
                            type="button"
                            onClick={() => updateCartQty(l.key, -1)}
                            className="p-1 rounded bg-slate-200 hover:bg-slate-300 cursor-pointer"
                          >
                            <Minus className="w-3 h-3" />
                          </button>
                          <span className="font-extrabold w-5 text-center">{l.qty}</span>
                          <button
                            type="button"
                            onClick={() => updateCartQty(l.key, 1)}
                            className="p-1 rounded bg-slate-200 hover:bg-slate-300 cursor-pointer"
                          >
                            <Plus className="w-3 h-3" />
                          </button>
                          <span className="font-extrabold w-16 text-right">
                            {formatARS(l.qty * l.unit_price)}
                          </span>
                          <button
                            type="button"
                            onClick={() => setCart((prev) => prev.filter((x) => x.key !== l.key))}
                            className="text-red-500 cursor-pointer"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="space-y-3 pt-3 border-t border-slate-200">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-sm">TOTAL A COBRAR</span>
                  <span className="text-2xl font-extrabold text-[var(--color-secondary)]">
                    {formatARS(cartTotal)}
                  </span>
                </div>

                <div className="grid grid-cols-2 gap-1.5 text-xs">
                  {(
                    [
                      { id: "CASH", label: "Efectivo", icon: DollarSign },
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
                        className={`flex items-center justify-center gap-1.5 py-2 rounded-xl font-bold border cursor-pointer ${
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

                {/* Opción: Facturar o NO en AFIP / ARCA (Vendedor) */}
                <div className="rounded-xl border border-slate-200 bg-slate-50 p-2.5 space-y-1.5 text-xs">
                  <label className="flex items-center justify-between gap-2 cursor-pointer">
                    <span className="font-bold text-[var(--color-secondary)]">
                      Facturar en AFIP / ARCA
                    </span>
                    <input
                      type="checkbox"
                      checked={emitFiscal}
                      onChange={(e) => setEmitFiscal(e.target.checked)}
                      className="accent-[var(--color-primary)] w-4 h-4"
                    />
                  </label>
                  {emitFiscal && (
                    <div className="grid grid-cols-3 gap-1.5">
                      <select
                        value={fiscalType}
                        onChange={(e) => setFiscalType(e.target.value as "C" | "B" | "A")}
                        className="rounded-lg border border-slate-300 bg-white px-2 py-1 text-xs font-bold"
                      >
                        <option value="C">FC C</option>
                        <option value="B">FC B</option>
                        <option value="A">FC A</option>
                      </select>
                      <input
                        value={fiscalDoc}
                        onChange={(e) => setFiscalDoc(e.target.value.replace(/\D/g, ""))}
                        maxLength={11}
                        placeholder="DNI / CUIT (opc.)"
                        className="col-span-2 rounded-lg border border-slate-300 bg-white px-2 py-1 text-xs font-mono"
                      />
                    </div>
                  )}
                </div>

                <button
                  type="button"
                  disabled={cart.length === 0}
                  onClick={handleCompleteSale}
                  className="w-full py-3 rounded-xl font-extrabold text-sm bg-[var(--color-primary)] hover:bg-[var(--color-primary-hover)] text-white shadow-md disabled:opacity-40 cursor-pointer"
                >
                  {emitFiscal
                    ? `Cobrar y Facturar ARCA (${formatARS(cartTotal)})`
                    : `Cobrar Venta Sin AFIP (${formatARS(cartTotal)})`}
                </button>

                {lastFiscalInv && (
                  <div className="bg-emerald-50 border border-emerald-200 rounded-xl p-3 text-xs space-y-1.5">
                    <p className="font-extrabold text-emerald-800">
                      Factura {lastFiscalInv.invoice.invoice_type} · CAE{" "}
                      <span className="font-mono">{lastFiscalInv.invoice.cae}</span>
                    </p>
                    <button
                      type="button"
                      onClick={() =>
                        printFiscalInvoice(merchant, lastFiscalInv.invoice, lastFiscalInv.items)
                      }
                      className="w-full py-1.5 rounded-lg font-extrabold bg-[#072083] text-white cursor-pointer"
                    >
                      Imprimir Factura ARCA (con Logo y QR)
                    </button>
                  </div>
                )}

                {activeQr && (
                  <div className="bg-blue-50 border border-blue-200 rounded-xl p-3 text-xs space-y-1.5">
                    <p className="font-bold text-[var(--color-secondary)]">
                      QR generado por {formatARS(activeQr.amount)}
                    </p>
                    <p className="font-mono text-[10px] break-all bg-white p-2 rounded">
                      {activeQr.qr_data}
                    </p>
                  </div>
                )}

                {lastCompletedSale && (
                  <div className="bg-emerald-50 border border-emerald-200 rounded-xl p-3 text-xs space-y-2">
                    <p className="font-bold text-emerald-800">
                      Última venta: {lastCompletedSale.sale_number} ({formatARS(lastCompletedSale.total_amount)})
                    </p>
                    <div className="flex gap-2">
                      <button
                        type="button"
                        onClick={() => printSaleReceipt(merchant, lastCompletedSale)}
                        className="flex-1 py-1.5 px-2.5 rounded-lg bg-[var(--color-secondary)] text-white font-bold cursor-pointer"
                      >
                        Imprimir Ticket
                      </button>
                      <a
                        href={buildReceiptWhatsAppUrl(merchant, lastCompletedSale)}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="flex-1 py-1.5 px-2.5 rounded-lg bg-emerald-600 text-white font-bold text-center"
                      >
                        Enviar WhatsApp
                      </a>
                    </div>
                  </div>
                )}
              </div>
            </div>
          </div>
        )}

        {/* 2. VER CAJA $ */}
        {tab === "caja" && (
          <div className="space-y-4">
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div className="bg-[var(--color-secondary)] text-white rounded-2xl p-4">
                <p className="text-xs text-blue-200">Total Caja $</p>
                <p className="text-2xl font-extrabold mt-1">
                  {formatARS(summary?.total_revenue ?? 0)}
                </p>
                <p className="text-[11px] text-blue-200 mt-0.5">
                  {summary?.paid_sales_count ?? 0} ventas pagas
                </p>
              </div>
              <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-4">
                <p className="text-xs text-slate-500">Efectivo</p>
                <p className="text-xl font-extrabold text-emerald-700 mt-1">
                  {formatARS(summary?.by_payment_method?.CASH ?? 0)}
                </p>
              </div>
              <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-4">
                <p className="text-xs text-slate-500">QR + POSNET MP</p>
                <p className="text-xl font-extrabold text-[#009EE3] mt-1">
                  {formatARS(
                    Number(summary?.by_payment_method?.MP_QR ?? 0) +
                      Number(summary?.by_payment_method?.MP_POSNET ?? 0)
                  )}
                </p>
              </div>
              <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-4">
                <p className="text-xs text-slate-500">Transferencia MP</p>
                <p className="text-xl font-extrabold text-[var(--color-primary)] mt-1">
                  {formatARS(summary?.by_payment_method?.MP_TRANSFER ?? 0)}
                </p>
              </div>
            </div>

            <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-4">
              <h3 className="font-bold text-sm mb-3">Ventas registradas ({sales.length})</h3>
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="bg-slate-50 text-slate-500 uppercase">
                    <tr>
                      <th className="p-2">Ticket</th>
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
                        <td className="p-2 font-semibold">{s.status}</td>
                        <td className="p-2 font-mono text-[11px] text-[var(--color-secondary)]">
                          {s.review_token}
                        </td>
                        <td className="p-2">
                          <div className="flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => printSaleReceipt(merchant, s)}
                              className="px-2 py-1 rounded-md bg-slate-100 hover:bg-slate-200 text-slate-800 font-bold cursor-pointer"
                            >
                              Imprimir
                            </button>
                            <a
                              href={buildReceiptWhatsAppUrl(merchant, s)}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="px-2 py-1 rounded-md bg-emerald-600 hover:bg-emerald-700 text-white font-bold"
                            >
                              WhatsApp
                            </a>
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

        {/* 3. CARGAR STOCK */}
        {tab === "stock" && (
          <div className="space-y-4">
            <form
              onSubmit={handleLoadStock}
              className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-4 grid grid-cols-1 sm:grid-cols-4 gap-3 items-end"
            >
              <div className="sm:col-span-2">
                <label className="block text-xs font-bold mb-1">Artículo</label>
                <select
                  value={stockProdId}
                  onChange={(e) => setStockProdId(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
                >
                  {products.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.master_name} (Stock actual: {Number(p.stock_qty)})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-bold mb-1">Cantidad a ingresar (+)</label>
                <input
                  type="number"
                  required
                  min={1}
                  step="0.001"
                  value={stockQty}
                  onChange={(e) => setStockQty(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
                />
              </div>
              <button
                type="submit"
                className="py-2 px-4 rounded-xl text-xs font-bold bg-[var(--color-primary)] hover:bg-[var(--color-primary-hover)] text-white cursor-pointer"
              >
                + Cargar Stock
              </button>
              <div className="sm:col-span-4">
                <input
                  value={stockNotes}
                  onChange={(e) => setStockNotes(e.target.value)}
                  placeholder="Observación opcional (ej: Remito proveedor #123)"
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
                />
              </div>
            </form>

            <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-4">
              <h3 className="font-bold text-sm mb-2">Últimos movimientos de stock</h3>
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="bg-slate-50 text-slate-500 uppercase">
                    <tr>
                      <th className="p-2">Tipo</th>
                      <th className="p-2">Cantidad</th>
                      <th className="p-2">Saldo</th>
                      <th className="p-2">Notas</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {movements.map((mv) => (
                      <tr key={mv.id}>
                        <td className="p-2 font-bold">{mv.movement_type}</td>
                        <td className="p-2 font-bold">
                          {Number(mv.qty_delta) >= 0
                            ? `+${Number(mv.qty_delta)}`
                            : Number(mv.qty_delta)}
                        </td>
                        <td className="p-2">{Number(mv.balance_after)}</td>
                        <td className="p-2 text-slate-500">{mv.notes || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}

        {/* 4. CONSULTAR Y CREAR ARTÍCULOS NUEVOS */}
        {tab === "articulos" && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex-1 min-w-[240px] flex items-center gap-2 bg-white border border-slate-200 rounded-xl px-3 py-2">
                <Search className="w-4 h-4 text-slate-400" />
                <input
                  type="text"
                  value={searchTerm}
                  onChange={(e) => setSearchTerm(e.target.value)}
                  placeholder="Consultar precio o stock por nombre, marca o código de barras..."
                  className="w-full bg-transparent text-sm focus:outline-none"
                />
              </div>
              <button
                type="button"
                onClick={() => setShowNewArticleForm((v) => !v)}
                className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl text-xs font-bold bg-[var(--color-primary)] hover:bg-[var(--color-primary-hover)] text-white shadow-xs cursor-pointer"
              >
                <Plus className="w-4 h-4" />
                {showNewArticleForm ? "Cerrar formulario" : "Crear artículo nuevo"}
              </button>
            </div>

            {showNewArticleForm && (
              <form
                onSubmit={handleCreateNewProduct}
                className="bg-[var(--color-surface)] border-2 border-[var(--color-primary)]/40 rounded-2xl p-4 space-y-3 shadow-xs"
              >
                <h3 className="font-extrabold text-sm text-[var(--color-secondary)]">
                  Cargar artículo nuevo al local
                </h3>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                  <input
                    required
                    value={newProdName}
                    onChange={(e) => setNewProdName(e.target.value)}
                    placeholder="Nombre del artículo (ej: Cable 2.5mm x 100m)"
                    className="rounded-xl border border-slate-300 px-3 py-2 text-xs"
                  />
                  <input
                    value={newProdBrand}
                    onChange={(e) => setNewProdBrand(e.target.value)}
                    placeholder="Marca (opcional)"
                    className="rounded-xl border border-slate-300 px-3 py-2 text-xs"
                  />
                  <select
                    value={newProdCatId}
                    onChange={(e) => setNewProdCatId(e.target.value)}
                    className="rounded-xl border border-slate-300 px-3 py-2 text-xs"
                  >
                    {categories.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                  {merchant.rubros && merchant.rubros.length > 0 && (
                    <select
                      value={newProdRubroId}
                      onChange={(e) => setNewProdRubroId(e.target.value)}
                      className="rounded-xl border border-slate-300 px-3 py-2 text-xs font-semibold"
                    >
                      {merchant.rubros.map((r) => (
                        <option key={r.id} value={r.id}>
                          Rubro: {r.name}
                        </option>
                      ))}
                    </select>
                  )}
                  <div className="sm:col-span-3">
                    <BarcodeScannerInput
                      value={newProdEan}
                      onChange={(val) => {
                        setNewProdEan(val);
                        setFormDuplicateWarning(null);
                      }}
                      onResolve={handleFormBarcodeResolve}
                      loading={formBarcodeLoading}
                      label="Código de barras EAN (opcional · escaneá con USB o Cámara para autocompletar)"
                      helperText="Dejalo vacío si el artículo no tiene código de barras."
                    />
                    {formDuplicateWarning && (
                      <div className="mt-2 bg-red-50 border border-red-200 text-red-700 rounded-xl px-3 py-2 text-xs font-semibold flex items-center gap-2">
                        <AlertTriangle className="w-4 h-4 shrink-0" />
                        <span>
                          Este código ya existe en tu local:{" "}
                          <strong>{formDuplicateWarning.name}</strong> (
                          {formatARS(formDuplicateWarning.price)}). No se puede duplicar.
                        </span>
                      </div>
                    )}
                  </div>
                  <select
                    value={newProdUnitType}
                    onChange={(e) => setNewProdUnitType(e.target.value)}
                    className="rounded-xl border border-slate-300 px-3 py-2 text-xs font-semibold bg-white"
                  >
                    {UNIT_TYPE_OPTIONS.map((u) => (
                      <option key={u} value={u}>
                        Tipo de unidad: {u}
                      </option>
                    ))}
                  </select>
                  <input
                    type="number"
                    required
                    min={0}
                    step="0.01"
                    value={newProdPrice}
                    onChange={(e) => setNewProdPrice(e.target.value)}
                    placeholder="Precio de venta ($)"
                    className="rounded-xl border border-slate-300 px-3 py-2 text-xs font-bold"
                  />
                  <input
                    type="number"
                    min={0}
                    step="0.01"
                    value={newProdCost}
                    onChange={(e) => setNewProdCost(e.target.value)}
                    placeholder="Costo unitario ($, opcional)"
                    className="rounded-xl border border-slate-300 px-3 py-2 text-xs"
                  />
                  <input
                    type="number"
                    required
                    min={0}
                    step="0.001"
                    value={newProdStock}
                    onChange={(e) => setNewProdStock(e.target.value)}
                    placeholder="Stock inicial"
                    className="rounded-xl border border-slate-300 px-3 py-2 text-xs"
                  />
                  <button
                    type="submit"
                    className="sm:col-span-2 py-2 px-4 rounded-xl text-xs font-bold bg-[var(--color-secondary)] hover:bg-[var(--color-secondary-dark)] text-white cursor-pointer"
                  >
                    Guardar artículo nuevo y cargar al stock
                  </button>
                </div>
              </form>
            )}

            <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-xs font-bold text-slate-600">
                  Listado de artículos ({filteredProducts.length})
                </p>
                <select
                  value={unitFilter}
                  onChange={(e) => setUnitFilter(e.target.value)}
                  className="rounded-xl border border-slate-300 px-3 py-1.5 text-xs font-semibold bg-white"
                >
                  <option value="">Tipo de unidad: Todas</option>
                  {UNIT_TYPE_OPTIONS.map((u) => (
                    <option key={u} value={u}>
                      {u}
                    </option>
                  ))}
                </select>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="bg-slate-50 text-slate-500 uppercase">
                    <tr>
                      <th className="p-2.5">Tipo</th>
                      <th className="p-2.5">Artículo</th>
                      <th className="p-2.5">Unidad</th>
                      <th className="p-2.5">Código EAN / SKU</th>
                      <th className="p-2.5">Precio</th>
                      <th className="p-2.5">Stock Disponible</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {filteredProducts.map((p) => (
                      <tr key={p.id}>
                        <td className="p-2.5 font-bold text-[var(--color-primary)]">Producto</td>
                        <td className="p-2.5 font-semibold">{p.master_name}</td>
                        <td className="p-2.5">
                          <span className="px-2 py-0.5 rounded bg-slate-100 text-[#072083] text-[10px] font-bold">
                            {p.unit_type || "UNIDAD"}
                          </span>
                        </td>
                        <td className="p-2.5 font-mono text-slate-500">
                          {p.master_ean_barcode || p.internal_sku || "—"}
                        </td>
                        <td className="p-2.5 font-extrabold text-[var(--color-secondary)]">
                          {formatARS(p.sale_price)}
                        </td>
                        <td className="p-2.5 font-bold">{Number(p.stock_qty)}</td>
                      </tr>
                    ))}
                    {filteredServices.map((s) => (
                      <tr key={s.id}>
                        <td className="p-2.5 font-bold text-[var(--color-secondary)]">Servicio</td>
                        <td className="p-2.5 font-semibold">{s.master_name}</td>
                        <td className="p-2.5 text-slate-400">—</td>
                        <td className="p-2.5 font-extrabold text-[var(--color-secondary)]">
                          {formatARS(s.price)}
                        </td>
                        <td className="p-2.5 text-slate-500">Disponible</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}
      </div>

      <BarcodeCameraModal
        open={posCameraOpen}
        onClose={() => setPosCameraOpen(false)}
        onDetected={(code) => void handlePosBarcodeScan(code)}
        title="Escanear artículo para la caja"
      />
    </div>
  );
}
