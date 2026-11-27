"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ChevronUp,
  Clock,
  Download,
  FileSpreadsheet,
  History,
  Layers,
  Loader2,
  PackageCheck,
  RefreshCw,
  Search,
  Sparkles,
  Upload,
  X,
} from "lucide-react";
import { API_URL, ApiError, apiFetch, formatARS, getToken } from "@/lib/api";
import { useToast } from "@/components/ToastProvider";

type ModalTab = "new" | "history";
type RoundingMode = "none" | "round_10" | "round_50" | "round_100";
type StockMode = "ignore" | "add" | "replace";
type RowMatchStatus =
  | "MATCH_TENANT"
  | "MATCH_GLOBAL"
  | "NEW_UNCATALOGED"
  | "NO_BARCODE_OR_INVALID";
type StatusFilter = "ALL" | RowMatchStatus;

interface ImportTaxonomyRef {
  rubro_name: string | null;
  category_name: string | null;
  subcategory_name: string | null;
}

interface PreviewRow {
  row_id: number;
  status: RowMatchStatus;
  barcode: string | null;
  barcode_valid: boolean;
  internal_sku: string | null;
  supplier_raw_name: string | null;
  resolved_name: string | null;
  brand: string | null;
  presentation: string | null;
  image_url: string | null;
  taxonomy: ImportTaxonomyRef | null;
  previous_cost_price: string | null;
  new_cost_price: string | null;
  previous_sale_price: string | null;
  new_sale_price: string | null;
  price_variation_percent: number | null;
  previous_stock_qty: string | null;
  stock_delta: string | null;
  new_stock_qty: string | null;
  warning: string | null;
}

interface ImportSummary {
  total_rows: number;
  match_tenant: number;
  match_global: number;
  new_uncataloged: number;
  no_barcode_or_invalid: number;
  errors: number;
}

interface PreviewResponse {
  batch_id: string;
  status: string;
  filename: string;
  file_format: string;
  expires_at: string;
  detected_headers: string[];
  column_mapping: Record<string, string>;
  sample_raw_rows: Record<string, string>[];
  summary: ImportSummary;
  rows: PreviewRow[];
}

interface CommitResponse {
  batch_id: string;
  status: string;
  committed_at: string;
  updated_products: number;
  created_products: number;
  contributed_to_global: number;
  skipped_rows: number;
  stock_movements_created: number;
  price_logs_created: number;
  errors: string[];
}

interface HistoryItem {
  batch_id: string;
  filename: string;
  file_format: string;
  status: string;
  user_name: string | null;
  summary: ImportSummary;
  commit_report: {
    updated_products?: number;
    created_products?: number;
    skipped_rows?: number;
    contributed_to_global?: number;
  } | null;
  created_at: string;
  committed_at: string | null;
}

interface SupplierImportModalProps {
  open: boolean;
  merchantId: string;
  merchantName: string;
  onClose: () => void;
  onCommitted: () => void;
  onGoToStockTab?: () => void;
}

const PAGE_SIZE = 50;

const ROUNDING_LABELS: Record<RoundingMode, string> = {
  none: "Sin redondeo",
  round_10: "Múltiplos de $10",
  round_50: "Múltiplos de $50",
  round_100: "Múltiplos de $100",
};

const MAPPING_FIELDS: { key: string; label: string; required?: boolean }[] = [
  { key: "barcode", label: "Código de Barras (EAN)", required: true },
  { key: "name", label: "Descripción / Nombre" },
  { key: "cost_price", label: "Precio de Costo" },
  { key: "sale_price", label: "Precio de Venta" },
  { key: "stock_delta", label: "Cantidad / Stock" },
];

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export default function SupplierImportModal({
  open,
  merchantId,
  merchantName,
  onClose,
  onCommitted,
  onGoToStockTab,
}: SupplierImportModalProps) {
  const { toastSuccess, toastError } = useToast();
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [activeTab, setActiveTab] = useState<ModalTab>("new");
  const [step, setStep] = useState<1 | 2 | 3>(1);

  // Paso 1: Archivo y reglas comerciales
  const [file, setFile] = useState<File | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [costIncludesIva, setCostIncludesIva] = useState(true);
  const [ivaRate, setIvaRate] = useState<"21.0" | "10.5">("21.0");
  const [marginPercent, setMarginPercent] = useState("35");
  const [roundingMode, setRoundingMode] = useState<RoundingMode>("round_50");
  const [stockMode, setStockMode] = useState<StockMode>("ignore");
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [analyzing, setAnalyzing] = useState(false);

  // Paso 2 y 3: Preview, mapeo reajustable, exclusiones y edición inline
  const [preview, setPreview] = useState<PreviewResponse | null>(null);
  const [mappingOpen, setMappingOpen] = useState(false);
  const [columnMapping, setColumnMapping] = useState<Record<string, string>>({});
  const [mappingDirty, setMappingDirty] = useState(false);

  const [statusFilter, setStatusFilter] = useState<StatusFilter>("ALL");
  const [searchQ, setSearchQ] = useState("");
  const [page, setPage] = useState(1);
  const [excludedRowIds, setExcludedRowIds] = useState<Set<number>>(new Set());
  const [importInvalidAsSku, setImportInvalidAsSku] = useState(false);
  const [salePriceOverrides, setSalePriceOverrides] = useState<Record<number, string>>({});
  const [previewExpired, setPreviewExpired] = useState(false);

  // Commit y resultado final
  const [committing, setCommitting] = useState(false);
  const [commitResult, setCommitResult] = useState<CommitResponse | null>(null);

  // Historial
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyItems, setHistoryItems] = useState<HistoryItem[]>([]);

  const loadHistory = useCallback(async () => {
    if (!merchantId) return;
    setHistoryLoading(true);
    try {
      const data = await apiFetch<HistoryItem[]>("/tenant/catalog/import/history?limit=30", {
        merchantId,
      });
      setHistoryItems(data);
    } catch (err) {
      toastError(err instanceof Error ? err.message : "No se pudo cargar el historial de cargas.");
    } finally {
      setHistoryLoading(false);
    }
  }, [merchantId, toastError]);

  useEffect(() => {
    if (open && activeTab === "history") {
      void loadHistory();
    }
  }, [open, activeTab, loadHistory]);

  const handleSelectFile = (f: File | null) => {
    setUploadError(null);
    if (!f) {
      setFile(null);
      return;
    }
    const lower = f.name.toLowerCase();
    if (!lower.endsWith(".xlsx") && !lower.endsWith(".xls") && !lower.endsWith(".csv")) {
      setUploadError("Formato no soportado. Subí un archivo .xlsx, .xls o .csv.");
      return;
    }
    if (f.size > 15 * 1024 * 1024) {
      setUploadError("El archivo supera el límite máximo de 15 MB.");
      return;
    }
    setFile(f);
  };

  const handleDownloadTemplate = async () => {
    try {
      const token = getToken();
      const res = await fetch(`${API_URL}/tenant/catalog/import/template`, {
        headers: {
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
          "X-Merchant-ID": merchantId,
        },
      });
      if (!res.ok) throw new Error("No se pudo descargar la plantilla.");
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "plantilla_lista_proveedor_dondecompro.xlsx";
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      toastError(err instanceof Error ? err.message : "Error descargando plantilla.");
    }
  };

  const handleDownloadBatchErrors = async (batchId: string) => {
    try {
      const token = getToken();
      const res = await fetch(`${API_URL}/tenant/catalog/import/history/${batchId}/errors.csv`, {
        headers: {
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
          "X-Merchant-ID": merchantId,
        },
      });
      if (!res.ok) throw new Error("No se pudo descargar el reporte.");
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `observaciones_lote_${batchId.slice(0, 8)}.csv`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      toastError(err instanceof Error ? err.message : "Error descargando observaciones.");
    }
  };

  const runPreview = async (customMapping?: Record<string, string>) => {
    if (!file) {
      setUploadError("Seleccioná un archivo Excel o CSV antes de analizar.");
      return;
    }
    setUploadError(null);
    setPreviewExpired(false);
    setAnalyzing(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("cost_includes_iva", String(costIncludesIva));
      fd.append("iva_rate", ivaRate);
      if (marginPercent.trim() !== "" && !Number.isNaN(Number(marginPercent))) {
        fd.append("default_margin_percent", marginPercent.trim());
      }
      fd.append("rounding_mode", roundingMode);
      fd.append("stock_mode", stockMode);
      if (customMapping && Object.keys(customMapping).length > 0) {
        fd.append("column_mapping", JSON.stringify(customMapping));
      }

      const token = getToken();
      const res = await fetch(`${API_URL}/tenant/catalog/import/preview`, {
        method: "POST",
        headers: {
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
          "X-Merchant-ID": merchantId,
        },
        body: fd,
      });

      if (!res.ok) {
        const errBody = (await res.json().catch(() => ({}))) as { detail?: string };
        throw new Error(errBody.detail || `Error HTTP ${res.status} al analizar el archivo.`);
      }

      const data = (await res.json()) as PreviewResponse;
      setPreview(data);
      setColumnMapping(data.column_mapping || {});
      setMappingDirty(false);
      // Abrir el panel de mapeo automáticamente si no se detectó columna barcode
      setMappingOpen(!data.column_mapping?.barcode);
      setExcludedRowIds(new Set());
      setSalePriceOverrides({});
      setStatusFilter("ALL");
      setSearchQ("");
      setPage(1);
      setCommitResult(null);
      setStep(2);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "No se pudo analizar el archivo.";
      setUploadError(msg);
      toastError(msg);
    } finally {
      setAnalyzing(false);
    }
  };

  const filteredRows = useMemo(() => {
    if (!preview) return [];
    const q = searchQ.trim().toLowerCase();
    return preview.rows.filter((r) => {
      if (statusFilter !== "ALL" && r.status !== statusFilter) return false;
      if (!q) return true;
      return (
        (r.resolved_name || "").toLowerCase().includes(q) ||
        (r.supplier_raw_name || "").toLowerCase().includes(q) ||
        (r.brand || "").toLowerCase().includes(q) ||
        (r.barcode || "").toLowerCase().includes(q)
      );
    });
  }, [preview, statusFilter, searchQ]);

  const totalPages = Math.max(1, Math.ceil(filteredRows.length / PAGE_SIZE));
  const paginatedRows = useMemo(() => {
    const start = (page - 1) * PAGE_SIZE;
    return filteredRows.slice(start, start + PAGE_SIZE);
  }, [filteredRows, page]);

  // Contadores reales a impactar según exclusiones y toggle importInvalidAsSku
  const impactStats = useMemo(() => {
    if (!preview) return { toUpdate: 0, toCreate: 0, totalActive: 0 };
    let toUpdate = 0;
    let toCreate = 0;
    for (const r of preview.rows) {
      if (excludedRowIds.has(r.row_id)) continue;
      if (r.status === "MATCH_TENANT") {
        toUpdate += 1;
      } else if (r.status === "MATCH_GLOBAL" || r.status === "NEW_UNCATALOGED") {
        if (r.resolved_name) toCreate += 1;
      } else if (r.status === "NO_BARCODE_OR_INVALID" && importInvalidAsSku) {
        if (r.resolved_name) toCreate += 1;
      }
    }
    return { toUpdate, toCreate, totalActive: toUpdate + toCreate };
  }, [preview, excludedRowIds, importInvalidAsSku]);

  const toggleRowExcluded = (rowId: number) => {
    setExcludedRowIds((prev) => {
      const next = new Set(prev);
      if (next.has(rowId)) next.delete(rowId);
      else next.add(rowId);
      return next;
    });
  };

  const togglePageSelection = () => {
    const allChecked =
      paginatedRows.length > 0 && paginatedRows.every((r) => !excludedRowIds.has(r.row_id));
    setExcludedRowIds((prev) => {
      const next = new Set(prev);
      for (const r of paginatedRows) {
        if (allChecked) next.add(r.row_id);
        else next.delete(r.row_id);
      }
      return next;
    });
  };

  const handleCommit = async () => {
    if (!preview || impactStats.totalActive === 0) {
      toastError("No hay filas válidas seleccionadas para importar.");
      return;
    }
    setCommitting(true);
    try {
      const rowOverrides = Object.entries(salePriceOverrides)
        .filter(([, val]) => val.trim() !== "" && !Number.isNaN(Number(val)))
        .map(([rid, val]) => ({
          row_id: Number(rid),
          sale_price: Number(val).toFixed(2),
        }));

      const res = await apiFetch<CommitResponse>(
        `/tenant/catalog/import/${preview.batch_id}/commit`,
        {
          method: "POST",
          merchantId,
          body: JSON.stringify({
            excluded_row_ids: Array.from(excludedRowIds),
            import_invalid_as_sku: importInvalidAsSku,
            row_overrides: rowOverrides,
          }),
        }
      );
      setCommitResult(res);
      setStep(3);
      toastSuccess(
        `Importación completada: ${res.created_products} nuevos y ${res.updated_products} actualizados.`
      );
      onCommitted();
    } catch (err) {
      if (err instanceof ApiError && err.status === 410) {
        setPreviewExpired(true);
        toastError("La vista previa expiró (más de 24 hs). Recalculá el archivo para continuar.");
      } else {
        toastError(err instanceof Error ? err.message : "No se pudo confirmar la importación.");
      }
    } finally {
      setCommitting(false);
    }
  };

  const resetWizard = () => {
    setFile(null);
    setPreview(null);
    setCommitResult(null);
    setUploadError(null);
    setPreviewExpired(false);
    setStep(1);
  };

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 bg-slate-950/70 backdrop-blur-xs flex items-center justify-center p-2 sm:p-4">
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl shadow-2xl w-full max-w-6xl max-h-[93vh] flex flex-col overflow-hidden">
        {/* Header */}
        <div className="px-5 py-4 bg-[#072083] text-white flex flex-wrap items-center justify-between gap-3 shrink-0">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-[#F85B1A] flex items-center justify-center shadow-sm">
              <FileSpreadsheet className="w-5 h-5 text-white" />
            </div>
            <div>
              <h2 className="text-base sm:text-lg font-extrabold leading-tight">
                Importación Masiva de Listas de Proveedores
              </h2>
              <p className="text-xs text-blue-200">
                {merchantName} · Cruce automático de 3 vías con Catálogo Maestro Global y Kardex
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
                <Upload className="w-3.5 h-3.5" />
                Nueva Importación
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
                Historial de Cargas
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

        {/* Body con scroll */}
        <div className="flex-1 overflow-y-auto p-5 bg-[#F8FAFC] dark:bg-slate-950">
          {activeTab === "new" && (
            <div className="space-y-5">
              {/* Stepper visual */}
              <div className="flex flex-wrap items-center gap-2 text-xs font-bold">
                {[
                  { num: 1, label: "1. Archivo y Reglas" },
                  { num: 2, label: "2. Mapeo y Cruce 3 Vías" },
                  { num: 3, label: "3. Confirmación" },
                ].map((s, idx) => (
                  <div key={s.num} className="flex items-center gap-2">
                    <span
                      className={`px-3 py-1.5 rounded-full ${
                        step === s.num
                          ? "bg-[#F85B1A] text-white"
                          : step > s.num
                            ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
                            : "bg-slate-200 text-slate-600 dark:bg-slate-800 dark:text-slate-400"
                      }`}
                    >
                      {s.label}
                    </span>
                    {idx < 2 && <ArrowRight className="w-3.5 h-3.5 text-slate-400" />}
                  </div>
                ))}
              </div>

              {/* ===================== PASO 1: ARCHIVO Y REGLAS ===================== */}
              {step === 1 && (
                <div className="space-y-5">
                  {uploadError && (
                    <div className="bg-red-50 dark:bg-red-950/60 border border-red-200 dark:border-red-900 text-red-700 dark:text-red-300 rounded-xl px-4 py-3 text-xs font-semibold flex items-center gap-2">
                      <AlertTriangle className="w-4 h-4 shrink-0" />
                      {uploadError}
                    </div>
                  )}

                  {/* Zona Drag & Drop */}
                  <div
                    onDragOver={(e) => {
                      e.preventDefault();
                      setIsDragging(true);
                    }}
                    onDragLeave={() => setIsDragging(false)}
                    onDrop={(e) => {
                      e.preventDefault();
                      setIsDragging(false);
                      handleSelectFile(e.dataTransfer.files?.[0] || null);
                    }}
                    className={`rounded-2xl border-2 border-dashed p-6 sm:p-8 text-center transition-all ${
                      isDragging
                        ? "border-[#F85B1A] bg-orange-50/70 dark:bg-orange-950/20"
                        : "border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900"
                    }`}
                  >
                    <input
                      ref={fileInputRef}
                      type="file"
                      accept=".xlsx,.xls,.csv"
                      onChange={(e) => handleSelectFile(e.target.files?.[0] || null)}
                      className="hidden"
                    />

                    {!file ? (
                      <div className="space-y-3">
                        <div className="w-12 h-12 rounded-2xl bg-[#072083]/10 dark:bg-blue-950 text-[#072083] dark:text-blue-300 mx-auto flex items-center justify-center">
                          <Upload className="w-6 h-6" />
                        </div>
                        <div>
                          <p className="font-extrabold text-sm text-slate-900 dark:text-white">
                            Arrastrá tu archivo Excel (.xlsx, .xls) o CSV aquí
                          </p>
                          <p className="text-xs text-slate-500 mt-0.5">
                            Hasta 15.000 filas · Detecta automáticamente separadores y formato
                            argentino ($ 1.250,50)
                          </p>
                        </div>
                        <div className="flex flex-wrap items-center justify-center gap-3 pt-1">
                          <button
                            type="button"
                            onClick={() => fileInputRef.current?.click()}
                            className="px-4 py-2 rounded-xl text-xs font-extrabold bg-[#072083] hover:bg-[#04134D] text-white cursor-pointer"
                          >
                            Seleccionar archivo
                          </button>
                          <button
                            type="button"
                            onClick={handleDownloadTemplate}
                            className="inline-flex items-center gap-1.5 text-xs font-bold text-[#F85B1A] hover:underline cursor-pointer"
                          >
                            <Download className="w-3.5 h-3.5" />
                            Descargar plantilla Excel de ejemplo
                          </button>
                        </div>
                      </div>
                    ) : (
                      <div className="flex flex-wrap items-center justify-between gap-3 max-w-xl mx-auto bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-xl px-4 py-3 text-left">
                        <div className="flex items-center gap-3 min-w-0">
                          <FileSpreadsheet className="w-7 h-7 text-emerald-600 shrink-0" />
                          <div className="min-w-0">
                            <p className="font-bold text-sm text-slate-900 dark:text-white truncate">
                              {file.name}
                            </p>
                            <p className="text-xs text-slate-500">{formatFileSize(file.size)}</p>
                          </div>
                        </div>
                        <button
                          type="button"
                          onClick={() => handleSelectFile(null)}
                          className="px-3 py-1.5 rounded-lg text-xs font-bold bg-slate-200 dark:bg-slate-700 text-slate-700 dark:text-slate-200 hover:bg-slate-300 cursor-pointer"
                        >
                          Cambiar archivo
                        </button>
                      </div>
                    )}
                  </div>

                  {/* Reglas comerciales de Argentina */}
                  <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 grid grid-cols-1 md:grid-cols-2 gap-5 shadow-2xs">
                    {/* IVA */}
                    <div className="space-y-2">
                      <label className="block text-xs font-extrabold text-[#072083] dark:text-blue-300">
                        IVA en los costos del archivo
                      </label>
                      <div className="grid grid-cols-2 gap-1.5 p-1 rounded-xl bg-slate-100 dark:bg-slate-800">
                        <button
                          type="button"
                          onClick={() => setCostIncludesIva(true)}
                          className={`py-2 px-2.5 rounded-lg text-xs font-bold cursor-pointer ${
                            costIncludesIva
                              ? "bg-[#072083] text-white"
                              : "text-slate-600 dark:text-slate-300"
                          }`}
                        >
                          Ya incluyen IVA
                        </button>
                        <button
                          type="button"
                          onClick={() => setCostIncludesIva(false)}
                          className={`py-2 px-2.5 rounded-lg text-xs font-bold cursor-pointer ${
                            !costIncludesIva
                              ? "bg-[#072083] text-white"
                              : "text-slate-600 dark:text-slate-300"
                          }`}
                        >
                          Sumar IVA al costo
                        </button>
                      </div>
                      {!costIncludesIva && (
                        <div className="flex items-center gap-2 pt-1 text-xs">
                          <span className="font-semibold text-slate-600 dark:text-slate-400">
                            Alícuota:
                          </span>
                          {(["21.0", "10.5"] as const).map((rate) => (
                            <button
                              key={rate}
                              type="button"
                              onClick={() => setIvaRate(rate)}
                              className={`px-3 py-1 rounded-lg font-bold border cursor-pointer ${
                                ivaRate === rate
                                  ? "bg-[#F85B1A] text-white border-[#F85B1A]"
                                  : "bg-white dark:bg-slate-800 border-slate-300 dark:border-slate-700"
                              }`}
                            >
                              {rate}%
                            </button>
                          ))}
                        </div>
                      )}
                    </div>

                    {/* Margen por defecto */}
                    <div className="space-y-1.5">
                      <label className="block text-xs font-extrabold text-[#072083] dark:text-blue-300">
                        Margen de ganancia por defecto (%) — opcional
                      </label>
                      <input
                        type="number"
                        step="0.5"
                        min="0"
                        max="1000"
                        value={marginPercent}
                        onChange={(e) => setMarginPercent(e.target.value)}
                        placeholder="Ej. 35"
                        className="w-full px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-sm font-bold tabular-nums"
                      />
                      <p className="text-[11px] text-slate-500">
                        Se usará automáticamente si el archivo del proveedor no trae columna de
                        Precio de Venta.
                      </p>
                    </div>

                    {/* Redondeo comercial */}
                    <div className="space-y-1.5">
                      <label className="block text-xs font-extrabold text-[#072083] dark:text-blue-300">
                        Redondeo comercial del precio final
                      </label>
                      <div className="grid grid-cols-2 gap-1.5">
                        {(Object.keys(ROUNDING_LABELS) as RoundingMode[]).map((rm) => (
                          <button
                            key={rm}
                            type="button"
                            onClick={() => setRoundingMode(rm)}
                            className={`px-2.5 py-2 rounded-xl text-xs font-bold border cursor-pointer ${
                              roundingMode === rm
                                ? "bg-[#F85B1A]/10 border-[#F85B1A] text-[#F85B1A]"
                                : "bg-white dark:bg-slate-800 border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300"
                            }`}
                          >
                            {ROUNDING_LABELS[rm]}
                          </button>
                        ))}
                      </div>
                    </div>

                    {/* Modo de stock */}
                    <div className="space-y-1.5">
                      <label className="block text-xs font-extrabold text-[#072083] dark:text-blue-300">
                        Modo de actualización de stock
                      </label>
                      <select
                        value={stockMode}
                        onChange={(e) => setStockMode(e.target.value as StockMode)}
                        className="w-full px-3 py-2.5 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-xs font-semibold"
                      >
                        <option value="ignore">Solo actualizar precios (no tocar stock)</option>
                        <option value="add">Sumar cantidades al stock actual</option>
                        <option value="replace">Reemplazar stock actual</option>
                      </select>
                    </div>
                  </div>

                  <div className="flex justify-end gap-3">
                    <button
                      type="button"
                      onClick={onClose}
                      className="px-4 py-2.5 rounded-xl text-xs font-bold bg-slate-200 dark:bg-slate-800 text-slate-700 dark:text-slate-300 cursor-pointer"
                    >
                      Cancelar
                    </button>
                    <button
                      type="button"
                      disabled={!file || analyzing}
                      onClick={() => void runPreview()}
                      className="inline-flex items-center gap-2 px-6 py-2.5 rounded-xl text-sm font-extrabold bg-[#F85B1A] hover:bg-[#D9480F] text-white shadow-md disabled:opacity-50 cursor-pointer"
                    >
                      {analyzing ? (
                        <>
                          <Loader2 className="w-4 h-4 animate-spin" />
                          Analizando archivo y cruzando catálogo...
                        </>
                      ) : (
                        <>
                          Analizar Archivo
                          <ArrowRight className="w-4 h-4" />
                        </>
                      )}
                    </button>
                  </div>
                </div>
              )}

              {/* ===================== PASO 2: MAPEO + CRUCE 3 VÍAS ===================== */}
              {step === 2 && preview && (
                <div className="space-y-4">
                  {previewExpired && (
                    <div className="bg-amber-50 dark:bg-amber-950/60 border border-amber-300 dark:border-amber-800 rounded-xl p-3.5 flex flex-wrap items-center justify-between gap-2 text-xs">
                      <span className="font-bold text-amber-900 dark:text-amber-200 flex items-center gap-2">
                        <Clock className="w-4 h-4" />
                        Esta vista previa expiró (más de 24 hs). Recalculala para aplicar los
                        cambios.
                      </span>
                      <button
                        type="button"
                        onClick={() => void runPreview(columnMapping)}
                        className="px-3 py-1.5 rounded-lg bg-[#072083] text-white font-bold cursor-pointer"
                      >
                        Reanalizar archivo
                      </button>
                    </div>
                  )}

                  {/* Panel Colapsable de Mapeo Inteligente de Columnas */}
                  <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl overflow-hidden shadow-2xs">
                    <button
                      type="button"
                      onClick={() => setMappingOpen((v) => !v)}
                      className="w-full px-4 py-3 flex flex-wrap items-center justify-between gap-2 bg-slate-50 dark:bg-slate-800/80 text-xs font-bold cursor-pointer"
                    >
                      <span className="flex items-center gap-2 text-[#072083] dark:text-blue-300">
                        <Layers className="w-4 h-4 text-[#F85B1A]" />
                        Mapeo Inteligente de Columnas ({preview.filename} ·{" "}
                        {preview.detected_headers.length} columnas detectadas)
                      </span>
                      <span className="inline-flex items-center gap-1 text-slate-500">
                        {mappingOpen ? "Ocultar" : "Ajustar mapeo o reglas"}
                        {mappingOpen ? (
                          <ChevronUp className="w-4 h-4" />
                        ) : (
                          <ChevronDown className="w-4 h-4" />
                        )}
                      </span>
                    </button>

                    {mappingOpen && (
                      <div className="p-4 space-y-4 border-t border-slate-200 dark:border-slate-800">
                        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 text-xs">
                          {MAPPING_FIELDS.map((mf) => (
                            <div key={mf.key}>
                              <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                                {mf.label}
                                {mf.required && <span className="text-red-500 ml-0.5">*</span>}
                              </label>
                              <select
                                value={columnMapping[mf.key] || ""}
                                onChange={(e) => {
                                  const val = e.target.value;
                                  setColumnMapping((prev) => {
                                    const next = { ...prev };
                                    if (val) next[mf.key] = val;
                                    else delete next[mf.key];
                                    return next;
                                  });
                                  setMappingDirty(true);
                                }}
                                className="w-full px-2.5 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
                              >
                                <option value="">(Sin asignar)</option>
                                {preview.detected_headers.map((h) => (
                                  <option key={h} value={h}>
                                    {h}
                                  </option>
                                ))}
                              </select>
                            </div>
                          ))}
                        </div>

                        {/* Muestra de las primeras 3 filas crudas */}
                        {preview.sample_raw_rows.length > 0 && (
                          <div className="space-y-1.5">
                            <p className="text-[11px] font-bold uppercase text-slate-500">
                              Muestra de las primeras 3 filas crudas del archivo
                            </p>
                            <div className="overflow-x-auto border border-slate-200 dark:border-slate-800 rounded-xl">
                              <table className="w-full text-left text-[11px]">
                                <thead className="bg-slate-50 dark:bg-slate-800 text-slate-500">
                                  <tr>
                                    {preview.detected_headers.map((h) => (
                                      <th key={h} className="px-2.5 py-1.5 font-bold whitespace-nowrap">
                                        {h}
                                      </th>
                                    ))}
                                  </tr>
                                </thead>
                                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                                  {preview.sample_raw_rows.map((raw, i) => (
                                    <tr key={i}>
                                      {preview.detected_headers.map((h) => (
                                        <td
                                          key={h}
                                          className="px-2.5 py-1.5 text-slate-700 dark:text-slate-300 whitespace-nowrap max-w-[180px] truncate"
                                        >
                                          {raw[h] || "—"}
                                        </td>
                                      ))}
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                            </div>
                          </div>
                        )}

                        <div className="flex justify-end">
                          <button
                            type="button"
                            disabled={analyzing}
                            onClick={() => void runPreview(columnMapping)}
                            className={`inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-extrabold cursor-pointer ${
                              mappingDirty
                                ? "bg-[#F85B1A] text-white shadow-sm"
                                : "bg-[#072083] text-white"
                            }`}
                          >
                            <RefreshCw className={`w-3.5 h-3.5 ${analyzing ? "animate-spin" : ""}`} />
                            Recalcular vista previa
                          </button>
                        </div>
                      </div>
                    )}
                  </div>

                  {/* 4 Tarjetas KPI Click-to-Filter */}
                  <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
                    <button
                      type="button"
                      onClick={() => {
                        setStatusFilter((f) => (f === "MATCH_TENANT" ? "ALL" : "MATCH_TENANT"));
                        setPage(1);
                      }}
                      className={`text-left rounded-2xl p-4 border-2 transition-all cursor-pointer ${
                        statusFilter === "MATCH_TENANT"
                          ? "border-[#072083] bg-blue-50/70 dark:bg-blue-950/50"
                          : "border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 hover:border-blue-300"
                      }`}
                    >
                      <p className="text-[11px] font-extrabold uppercase text-[#072083] dark:text-blue-300">
                        Actualizaciones
                      </p>
                      <p className="text-2xl font-black text-[#072083] dark:text-blue-200 tabular-nums mt-1">
                        {preview.summary.match_tenant}
                      </p>
                      <p className="text-[11px] text-slate-500 mt-0.5">Ya existen en tu comercio</p>
                    </button>

                    <button
                      type="button"
                      onClick={() => {
                        setStatusFilter((f) => (f === "MATCH_GLOBAL" ? "ALL" : "MATCH_GLOBAL"));
                        setPage(1);
                      }}
                      className={`text-left rounded-2xl p-4 border-2 transition-all cursor-pointer ${
                        statusFilter === "MATCH_GLOBAL"
                          ? "border-emerald-600 bg-emerald-50/70 dark:bg-emerald-950/50"
                          : "border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 hover:border-emerald-300"
                      }`}
                    >
                      <p className="text-[11px] font-extrabold uppercase text-emerald-700 dark:text-emerald-400 flex items-center gap-1">
                        <Sparkles className="w-3 h-3" /> Catálogo Maestro
                      </p>
                      <p className="text-2xl font-black text-emerald-700 dark:text-emerald-300 tabular-nums mt-1">
                        {preview.summary.match_global}
                      </p>
                      <p className="text-[11px] text-slate-500 mt-0.5">
                        Autocompletados por EAN
                      </p>
                    </button>

                    <button
                      type="button"
                      onClick={() => {
                        setStatusFilter((f) =>
                          f === "NEW_UNCATALOGED" ? "ALL" : "NEW_UNCATALOGED"
                        );
                        setPage(1);
                      }}
                      className={`text-left rounded-2xl p-4 border-2 transition-all cursor-pointer ${
                        statusFilter === "NEW_UNCATALOGED"
                          ? "border-[#F5B700] bg-amber-50/80 dark:bg-amber-950/40"
                          : "border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 hover:border-amber-300"
                      }`}
                    >
                      <p className="text-[11px] font-extrabold uppercase text-amber-700 dark:text-amber-400">
                        Nuevos sin catalogar
                      </p>
                      <p className="text-2xl font-black text-amber-600 dark:text-amber-300 tabular-nums mt-1">
                        {preview.summary.new_uncataloged}
                      </p>
                      <p className="text-[11px] text-slate-500 mt-0.5">Códigos válidos nuevos</p>
                    </button>

                    <button
                      type="button"
                      onClick={() => {
                        setStatusFilter((f) =>
                          f === "NO_BARCODE_OR_INVALID" ? "ALL" : "NO_BARCODE_OR_INVALID"
                        );
                        setPage(1);
                      }}
                      className={`text-left rounded-2xl p-4 border-2 transition-all cursor-pointer ${
                        statusFilter === "NO_BARCODE_OR_INVALID"
                          ? "border-red-400 bg-red-50/70 dark:bg-red-950/40"
                          : "border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 hover:border-red-300"
                      }`}
                    >
                      <p className="text-[11px] font-extrabold uppercase text-slate-600 dark:text-slate-400">
                        Sin EAN / Inválidos
                      </p>
                      <p className="text-2xl font-black text-slate-700 dark:text-slate-300 tabular-nums mt-1">
                        {preview.summary.no_barcode_or_invalid}
                      </p>
                      <p className="text-[11px] text-slate-500 mt-0.5">
                        {importInvalidAsSku ? "Se importan con SKU" : "Se omiten por defecto"}
                      </p>
                    </button>
                  </div>

                  {/* Controles de búsqueda + filtro + toggle SKU */}
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="relative flex-1 min-w-[220px]">
                      <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                      <input
                        type="text"
                        value={searchQ}
                        onChange={(e) => {
                          setSearchQ(e.target.value);
                          setPage(1);
                        }}
                        placeholder="Buscar fila por producto, marca o código EAN..."
                        className="w-full pl-9 pr-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs"
                      />
                    </div>

                    {preview.summary.no_barcode_or_invalid > 0 && (
                      <label className="inline-flex items-center gap-2 px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs font-semibold cursor-pointer">
                        <input
                          type="checkbox"
                          checked={importInvalidAsSku}
                          onChange={(e) => setImportInvalidAsSku(e.target.checked)}
                          className="accent-[#F85B1A]"
                        />
                        Importar inválidos con SKU interno
                      </label>
                    )}

                    {statusFilter !== "ALL" && (
                      <button
                        type="button"
                        onClick={() => {
                          setStatusFilter("ALL");
                          setPage(1);
                        }}
                        className="px-3 py-2 rounded-xl text-xs font-bold bg-slate-200 dark:bg-slate-800 text-slate-700 dark:text-slate-200 cursor-pointer"
                      >
                        Ver todos ({preview.summary.total_rows})
                      </button>
                    )}
                  </div>

                  {/* Preview DataGrid Paginado */}
                  <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl overflow-hidden shadow-2xs">
                    <div className="overflow-x-auto max-h-[360px]">
                      <table className="w-full text-left text-xs">
                        <thead className="bg-slate-50 dark:bg-slate-800 sticky top-0 z-10 border-b border-slate-200 dark:border-slate-700 text-[11px] uppercase text-slate-500">
                          <tr>
                            <th className="px-3 py-2.5 w-10 text-center">
                              <input
                                type="checkbox"
                                checked={
                                  paginatedRows.length > 0 &&
                                  paginatedRows.every((r) => !excludedRowIds.has(r.row_id))
                                }
                                onChange={togglePageSelection}
                                className="accent-[#F85B1A] cursor-pointer"
                              />
                            </th>
                            <th className="px-3 py-2.5 font-bold">Estado</th>
                            <th className="px-3 py-2.5 font-bold">Código EAN</th>
                            <th className="px-3 py-2.5 font-bold">Producto Final</th>
                            <th className="px-3 py-2.5 font-bold text-right">Costo</th>
                            <th className="px-3 py-2.5 font-bold text-right">Precio Venta</th>
                            <th className="px-3 py-2.5 font-bold text-right">Stock</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                          {paginatedRows.map((r) => {
                            const checked = !excludedRowIds.has(r.row_id);
                            const isInvalid = r.status === "NO_BARCODE_OR_INVALID";
                            const overrideVal = salePriceOverrides[r.row_id];
                            return (
                              <tr
                                key={r.row_id}
                                className={`transition-colors ${
                                  checked && (!isInvalid || importInvalidAsSku)
                                    ? "hover:bg-slate-50 dark:hover:bg-slate-800/60"
                                    : "opacity-45 bg-slate-50/70 dark:bg-slate-900"
                                }`}
                              >
                                <td className="px-3 py-2.5 text-center">
                                  <input
                                    type="checkbox"
                                    checked={checked}
                                    onChange={() => toggleRowExcluded(r.row_id)}
                                    className="accent-[#F85B1A] cursor-pointer"
                                  />
                                </td>
                                <td className="px-3 py-2.5 whitespace-nowrap">
                                  {r.status === "MATCH_TENANT" && (
                                    <span className="px-2 py-0.5 rounded-full text-[10px] font-extrabold bg-blue-100 text-[#072083] dark:bg-blue-950 dark:text-blue-300">
                                      Actualiza
                                    </span>
                                  )}
                                  {r.status === "MATCH_GLOBAL" && (
                                    <span className="px-2 py-0.5 rounded-full text-[10px] font-extrabold bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300">
                                      Catálogo Maestro
                                    </span>
                                  )}
                                  {r.status === "NEW_UNCATALOGED" && (
                                    <span className="px-2 py-0.5 rounded-full text-[10px] font-extrabold bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-300">
                                      Nuevo
                                    </span>
                                  )}
                                  {r.status === "NO_BARCODE_OR_INVALID" && (
                                    <span className="px-2 py-0.5 rounded-full text-[10px] font-extrabold bg-red-100 text-red-700 dark:bg-red-950 dark:text-red-300">
                                      Inválido
                                    </span>
                                  )}
                                </td>
                                <td className="px-3 py-2.5 font-mono text-[11px] text-slate-600 dark:text-slate-400">
                                  {r.barcode || "—"}
                                </td>
                                <td className="px-3 py-2.5">
                                  <div className="flex items-start gap-2">
                                    {r.image_url && (
                                      // eslint-disable-next-line @next/next/no-img-element
                                      <img
                                        src={r.image_url}
                                        alt=""
                                        className="w-8 h-8 rounded-lg object-cover border border-slate-200 shrink-0"
                                      />
                                    )}
                                    <div className="min-w-0">
                                      <div className="font-bold text-slate-900 dark:text-slate-100">
                                        {r.resolved_name || r.supplier_raw_name || "Sin nombre"}
                                      </div>
                                      {r.taxonomy?.rubro_name && (
                                        <span className="inline-block text-[10px] font-semibold px-1.5 py-0.5 rounded bg-emerald-50 dark:bg-emerald-950 text-emerald-700 dark:text-emerald-300 mr-1.5">
                                          {r.taxonomy.rubro_name}
                                          {r.taxonomy.category_name
                                            ? ` › ${r.taxonomy.category_name}`
                                            : ""}
                                        </span>
                                      )}
                                      {r.status === "MATCH_GLOBAL" && r.supplier_raw_name && (
                                        <div className="text-[10px] text-slate-400 truncate">
                                          Excel: {r.supplier_raw_name}
                                        </div>
                                      )}
                                      {r.warning && (
                                        <div className="text-[10px] text-amber-600 font-semibold">
                                          {r.warning}
                                        </div>
                                      )}
                                    </div>
                                  </div>
                                </td>
                                <td className="px-3 py-2.5 text-right tabular-nums text-slate-600 dark:text-slate-300 whitespace-nowrap">
                                  {r.new_cost_price !== null ? formatARS(r.new_cost_price) : "—"}
                                </td>
                                <td className="px-3 py-2.5 text-right tabular-nums whitespace-nowrap">
                                  <div className="flex flex-col items-end gap-1">
                                    {r.status === "MATCH_TENANT" && r.previous_sale_price !== null && (
                                      <div className="text-[10px] text-slate-400 flex items-center gap-1">
                                        <span className="line-through">
                                          {formatARS(r.previous_sale_price)}
                                        </span>
                                        {r.price_variation_percent !== null && (
                                          <span
                                            className={`font-bold ${
                                              r.price_variation_percent >= 0
                                                ? "text-emerald-600"
                                                : "text-amber-600"
                                            }`}
                                          >
                                            {r.price_variation_percent >= 0 ? "+" : ""}
                                            {r.price_variation_percent.toFixed(1)}%
                                          </span>
                                        )}
                                      </div>
                                    )}
                                    <input
                                      type="number"
                                      step="0.01"
                                      value={
                                        overrideVal !== undefined
                                          ? overrideVal
                                          : r.new_sale_price ?? ""
                                      }
                                      onChange={(e) =>
                                        setSalePriceOverrides((prev) => ({
                                          ...prev,
                                          [r.row_id]: e.target.value,
                                        }))
                                      }
                                      aria-label={`Precio venta fila ${r.row_id}`}
                                      className="w-24 text-right px-2 py-1 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 font-extrabold text-[#072083] dark:text-blue-300 text-xs tabular-nums"
                                    />
                                  </div>
                                </td>
                                <td className="px-3 py-2.5 text-right tabular-nums text-slate-600 dark:text-slate-300 whitespace-nowrap">
                                  {stockMode === "ignore" ? (
                                    <span className="text-slate-400">Sin cambios</span>
                                  ) : r.new_stock_qty !== null ? (
                                    <span>
                                      {r.previous_stock_qty !== null
                                        ? `${Number(r.previous_stock_qty)} → `
                                        : ""}
                                      <strong className="text-slate-900 dark:text-white">
                                        {Number(r.new_stock_qty)}
                                      </strong>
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

                    {/* Paginación fluida para archivos grandes */}
                    {totalPages > 1 && (
                      <div className="px-4 py-2.5 bg-slate-50 dark:bg-slate-800/80 border-t border-slate-200 dark:border-slate-700 flex items-center justify-between text-xs">
                        <span className="text-slate-500 tabular-nums">
                          Mostrando {(page - 1) * PAGE_SIZE + 1}–
                          {Math.min(page * PAGE_SIZE, filteredRows.length)} de {filteredRows.length}{" "}
                          filas
                        </span>
                        <div className="flex items-center gap-1.5">
                          <button
                            type="button"
                            disabled={page <= 1}
                            onClick={() => setPage((p) => Math.max(1, p - 1))}
                            className="p-1.5 rounded-lg border border-slate-300 dark:border-slate-700 disabled:opacity-40 cursor-pointer"
                          >
                            <ChevronLeft className="w-4 h-4" />
                          </button>
                          <span className="font-bold px-2 tabular-nums">
                            {page} / {totalPages}
                          </span>
                          <button
                            type="button"
                            disabled={page >= totalPages}
                            onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                            className="p-1.5 rounded-lg border border-slate-300 dark:border-slate-700 disabled:opacity-40 cursor-pointer"
                          >
                            <ChevronRight className="w-4 h-4" />
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              )}

              {/* ===================== PASO 3: CONFIRMACIÓN FINAL ===================== */}
              {step === 3 && commitResult && (
                <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-8 text-center space-y-5 shadow-xs">
                  <div className="w-14 h-14 rounded-2xl bg-emerald-100 dark:bg-emerald-950 text-emerald-600 mx-auto flex items-center justify-center">
                    <PackageCheck className="w-8 h-8" />
                  </div>
                  <div>
                    <h3 className="text-lg font-extrabold text-[#072083] dark:text-blue-200">
                      ¡Lista de proveedor impactada con éxito!
                    </h3>
                    <p className="text-xs text-slate-500 mt-1">
                      Todos los cambios se aplicaron de forma atómica con trazabilidad en Kardex e
                      historial de precios.
                    </p>
                  </div>

                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 max-w-2xl mx-auto">
                    <div className="p-3 rounded-xl bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200/70">
                      <p className="text-[11px] font-bold text-emerald-700">Nuevos Creados</p>
                      <p className="text-2xl font-black text-emerald-700 tabular-nums">
                        {commitResult.created_products}
                      </p>
                    </div>
                    <div className="p-3 rounded-xl bg-blue-50 dark:bg-blue-950/40 border border-blue-200/70">
                      <p className="text-[11px] font-bold text-[#072083]">Actualizados</p>
                      <p className="text-2xl font-black text-[#072083] tabular-nums">
                        {commitResult.updated_products}
                      </p>
                    </div>
                    <div className="p-3 rounded-xl bg-amber-50 dark:bg-amber-950/40 border border-amber-200/70">
                      <p className="text-[11px] font-bold text-amber-800">Movs. Kardex</p>
                      <p className="text-2xl font-black text-amber-700 tabular-nums">
                        {commitResult.stock_movements_created}
                      </p>
                    </div>
                    <div className="p-3 rounded-xl bg-slate-100 dark:bg-slate-800 border border-slate-200 dark:border-slate-700">
                      <p className="text-[11px] font-bold text-slate-600 dark:text-slate-300">
                        Omitidos
                      </p>
                      <p className="text-2xl font-black text-slate-700 dark:text-slate-200 tabular-nums">
                        {commitResult.skipped_rows}
                      </p>
                    </div>
                  </div>

                  <div className="flex flex-wrap justify-center gap-3 pt-2">
                    <button
                      type="button"
                      onClick={resetWizard}
                      className="px-4 py-2.5 rounded-xl text-xs font-bold border border-slate-300 dark:border-slate-700 cursor-pointer"
                    >
                      Importar otra lista
                    </button>
                    {onGoToStockTab && (
                      <button
                        type="button"
                        onClick={() => {
                          onClose();
                          onGoToStockTab();
                        }}
                        className="px-4 py-2.5 rounded-xl text-xs font-bold bg-[#072083] text-white cursor-pointer"
                      >
                        Ir a Stock / Kardex
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={onClose}
                      className="px-5 py-2.5 rounded-xl text-xs font-extrabold bg-[#F85B1A] text-white cursor-pointer"
                    >
                      Ver Inventario Actualizado
                    </button>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* ===================== PESTAÑA 2: HISTORIAL DE CARGAS ===================== */}
          {activeTab === "history" && (
            <div className="space-y-3">
              {historyLoading ? (
                <div className="space-y-2.5">
                  {[1, 2, 3].map((k) => (
                    <div
                      key={k}
                      className="h-16 rounded-2xl bg-slate-200 dark:bg-slate-800 animate-pulse"
                    />
                  ))}
                </div>
              ) : historyItems.length === 0 ? (
                <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-10 text-center space-y-2">
                  <History className="w-10 h-10 text-slate-300 mx-auto" />
                  <p className="font-bold text-sm text-slate-700 dark:text-slate-200">
                    Aún no subiste ninguna lista de proveedores
                  </p>
                  <p className="text-xs text-slate-500">
                    Subí tu primer archivo Excel o CSV desde &quot;Nueva Importación&quot;.
                  </p>
                </div>
              ) : (
                historyItems.map((h) => {
                  const dt = new Date(h.committed_at || h.created_at).toLocaleString("es-AR", {
                    dateStyle: "short",
                    timeStyle: "short",
                  });
                  const created = h.commit_report?.created_products ?? 0;
                  const updated = h.commit_report?.updated_products ?? 0;
                  const skipped = h.commit_report?.skipped_rows ?? h.summary.no_barcode_or_invalid;
                  return (
                    <div
                      key={h.batch_id}
                      className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3 shadow-2xs"
                    >
                      <div className="space-y-1 min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <span
                            className={`px-2 py-0.5 rounded-full text-[10px] font-extrabold ${
                              h.status === "COMMITTED"
                                ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
                                : "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300"
                            }`}
                          >
                            {h.status === "COMMITTED" ? "IMPORTADO" : h.status}
                          </span>
                          <span className="font-extrabold text-sm text-slate-900 dark:text-white truncate">
                            {h.filename}
                          </span>
                        </div>
                        <p className="text-xs text-slate-600 dark:text-slate-400 tabular-nums">
                          {h.status === "COMMITTED"
                            ? `${created} nuevos · ${updated} actualizados · ${skipped} omitidos`
                            : `${h.summary.total_rows} filas analizadas (borrador sin confirmar)`}
                        </p>
                        <p className="text-[11px] text-slate-400">
                          {dt} · Subido por{" "}
                          <strong className="text-slate-600 dark:text-slate-300">
                            {h.user_name || "Titular / Supervisor"}
                          </strong>
                        </p>
                      </div>

                      <button
                        type="button"
                        onClick={() => void handleDownloadBatchErrors(h.batch_id)}
                        className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-xs font-bold border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 text-slate-700 dark:text-slate-200 cursor-pointer shrink-0"
                      >
                        <Download className="w-3.5 h-3.5" />
                        Observaciones (.csv)
                      </button>
                    </div>
                  );
                })
              )}
            </div>
          )}
        </div>

        {/* Barra fija inferior para Paso 2 */}
        {activeTab === "new" && step === 2 && preview && (
          <div className="px-5 py-3.5 bg-white dark:bg-slate-900 border-t border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-3 shrink-0">
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={() => setStep(1)}
                className="px-3.5 py-2 rounded-xl text-xs font-bold bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-200 cursor-pointer"
              >
                Volver al Paso 1
              </button>
              <span className="text-xs font-bold text-slate-700 dark:text-slate-300 tabular-nums">
                Listo para importar{" "}
                <strong className="text-emerald-700 dark:text-emerald-400">
                  {impactStats.toCreate} artículos nuevos
                </strong>{" "}
                y actualizar{" "}
                <strong className="text-[#072083] dark:text-blue-300">
                  {impactStats.toUpdate} precios
                </strong>
              </span>
            </div>

            <button
              type="button"
              disabled={committing || impactStats.totalActive === 0 || previewExpired}
              onClick={() => void handleCommit()}
              className="inline-flex items-center gap-2 px-6 py-2.5 rounded-xl text-sm font-extrabold bg-[#F85B1A] hover:bg-[#D9480F] text-white shadow-md disabled:opacity-50 cursor-pointer"
            >
              {committing ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  Impactando en inventario...
                </>
              ) : (
                <>
                  <CheckCircle2 className="w-4 h-4" />
                  Confirmar e Impactar en Inventario ({impactStats.totalActive})
                </>
              )}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
