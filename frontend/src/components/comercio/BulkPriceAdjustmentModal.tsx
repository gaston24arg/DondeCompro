"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Clock,
  History,
  Loader2,
  Percent,
  RotateCcw,
  Search,
  Sparkles,
  TrendingDown,
  TrendingUp,
  X,
} from "lucide-react";
import { ApiError, apiFetch, formatARS } from "@/lib/api";
import { useToast } from "@/components/ToastProvider";
import type { MerchantProduct } from "@/lib/types";

type ApplyToTarget = "sale_price" | "cost_price";
type RoundingMode = "none" | "round_10" | "round_50" | "round_100";
type ModalTab = "new" | "history";

interface TaxonomyNode {
  id: string;
  slug: string;
  name: string;
}

interface TaxonomyCategory extends TaxonomyNode {
  subcategories: TaxonomyNode[];
}

interface TaxonomyRubro extends TaxonomyNode {
  categories: TaxonomyCategory[];
}

interface TaxonomyTree {
  rubros: TaxonomyRubro[];
}

interface PreviewItem {
  product_id: string;
  barcode: string | null;
  product_name: string;
  brand: string | null;
  previous_cost_price: string | null;
  new_cost_price: string | null;
  previous_sale_price: string | null;
  new_sale_price: string | null;
  sale_diff_amount: string | null;
  sale_diff_percent: string | null;
}

interface PreviewResponse {
  batch_id: string;
  status: string;
  percentage: string;
  apply_to: ApplyToTarget;
  target_margin_percent: string | null;
  rounding_mode: RoundingMode;
  affected_count: number;
  skipped_without_base_price: number;
  expires_at: string;
  filters: Record<string, unknown>;
  items: PreviewItem[];
}

interface CommitResponse {
  batch_id: string;
  status: string;
  affected_count: number;
  price_logs_created: number;
  committed_at: string;
}

interface HistoryItem {
  batch_id: string;
  status: string;
  user_name: string | null;
  percentage: string;
  apply_to: string;
  target_margin_percent: string | null;
  rounding_mode: string;
  affected_count: number;
  filters: Record<string, unknown>;
  created_at: string;
  committed_at: string | null;
  reverted_at: string | null;
}

interface HistoryResponse {
  total: number;
  limit: number;
  offset: number;
  items: HistoryItem[];
}

interface BulkPriceAdjustmentModalProps {
  open: boolean;
  initialTab?: ModalTab;
  merchantId: string;
  merchantName: string;
  myProducts: MerchantProduct[];
  onClose: () => void;
  onCommitted: (batchId: string, affectedCount: number, percentage: string) => void;
  onReverted: () => void;
}

const QUICK_PERCENTS = [5, 10, 15, 20, -10];

const ROUNDING_LABELS: Record<RoundingMode, string> = {
  none: "Sin redondeo (exacto)",
  round_10: "Múltiplos de $10",
  round_50: "Múltiplos de $50",
  round_100: "Múltiplos de $100",
};

export default function BulkPriceAdjustmentModal({
  open,
  initialTab = "new",
  merchantId,
  merchantName,
  myProducts,
  onClose,
  onCommitted,
  onReverted,
}: BulkPriceAdjustmentModalProps) {
  const { toastSuccess, toastError } = useToast();
  const [activeTab, setActiveTab] = useState<ModalTab>(initialTab);
  const [step, setStep] = useState<1 | 2>(1);

  // Taxonomía desde /api/v1/catalog/taxonomy
  const [taxonomy, setTaxonomy] = useState<TaxonomyTree | null>(null);
  const [taxLoading, setTaxLoading] = useState(false);

  // Paso 1: filtros y reglas
  const [rubroId, setRubroId] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [subcategoryId, setSubcategoryId] = useState("");
  const [brand, setBrand] = useState("");
  const [onlyActive, setOnlyActive] = useState(true);
  const [percentageStr, setPercentageStr] = useState("10");
  const [applyTo, setApplyTo] = useState<ApplyToTarget>("sale_price");
  const [targetMarginStr, setTargetMarginStr] = useState("");
  const [roundingMode, setRoundingMode] = useState<RoundingMode>("round_50");
  const [formError, setFormError] = useState<string | null>(null);

  // Paso 2: preview y exclusiones
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewData, setPreviewData] = useState<PreviewResponse | null>(null);
  const [excludedIds, setExcludedIds] = useState<Set<string>>(new Set());
  const [previewSearch, setPreviewSearch] = useState("");
  const [previewExpired, setPreviewExpired] = useState(false);

  // Confirmación y doble confirmación
  const [showSafetyConfirm, setShowSafetyConfirm] = useState(false);
  const [committing, setCommitting] = useState(false);

  // Historial y reversión
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyData, setHistoryData] = useState<HistoryResponse>({
    total: 0,
    limit: 20,
    offset: 0,
    items: [],
  });
  const [revertTarget, setRevertTarget] = useState<HistoryItem | null>(null);
  const [reverting, setReverting] = useState(false);

  useEffect(() => {
    if (open) {
      setActiveTab(initialTab);
      setFormError(null);
      setPreviewExpired(false);
    }
  }, [open, initialTab]);

  // Cargar taxonomía al abrir
  useEffect(() => {
    if (!open || taxonomy) return;
    setTaxLoading(true);
    apiFetch<TaxonomyTree>("/catalog/taxonomy", { auth: false, merchantId: null })
      .then((res) => setTaxonomy(res))
      .catch(() => setTaxonomy({ rubros: [] }))
      .finally(() => setTaxLoading(false));
  }, [open, taxonomy]);

  const loadHistory = useCallback(async () => {
    if (!merchantId) return;
    setHistoryLoading(true);
    try {
      const res = await apiFetch<HistoryResponse>(
        "/tenant/prices/bulk-adjust/history?limit=30&offset=0",
        { merchantId }
      );
      setHistoryData(res);
    } catch (err) {
      toastError(err instanceof Error ? err.message : "No se pudo cargar el historial.");
    } finally {
      setHistoryLoading(false);
    }
  }, [merchantId, toastError]);

  useEffect(() => {
    if (open && activeTab === "history") {
      void loadHistory();
    }
  }, [open, activeTab, loadHistory]);

  // Marcas disponibles en el inventario del comercio
  const merchantBrands = useMemo(() => {
    const set = new Set<string>();
    for (const p of myProducts) {
      if (p.master_brand && p.master_brand.trim()) {
        set.add(p.master_brand.trim());
      }
    }
    return Array.from(set).sort((a, b) => a.localeCompare(b, "es"));
  }, [myProducts]);

  // Estimador rápido local de artículos coincidentes (cuando no se filtró por subcategoría global)
  const localMatchEstimate = useMemo(() => {
    return myProducts.filter((p) => {
      if (onlyActive && !p.is_available) return false;
      if (brand.trim()) {
        const bNorm = (p.master_brand || "").trim().toLowerCase();
        if (bNorm !== brand.trim().toLowerCase()) return false;
      }
      return true;
    }).length;
  }, [myProducts, onlyActive, brand]);

  const categoriesForRubro = useMemo(() => {
    if (!taxonomy || !rubroId) return [];
    return taxonomy.rubros.find((r) => r.id === rubroId)?.categories ?? [];
  }, [taxonomy, rubroId]);

  const subcategoriesForCat = useMemo(() => {
    if (!categoryId) return [];
    return categoriesForRubro.find((c) => c.id === categoryId)?.subcategories ?? [];
  }, [categoriesForRubro, categoryId]);

  // Mapa rápido id -> nombre para mostrar filtros legibles en el historial
  const taxonomyNameById = useMemo(() => {
    const map = new Map<string, string>();
    if (!taxonomy) return map;
    for (const r of taxonomy.rubros) {
      map.set(r.id, r.name);
      for (const c of r.categories) {
        map.set(c.id, c.name);
        for (const s of c.subcategories) {
          map.set(s.id, s.name);
        }
      }
    }
    return map;
  }, [taxonomy]);

  const pctNum = Number(percentageStr);
  const isPositivePct = !Number.isNaN(pctNum) && pctNum > 0;
  const isNegativePct = !Number.isNaN(pctNum) && pctNum < 0;

  const handleGeneratePreview = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    setFormError(null);
    setPreviewExpired(false);

    if (Number.isNaN(pctNum) || pctNum === 0) {
      setFormError("Ingresá un porcentaje distinto de 0% (ej. 10 o -5).");
      return;
    }
    if (pctNum < -95 || pctNum > 1000) {
      setFormError("El porcentaje debe estar entre -95% y +1000%.");
      return;
    }

    setPreviewLoading(true);
    try {
      const res = await apiFetch<PreviewResponse>("/tenant/prices/bulk-adjust/preview", {
        method: "POST",
        merchantId,
        body: JSON.stringify({
          percentage: pctNum.toFixed(2),
          apply_to: applyTo,
          target_margin_percent:
            applyTo === "cost_price" && targetMarginStr.trim() !== ""
              ? Number(targetMarginStr).toFixed(2)
              : null,
          rounding_mode: roundingMode,
          rubro_id: rubroId || null,
          category_id: categoryId || null,
          subcategory_id: subcategoryId || null,
          brand: brand.trim() || null,
          only_active: onlyActive,
          excluded_product_ids: [],
        }),
      });
      setPreviewData(res);
      setExcludedIds(new Set());
      setPreviewSearch("");
      setStep(2);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Error generando vista previa.";
      setFormError(msg);
      toastError(msg);
    } finally {
      setPreviewLoading(false);
    }
  };

  const filteredPreviewItems = useMemo(() => {
    if (!previewData) return [];
    const q = previewSearch.trim().toLowerCase();
    if (!q) return previewData.items;
    return previewData.items.filter(
      (it) =>
        it.product_name.toLowerCase().includes(q) ||
        (it.brand || "").toLowerCase().includes(q) ||
        (it.barcode || "").toLowerCase().includes(q)
    );
  }, [previewData, previewSearch]);

  const selectedItems = useMemo(() => {
    if (!previewData) return [];
    return previewData.items.filter((it) => !excludedIds.has(it.product_id));
  }, [previewData, excludedIds]);

  const previewKpis = useMemo(() => {
    if (selectedItems.length === 0) {
      return { count: 0, avgPct: 0, avgOld: 0, avgNew: 0 };
    }
    let sumOld = 0;
    let sumNew = 0;
    let countSale = 0;
    let sumPct = 0;
    let countPct = 0;
    for (const it of selectedItems) {
      if (it.previous_sale_price !== null && it.new_sale_price !== null) {
        sumOld += Number(it.previous_sale_price);
        sumNew += Number(it.new_sale_price);
        countSale += 1;
      }
      if (it.sale_diff_percent !== null) {
        sumPct += Number(it.sale_diff_percent);
        countPct += 1;
      }
    }
    return {
      count: selectedItems.length,
      avgPct: countPct > 0 ? sumPct / countPct : 0,
      avgOld: countSale > 0 ? sumOld / countSale : 0,
      avgNew: countSale > 0 ? sumNew / countSale : 0,
    };
  }, [selectedItems]);

  const toggleItemSelection = (productId: string) => {
    setExcludedIds((prev) => {
      const next = new Set(prev);
      if (next.has(productId)) {
        next.delete(productId);
      } else {
        next.add(productId);
      }
      return next;
    });
  };

  const toggleAllVisible = () => {
    const allVisibleSelected =
      filteredPreviewItems.length > 0 &&
      filteredPreviewItems.every((it) => !excludedIds.has(it.product_id));
    setExcludedIds((prev) => {
      const next = new Set(prev);
      for (const it of filteredPreviewItems) {
        if (allVisibleSelected) {
          next.add(it.product_id);
        } else {
          next.delete(it.product_id);
        }
      }
      return next;
    });
  };

  const executeCommit = async () => {
    if (!previewData || selectedItems.length === 0) return;
    setShowSafetyConfirm(false);
    setCommitting(true);
    try {
      const res = await apiFetch<CommitResponse>(
        `/tenant/prices/bulk-adjust/${previewData.batch_id}/commit`,
        {
          method: "POST",
          merchantId,
          body: JSON.stringify({
            excluded_product_ids: Array.from(excludedIds),
          }),
        }
      );
      toastSuccess(`Precios actualizados en ${res.affected_count} artículo(s).`);
      onCommitted(res.batch_id, res.affected_count, previewData.percentage);
      setStep(1);
      setPreviewData(null);
      onClose();
    } catch (err) {
      if (err instanceof ApiError && err.status === 410) {
        setPreviewExpired(true);
        toastError("La vista previa expiró (más de 24 hs). Regenerala para continuar.");
      } else {
        toastError(err instanceof Error ? err.message : "No se pudieron aplicar los precios.");
      }
    } finally {
      setCommitting(false);
    }
  };

  const handleRequestCommit = () => {
    if (!previewData || selectedItems.length === 0) return;
    const absPct = Math.abs(Number(previewData.percentage));
    if (absPct > 30 || selectedItems.length > 100) {
      setShowSafetyConfirm(true);
    } else {
      void executeCommit();
    }
  };

  const handleConfirmRevert = async () => {
    if (!revertTarget) return;
    setReverting(true);
    try {
      const res = await apiFetch<{ reverted_count: number }>(
        `/tenant/prices/bulk-adjust/${revertTarget.batch_id}/revert`,
        { method: "POST", merchantId }
      );
      toastSuccess(`Se restauraron los precios anteriores de ${res.reverted_count} artículo(s).`);
      setRevertTarget(null);
      await loadHistory();
      onReverted();
    } catch (err) {
      toastError(err instanceof Error ? err.message : "Error al revertir el lote.");
    } finally {
      setReverting(false);
    }
  };

  const formatFiltersSummary = (filters: Record<string, unknown>): string => {
    const parts: string[] = [];
    if (typeof filters.rubro_id === "string" && filters.rubro_id) {
      parts.push(`Rubro: ${taxonomyNameById.get(filters.rubro_id) || "Seleccionado"}`);
    }
    if (typeof filters.category_id === "string" && filters.category_id) {
      parts.push(`Cat.: ${taxonomyNameById.get(filters.category_id) || "Seleccionada"}`);
    }
    if (typeof filters.subcategory_id === "string" && filters.subcategory_id) {
      parts.push(`Subcat.: ${taxonomyNameById.get(filters.subcategory_id) || "Seleccionada"}`);
    }
    if (typeof filters.brand === "string" && filters.brand) {
      parts.push(`Marca: ${filters.brand}`);
    }
    if (parts.length === 0) {
      return filters.only_active === false ? "Todo el catálogo" : "Todo el catálogo activo";
    }
    return parts.join(" • ");
  };

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 bg-slate-950/70 backdrop-blur-xs flex items-center justify-center p-2 sm:p-4">
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl shadow-2xl w-full max-w-5xl max-h-[92vh] flex flex-col overflow-hidden">
        {/* Header del modal */}
        <div className="px-5 py-4 bg-[#072083] text-white flex flex-wrap items-center justify-between gap-3 shrink-0">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-[#F85B1A] flex items-center justify-center shadow-sm">
              <Percent className="w-5 h-5 text-white" />
            </div>
            <div>
              <h2 className="text-base sm:text-lg font-extrabold leading-tight">
                Remarcación Masiva de Precios
              </h2>
              <p className="text-xs text-blue-200">
                {merchantName} · Vista previa segura, confirmación atómica y reversión en 1 clic
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <div className="flex bg-white/10 p-1 rounded-xl text-xs font-bold">
              <button
                type="button"
                onClick={() => setActiveTab("new")}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg transition-colors cursor-pointer ${
                  activeTab === "new"
                    ? "bg-[#F85B1A] text-white shadow-xs"
                    : "text-blue-100 hover:bg-white/10"
                }`}
              >
                <Sparkles className="w-3.5 h-3.5" />
                Nueva Remarcación
              </button>
              <button
                type="button"
                onClick={() => setActiveTab("history")}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg transition-colors cursor-pointer ${
                  activeTab === "history"
                    ? "bg-[#F5B700] text-slate-950 shadow-xs"
                    : "text-blue-100 hover:bg-white/10"
                }`}
              >
                <History className="w-3.5 h-3.5" />
                Historial y Reversiones
              </button>
            </div>

            <button
              type="button"
              onClick={onClose}
              aria-label="Cerrar"
              className="p-2 rounded-xl hover:bg-white/15 text-blue-100 cursor-pointer"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        {/* Contenido con scroll */}
        <div className="flex-1 overflow-y-auto p-5 bg-[#F8FAFC] dark:bg-slate-950">
          {/* ================= PESTAÑA 1: NUEVA REMARCACIÓN ================= */}
          {activeTab === "new" && (
            <div className="space-y-5">
              {/* Indicador de pasos */}
              <div className="flex items-center gap-3 text-xs font-bold">
                <div
                  className={`inline-flex items-center gap-2 px-3 py-1.5 rounded-full ${
                    step === 1
                      ? "bg-[#072083] text-white"
                      : "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
                  }`}
                >
                  <span>1</span>
                  <span>Reglas y Filtros</span>
                </div>
                <ArrowRight className="w-4 h-4 text-slate-400" />
                <div
                  className={`inline-flex items-center gap-2 px-3 py-1.5 rounded-full ${
                    step === 2
                      ? "bg-[#F85B1A] text-white"
                      : "bg-slate-200 text-slate-600 dark:bg-slate-800 dark:text-slate-400"
                  }`}
                >
                  <span>2</span>
                  <span>Vista Previa y Confirmación</span>
                </div>
              </div>

              {/* ---------------- PASO 1: REGLAS Y FILTROS ---------------- */}
              {step === 1 && (
                <form onSubmit={handleGeneratePreview} className="space-y-5">
                  {formError && (
                    <div className="bg-red-50 dark:bg-red-950/60 border border-red-200 dark:border-red-900 text-red-700 dark:text-red-300 rounded-xl px-4 py-3 text-xs font-semibold flex items-center gap-2">
                      <AlertTriangle className="w-4 h-4 shrink-0" />
                      {formError}
                    </div>
                  )}

                  {/* Tarjeta 1: Alcance y Filtros */}
                  <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 sm:p-5 space-y-4 shadow-2xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <h3 className="text-sm font-extrabold text-[#072083] dark:text-blue-300">
                          1. Alcance y Filtros del Catálogo
                        </h3>
                        <p className="text-xs text-slate-500 dark:text-slate-400">
                          Dejá los filtros vacíos para aplicar el ajuste a todo tu inventario.
                        </p>
                      </div>
                      <span className="px-3 py-1 rounded-full text-xs font-bold bg-blue-50 dark:bg-blue-950 text-[#072083] dark:text-blue-200 border border-blue-200/70 dark:border-blue-800 tabular-nums">
                        {rubroId || categoryId || subcategoryId
                          ? "Filtro taxonómico activo"
                          : `~${localMatchEstimate} artículo(s) coinciden`}
                      </span>
                    </div>

                    {taxLoading ? (
                      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                        {[1, 2, 3].map((k) => (
                          <div
                            key={k}
                            className="h-10 rounded-xl bg-slate-200 dark:bg-slate-800 animate-pulse"
                          />
                        ))}
                      </div>
                    ) : (
                      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
                        <div>
                          <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                            Rubro (opcional)
                          </label>
                          <select
                            value={rubroId}
                            onChange={(e) => {
                              setRubroId(e.target.value);
                              setCategoryId("");
                              setSubcategoryId("");
                            }}
                            className="w-full px-3 py-2.5 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
                          >
                            <option value="">Todos los rubros</option>
                            {taxonomy?.rubros.map((r) => (
                              <option key={r.id} value={r.id}>
                                {r.name}
                              </option>
                            ))}
                          </select>
                        </div>

                        <div>
                          <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                            Categoría (opcional)
                          </label>
                          <select
                            value={categoryId}
                            onChange={(e) => {
                              setCategoryId(e.target.value);
                              setSubcategoryId("");
                            }}
                            disabled={!rubroId}
                            className="w-full px-3 py-2.5 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 disabled:opacity-50"
                          >
                            <option value="">Todas las categorías</option>
                            {categoriesForRubro.map((c) => (
                              <option key={c.id} value={c.id}>
                                {c.name}
                              </option>
                            ))}
                          </select>
                        </div>

                        <div>
                          <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                            Subcategoría / Subrubro
                          </label>
                          <select
                            value={subcategoryId}
                            onChange={(e) => setSubcategoryId(e.target.value)}
                            disabled={!categoryId}
                            className="w-full px-3 py-2.5 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 disabled:opacity-50"
                          >
                            <option value="">Todas las subcategorías</option>
                            {subcategoriesForCat.map((s) => (
                              <option key={s.id} value={s.id}>
                                {s.name}
                              </option>
                            ))}
                          </select>
                        </div>
                      </div>
                    )}

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 items-end pt-1">
                      <div className="text-xs">
                        <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                          Marca (opcional, autocompletado de tu inventario)
                        </label>
                        <input
                          type="text"
                          list="dc-merchant-brands-list"
                          value={brand}
                          onChange={(e) => setBrand(e.target.value)}
                          placeholder="Ej. Coca-Cola, Guaymallén, Loma Negra..."
                          className="w-full px-3 py-2.5 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
                        />
                        <datalist id="dc-merchant-brands-list">
                          {merchantBrands.map((b) => (
                            <option key={b} value={b} />
                          ))}
                        </datalist>
                      </div>

                      <label className="flex items-center justify-between gap-3 px-4 py-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/70 cursor-pointer">
                        <div>
                          <span className="block text-xs font-bold text-slate-800 dark:text-slate-100">
                            Solo productos activos
                          </span>
                          <span className="block text-[11px] text-slate-500 dark:text-slate-400">
                            Excluye artículos pausados o sin disponibilidad
                          </span>
                        </div>
                        <input
                          type="checkbox"
                          checked={onlyActive}
                          onChange={(e) => setOnlyActive(e.target.checked)}
                          className="w-4 h-4 accent-[#F85B1A] cursor-pointer"
                        />
                      </label>
                    </div>
                  </div>

                  {/* Tarjeta 2: Parámetros del ajuste */}
                  <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 sm:p-5 space-y-4 shadow-2xs">
                    <h3 className="text-sm font-extrabold text-[#072083] dark:text-blue-300">
                      2. Reglas de Cálculo y Redondeo
                    </h3>

                    <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
                      {/* Porcentaje */}
                      <div className="lg:col-span-5 space-y-2.5">
                        <label className="block text-xs font-bold text-slate-700 dark:text-slate-300">
                          Porcentaje de ajuste (%)
                        </label>
                        <div className="relative">
                          <input
                            type="number"
                            step="0.5"
                            min="-95"
                            max="1000"
                            value={percentageStr}
                            onChange={(e) => setPercentageStr(e.target.value)}
                            className={`w-full px-4 py-3 pr-12 rounded-2xl border-2 text-2xl font-black tabular-nums bg-white dark:bg-slate-800 focus:outline-none ${
                              isPositivePct
                                ? "border-emerald-500 text-emerald-700 dark:text-emerald-400"
                                : isNegativePct
                                  ? "border-amber-500 text-amber-700 dark:text-amber-400"
                                  : "border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-200"
                            }`}
                          />
                          <span className="absolute right-4 top-1/2 -translate-y-1/2 text-lg font-extrabold text-slate-400">
                            %
                          </span>
                        </div>

                        <div className="flex flex-wrap gap-1.5">
                          {QUICK_PERCENTS.map((val) => {
                            const active = pctNum === val;
                            return (
                              <button
                                key={val}
                                type="button"
                                onClick={() => setPercentageStr(String(val))}
                                className={`px-2.5 py-1 rounded-lg text-xs font-extrabold tabular-nums transition-colors cursor-pointer ${
                                  active
                                    ? val > 0
                                      ? "bg-emerald-600 text-white"
                                      : "bg-amber-600 text-white"
                                    : "bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700"
                                }`}
                              >
                                {val > 0 ? `+${val}%` : `${val}%`}
                              </button>
                            );
                          })}
                        </div>

                        <p className="text-[11px] font-semibold flex items-center gap-1.5">
                          {isPositivePct ? (
                            <>
                              <TrendingUp className="w-3.5 h-3.5 text-emerald-600" />
                              <span className="text-emerald-700 dark:text-emerald-400">
                                Aumento del +{pctNum}% sobre el precio base
                              </span>
                            </>
                          ) : isNegativePct ? (
                            <>
                              <TrendingDown className="w-3.5 h-3.5 text-amber-600" />
                              <span className="text-amber-700 dark:text-amber-400">
                                Descuento / baja del {pctNum}% sobre el precio base
                              </span>
                            </>
                          ) : (
                            <span className="text-slate-500">Ingresá un porcentaje distinto de 0</span>
                          )}
                        </p>
                      </div>

                      {/* Aplicar sobre + Redondeo */}
                      <div className="lg:col-span-7 space-y-4">
                        <div className="space-y-1.5">
                          <label className="block text-xs font-bold text-slate-700 dark:text-slate-300">
                            Aplicar porcentaje sobre
                          </label>
                          <div className="grid grid-cols-2 gap-1.5 p-1 rounded-xl bg-slate-100 dark:bg-slate-800">
                            <button
                              type="button"
                              onClick={() => setApplyTo("sale_price")}
                              className={`py-2 px-3 rounded-lg text-xs font-extrabold transition-all cursor-pointer ${
                                applyTo === "sale_price"
                                  ? "bg-[#072083] text-white shadow-xs"
                                  : "text-slate-600 dark:text-slate-300 hover:bg-white/60 dark:hover:bg-slate-700"
                              }`}
                            >
                              Precio de Venta
                            </button>
                            <button
                              type="button"
                              onClick={() => setApplyTo("cost_price")}
                              className={`py-2 px-3 rounded-lg text-xs font-extrabold transition-all cursor-pointer ${
                                applyTo === "cost_price"
                                  ? "bg-[#072083] text-white shadow-xs"
                                  : "text-slate-600 dark:text-slate-300 hover:bg-white/60 dark:hover:bg-slate-700"
                              }`}
                            >
                              Precio de Costo
                            </button>
                          </div>
                          {applyTo === "cost_price" && (
                            <div className="pt-1 space-y-2">
                              <p className="text-[11px] text-slate-500 dark:text-slate-400">
                                Actualiza el costo y recalcula el precio de venta conservando el
                                margen actual de cada artículo (o fijando un margen objetivo).
                              </p>
                              <input
                                type="number"
                                step="0.5"
                                min="0"
                                max="1000"
                                value={targetMarginStr}
                                onChange={(e) => setTargetMarginStr(e.target.value)}
                                placeholder="Margen objetivo % (opcional, ej. 35 — vacío = conservar margen actual)"
                                className="w-full px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-xs"
                              />
                            </div>
                          )}
                        </div>

                        <div className="space-y-1.5">
                          <label className="block text-xs font-bold text-slate-700 dark:text-slate-300">
                            Redondeo comercial del precio de venta
                          </label>
                          <div className="grid grid-cols-2 sm:grid-cols-4 gap-1.5">
                            {(Object.keys(ROUNDING_LABELS) as RoundingMode[]).map((rm) => (
                              <button
                                key={rm}
                                type="button"
                                onClick={() => setRoundingMode(rm)}
                                className={`px-2.5 py-2 rounded-xl text-[11px] font-bold border transition-colors cursor-pointer ${
                                  roundingMode === rm
                                    ? "bg-[#F85B1A]/10 border-[#F85B1A] text-[#F85B1A]"
                                    : "bg-white dark:bg-slate-800 border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-700"
                                }`}
                              >
                                {ROUNDING_LABELS[rm]}
                              </button>
                            ))}
                          </div>
                        </div>
                      </div>
                    </div>
                  </div>

                  {/* Acción primaria Paso 1 */}
                  <div className="flex justify-end gap-3">
                    <button
                      type="button"
                      onClick={onClose}
                      className="px-4 py-2.5 rounded-xl text-xs font-bold bg-slate-200 dark:bg-slate-800 text-slate-700 dark:text-slate-300 cursor-pointer"
                    >
                      Cancelar
                    </button>
                    <button
                      type="submit"
                      disabled={previewLoading}
                      className="inline-flex items-center gap-2 px-6 py-2.5 rounded-xl text-sm font-extrabold bg-[#F85B1A] hover:bg-[#D9480F] text-white shadow-md disabled:opacity-50 cursor-pointer"
                    >
                      {previewLoading ? (
                        <>
                          <Loader2 className="w-4 h-4 animate-spin" />
                          Calculando vista previa...
                        </>
                      ) : (
                        <>
                          Previsualizar Cambios
                          <ArrowRight className="w-4 h-4" />
                        </>
                      )}
                    </button>
                  </div>
                </form>
              )}

              {/* ---------------- PASO 2: VISTA PREVIA Y CONFIRMACIÓN ---------------- */}
              {step === 2 && previewData && (
                <div className="space-y-4">
                  {previewExpired && (
                    <div className="bg-amber-50 dark:bg-amber-950/60 border border-amber-300 dark:border-amber-800 rounded-xl p-3.5 flex flex-wrap items-center justify-between gap-2 text-xs">
                      <span className="font-bold text-amber-900 dark:text-amber-200 flex items-center gap-2">
                        <Clock className="w-4 h-4" />
                        Esta vista previa expiró (más de 24 hs). Regenerala para aplicar los cambios.
                      </span>
                      <button
                        type="button"
                        onClick={() => void handleGeneratePreview()}
                        className="px-3 py-1.5 rounded-lg bg-[#072083] text-white font-bold cursor-pointer"
                      >
                        Regenerar vista previa
                      </button>
                    </div>
                  )}

                  {/* KPIs del lote */}
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4">
                      <p className="text-[11px] font-bold uppercase text-slate-500">
                        Artículos a actualizar
                      </p>
                      <p className="text-2xl font-black text-[#072083] dark:text-blue-300 tabular-nums mt-1">
                        {previewKpis.count}{" "}
                        <span className="text-xs font-semibold text-slate-400">
                          / {previewData.items.length}
                        </span>
                      </p>
                      {previewData.skipped_without_base_price > 0 && (
                        <p className="text-[11px] text-amber-600 mt-0.5">
                          {previewData.skipped_without_base_price} sin precio base omitido(s)
                        </p>
                      )}
                    </div>

                    <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4">
                      <p className="text-[11px] font-bold uppercase text-slate-500">
                        Variación promedio real
                      </p>
                      <p
                        className={`text-2xl font-black tabular-nums mt-1 ${
                          previewKpis.avgPct >= 0 ? "text-emerald-600" : "text-amber-600"
                        }`}
                      >
                        {previewKpis.avgPct >= 0 ? "+" : ""}
                        {previewKpis.avgPct.toFixed(2).replace(".", ",")}%
                      </p>
                      <p className="text-[11px] text-slate-500 mt-0.5">
                        Incluye {ROUNDING_LABELS[previewData.rounding_mode].toLowerCase()}
                      </p>
                    </div>

                    <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4">
                      <p className="text-[11px] font-bold uppercase text-slate-500">
                        Precio promedio (antes → nuevo)
                      </p>
                      <p className="text-base font-extrabold text-slate-900 dark:text-white tabular-nums mt-1.5">
                        <span className="text-slate-400 line-through mr-2">
                          {formatARS(previewKpis.avgOld)}
                        </span>
                        <span className="text-[#F85B1A]">{formatARS(previewKpis.avgNew)}</span>
                      </p>
                    </div>
                  </div>

                  {/* Estado vacío si ningún artículo coincidió */}
                  {previewData.items.length === 0 ? (
                    <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-8 text-center space-y-3">
                      <AlertTriangle className="w-10 h-10 text-[#F5B700] mx-auto" />
                      <h3 className="font-extrabold text-sm text-slate-900 dark:text-white">
                        Ningún artículo coincide con esos filtros
                      </h3>
                      <p className="text-xs text-slate-500 max-w-md mx-auto">
                        Verificá que los productos tengan cargado un precio base ({applyTo === "cost_price" ? "Precio de Costo" : "Precio de Venta"}) o ampliá los filtros.
                      </p>
                      <button
                        type="button"
                        onClick={() => {
                          setRubroId("");
                          setCategoryId("");
                          setSubcategoryId("");
                          setBrand("");
                          setStep(1);
                        }}
                        className="px-4 py-2 rounded-xl bg-[#072083] text-white text-xs font-bold cursor-pointer"
                      >
                        Limpiar filtros y volver
                      </button>
                    </div>
                  ) : (
                    <>
                      {/* Buscador interno del preview */}
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="relative flex-1 min-w-[220px]">
                          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                          <input
                            type="text"
                            value={previewSearch}
                            onChange={(e) => setPreviewSearch(e.target.value)}
                            placeholder="Filtrar dentro de la vista previa por artículo, marca o EAN..."
                            className="w-full pl-9 pr-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs"
                          />
                        </div>
                        <span className="text-xs text-slate-500">
                          Destildá cualquier artículo que no quieras remarcar.
                        </span>
                      </div>

                      {/* Tabla interactiva */}
                      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl overflow-hidden shadow-2xs">
                        <div className="overflow-x-auto max-h-[340px]">
                          <table className="w-full text-left text-xs">
                            <thead className="bg-slate-50 dark:bg-slate-800/90 sticky top-0 z-10 border-b border-slate-200 dark:border-slate-700 text-[11px] uppercase text-slate-500">
                              <tr>
                                <th className="px-3 py-2.5 w-10 text-center">
                                  <input
                                    type="checkbox"
                                    checked={
                                      filteredPreviewItems.length > 0 &&
                                      filteredPreviewItems.every(
                                        (it) => !excludedIds.has(it.product_id)
                                      )
                                    }
                                    onChange={toggleAllVisible}
                                    className="accent-[#F85B1A] cursor-pointer"
                                  />
                                </th>
                                <th className="px-3 py-2.5 font-bold">Código EAN</th>
                                <th className="px-3 py-2.5 font-bold">Artículo y Marca</th>
                                <th className="px-3 py-2.5 font-bold text-right">Precio Anterior</th>
                                <th className="px-3 py-2.5 font-bold text-right">Precio Nuevo</th>
                                <th className="px-3 py-2.5 font-bold text-right">Diferencia</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                              {filteredPreviewItems.map((it) => {
                                const checked = !excludedIds.has(it.product_id);
                                const diffAmt = Number(it.sale_diff_amount || 0);
                                const diffPct = Number(it.sale_diff_percent || 0);
                                return (
                                  <tr
                                    key={it.product_id}
                                    className={`transition-colors ${
                                      checked
                                        ? "hover:bg-slate-50 dark:hover:bg-slate-800/60"
                                        : "opacity-45 bg-slate-50/70 dark:bg-slate-900"
                                    }`}
                                  >
                                    <td className="px-3 py-2.5 text-center">
                                      <input
                                        type="checkbox"
                                        checked={checked}
                                        onChange={() => toggleItemSelection(it.product_id)}
                                        className="accent-[#F85B1A] cursor-pointer"
                                      />
                                    </td>
                                    <td className="px-3 py-2.5 font-mono text-[11px] text-slate-500">
                                      {it.barcode || "—"}
                                    </td>
                                    <td className="px-3 py-2.5">
                                      <div className="font-bold text-slate-900 dark:text-slate-100">
                                        {it.product_name}
                                      </div>
                                      {it.brand && (
                                        <div className="text-[11px] text-slate-500">{it.brand}</div>
                                      )}
                                    </td>
                                    <td className="px-3 py-2.5 text-right tabular-nums text-slate-500">
                                      {it.previous_sale_price !== null
                                        ? formatARS(it.previous_sale_price)
                                        : "—"}
                                    </td>
                                    <td className="px-3 py-2.5 text-right tabular-nums font-extrabold text-[#072083] dark:text-blue-300">
                                      {it.new_sale_price !== null
                                        ? formatARS(it.new_sale_price)
                                        : "—"}
                                    </td>
                                    <td className="px-3 py-2.5 text-right tabular-nums">
                                      {it.sale_diff_amount !== null ? (
                                        <span
                                          className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-bold ${
                                            diffAmt >= 0
                                              ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300"
                                              : "bg-amber-50 text-amber-700 dark:bg-amber-950 dark:text-amber-300"
                                          }`}
                                        >
                                          {diffAmt >= 0 ? "+" : ""}
                                          {formatARS(diffAmt)} ({diffPct >= 0 ? "+" : ""}
                                          {diffPct.toFixed(1)}%)
                                        </span>
                                      ) : (
                                        "—"
                                      )}
                                    </td>
                                  </tr>
                                );
                              })}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    </>
                  )}
                </div>
              )}
            </div>
          )}

          {/* ================= PESTAÑA 2: HISTORIAL Y REVERSIONES ================= */}
          {activeTab === "history" && (
            <div className="space-y-4">
              {historyLoading ? (
                <div className="space-y-2.5">
                  {[1, 2, 3].map((k) => (
                    <div
                      key={k}
                      className="h-16 rounded-2xl bg-slate-200 dark:bg-slate-800 animate-pulse"
                    />
                  ))}
                </div>
              ) : historyData.items.length === 0 ? (
                <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-10 text-center space-y-2">
                  <History className="w-10 h-10 text-slate-300 mx-auto" />
                  <p className="font-bold text-sm text-slate-700 dark:text-slate-200">
                    Todavía no hay remarcaciones masivas aplicadas
                  </p>
                  <p className="text-xs text-slate-500">
                    Cuando confirmes una remarcación desde &quot;Nueva Remarcación&quot;, aparecerá
                    aquí con opción de revertir precios en 1 clic.
                  </p>
                </div>
              ) : (
                <div className="space-y-2.5">
                  {historyData.items.map((h) => {
                    const isCommitted = h.status === "COMMITTED";
                    const pct = Number(h.percentage);
                    const dt = new Date(h.committed_at || h.created_at).toLocaleString("es-AR", {
                      dateStyle: "short",
                      timeStyle: "short",
                    });
                    return (
                      <div
                        key={h.batch_id}
                        className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3 shadow-2xs"
                      >
                        <div className="space-y-1 min-w-0">
                          <div className="flex flex-wrap items-center gap-2">
                            <span
                              className={`px-2.5 py-0.5 rounded-full text-[10px] font-extrabold ${
                                isCommitted
                                  ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
                                  : "bg-slate-200 text-slate-700 dark:bg-slate-800 dark:text-slate-300"
                              }`}
                            >
                              {isCommitted ? "APLICADO" : "REVERTIDO"}
                            </span>
                            <span
                              className={`font-black text-sm tabular-nums ${
                                pct >= 0 ? "text-emerald-700 dark:text-emerald-400" : "text-amber-600"
                              }`}
                            >
                              {pct >= 0 ? `+${pct}%` : `${pct}%`}
                            </span>
                            <span className="text-xs font-bold text-slate-800 dark:text-slate-200">
                              · {h.affected_count} artículo(s)
                            </span>
                            <span className="text-[11px] text-slate-500">
                              ({h.apply_to === "cost_price" ? "sobre Costo" : "sobre Venta"} ·{" "}
                              {ROUNDING_LABELS[(h.rounding_mode as RoundingMode) || "none"]})
                            </span>
                          </div>

                          <p className="text-xs text-slate-600 dark:text-slate-400">
                            {formatFiltersSummary(h.filters)}
                          </p>
                          <p className="text-[11px] text-slate-400">
                            {dt} · Aplicado por{" "}
                            <strong className="text-slate-600 dark:text-slate-300">
                              {h.user_name || "Titular / Supervisor"}
                            </strong>
                          </p>
                        </div>

                        {isCommitted && (
                          <button
                            type="button"
                            onClick={() => setRevertTarget(h)}
                            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-bold border border-red-200 dark:border-red-900 text-red-700 dark:text-red-300 hover:bg-red-50 dark:hover:bg-red-950/60 cursor-pointer shrink-0"
                          >
                            <RotateCcw className="w-3.5 h-3.5" />
                            Revertir precios
                          </button>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}
        </div>

        {/* Barra fija inferior para Paso 2 */}
        {activeTab === "new" && step === 2 && previewData && previewData.items.length > 0 && (
          <div className="px-5 py-3.5 bg-white dark:bg-slate-900 border-t border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-3 shrink-0">
            <button
              type="button"
              onClick={() => setStep(1)}
              className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl text-xs font-bold bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 cursor-pointer"
            >
              <ArrowLeft className="w-4 h-4" />
              Modificar filtros
            </button>

            <button
              type="button"
              onClick={handleRequestCommit}
              disabled={committing || selectedItems.length === 0 || previewExpired}
              className="inline-flex items-center gap-2 px-6 py-2.5 rounded-xl text-sm font-extrabold bg-[#F85B1A] hover:bg-[#D9480F] text-white shadow-md disabled:opacity-50 cursor-pointer"
            >
              {committing ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  Aplicando precios...
                </>
              ) : (
                <>
                  <CheckCircle2 className="w-4 h-4" />
                  Confirmar y Aplicar Precios ({selectedItems.length} artículos)
                </>
              )}
            </button>
          </div>
        )}
      </div>

      {/* Modal de Doble Confirmación para cambios grandes (>±30% o >100 artículos) */}
      {showSafetyConfirm && previewData && (
        <div className="fixed inset-0 z-[60] bg-slate-950/75 flex items-center justify-center p-4">
          <div className="bg-white dark:bg-slate-900 border-2 border-[#F5B700] rounded-2xl shadow-2xl max-w-md w-full p-5 space-y-4">
            <div className="flex items-start gap-3">
              <div className="w-10 h-10 rounded-xl bg-[#F5B700]/20 text-amber-700 flex items-center justify-center shrink-0">
                <AlertTriangle className="w-5 h-5" />
              </div>
              <div>
                <h3 className="font-extrabold text-base text-slate-900 dark:text-white">
                  Confirmación de seguridad
                </h3>
                <p className="text-xs text-slate-600 dark:text-slate-300 mt-1">
                  Estás por aplicar un ajuste de{" "}
                  <strong>
                    {Number(previewData.percentage) > 0
                      ? `+${previewData.percentage}%`
                      : `${previewData.percentage}%`}
                  </strong>{" "}
                  sobre <strong>{selectedItems.length} artículos</strong>. Podrás revertirlo luego
                  desde el Historial si lo necesitás.
                </p>
              </div>
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowSafetyConfirm(false)}
                className="px-4 py-2 rounded-xl text-xs font-bold bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-200 cursor-pointer"
              >
                Revisar de nuevo
              </button>
              <button
                type="button"
                onClick={() => void executeCommit()}
                className="px-4 py-2 rounded-xl text-xs font-extrabold bg-[#F85B1A] hover:bg-[#D9480F] text-white cursor-pointer"
              >
                Sí, aplicar ahora
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Modal de Confirmación de Reversión */}
      {revertTarget && (
        <div className="fixed inset-0 z-[60] bg-slate-950/75 flex items-center justify-center p-4">
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-2xl shadow-2xl max-w-md w-full p-5 space-y-4">
            <div className="flex items-start gap-3">
              <div className="w-10 h-10 rounded-xl bg-red-100 dark:bg-red-950 text-red-600 flex items-center justify-center shrink-0">
                <RotateCcw className="w-5 h-5" />
              </div>
              <div>
                <h3 className="font-extrabold text-base text-slate-900 dark:text-white">
                  Revertir remarcación de precios
                </h3>
                <p className="text-xs text-slate-600 dark:text-slate-300 mt-1">
                  Se restaurarán los precios exactos anteriores de los{" "}
                  <strong>{revertTarget.affected_count} artículos</strong> de este lote.
                </p>
              </div>
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setRevertTarget(null)}
                disabled={reverting}
                className="px-4 py-2 rounded-xl text-xs font-bold bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-200 cursor-pointer"
              >
                Cancelar
              </button>
              <button
                type="button"
                onClick={() => void handleConfirmRevert()}
                disabled={reverting}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-extrabold bg-red-600 hover:bg-red-700 text-white disabled:opacity-50 cursor-pointer"
              >
                {reverting ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : null}
                Confirmar reversión
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
