"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { ArrowDownUp, Download, RefreshCw, Search } from "lucide-react";
import { useToast } from "@/components/ToastProvider";
import { API_BASE_URL, apiFetch, getToken } from "@/lib/api";
import {
  UNIT_TYPE_OPTIONS,
  type KardexListResponse,
  type KardexMovementItem,
  type MerchantProduct,
} from "@/lib/types";

interface KardexTabProps {
  merchantId: string;
  merchantSlug: string;
  products: MerchantProduct[];
  onAdjusted: () => Promise<void> | void;
}

const PRESET_REASONS = [
  "INVENTARIO_FISICO",
  "INGRESO_COMPRA",
  "MERMA_ROTURA",
  "VENCIMIENTO",
  "DEVOLUCION_CLIENTE",
  "AJUSTE_MANUAL",
] as const;

const MOVEMENT_TYPES = [
  "MANUAL_DELTA_IN",
  "MANUAL_DELTA_OUT",
  "MANUAL_SET_STOCK",
] as const;

function formatQty(val: string | number, unitType: string): string {
  const num = Number(val);
  if (Number.isNaN(num)) return String(val);
  if (unitType === "UNIDAD") {
    return String(Math.round(num));
  }
  return num.toLocaleString("es-AR", {
    minimumFractionDigits: 0,
    maximumFractionDigits: 4,
  });
}

export default function KardexTab({
  merchantId,
  merchantSlug,
  products,
  onAdjusted,
}: KardexTabProps) {
  const { toastSuccess, toastError } = useToast();

  // Formulario de ajuste manual
  const [selectedProductId, setSelectedProductId] = useState<string>("");
  const [mode, setMode] = useState<"DELTA" | "SET_STOCK">("DELTA");
  const [valueInput, setValueInput] = useState<string>("");
  const [reasonCode, setReasonCode] = useState<string>("INVENTARIO_FISICO");
  const [notes, setNotes] = useState<string>("");
  const [submitting, setSubmitting] = useState(false);

  // Filtros de consulta Kardex
  const [filterProductId, setFilterProductId] = useState<string>("");
  const [filterUnitType, setFilterUnitType] = useState<string>("");
  const [filterMovementType, setFilterMovementType] = useState<string>("");
  const [filterQ, setFilterQ] = useState<string>("");
  const [dateFrom, setDateFrom] = useState<string>("");
  const [dateTo, setDateTo] = useState<string>("");
  const [page, setPage] = useState<number>(1);
  const pageSize = 30;

  // Resultados
  const [loading, setLoading] = useState<boolean>(false);
  const [exporting, setExporting] = useState<boolean>(false);
  const [data, setData] = useState<KardexListResponse | null>(null);

  useEffect(() => {
    if (!selectedProductId && products.length > 0) {
      setSelectedProductId(products[0].id);
    }
  }, [products, selectedProductId]);

  const selectedProduct = useMemo(
    () => products.find((p) => p.id === selectedProductId) || null,
    [products, selectedProductId]
  );

  const selectedUnitType = (selectedProduct?.unit_type || "UNIDAD").toUpperCase();
  const isUnidad = selectedUnitType === "UNIDAD";

  // Previsualización en vivo del stock resultante
  const previewResult = useMemo(() => {
    if (!selectedProduct || !valueInput.trim()) return null;
    const current = Number(selectedProduct.stock_qty);
    const val = Number(valueInput.replace(",", "."));
    if (Number.isNaN(val)) return null;
    const resulting = mode === "DELTA" ? current + val : val;
    const delta = mode === "DELTA" ? val : val - current;
    return { current, delta, resulting };
  }, [selectedProduct, valueInput, mode]);

  const buildQueryParams = useCallback(
    (includePagination: boolean) => {
      const qs = new URLSearchParams();
      if (filterProductId) qs.set("product_id", filterProductId);
      if (filterUnitType) qs.set("unit_type", filterUnitType);
      if (filterMovementType) qs.set("movement_type", filterMovementType);
      if (filterQ.trim()) qs.set("q", filterQ.trim());
      if (dateFrom) qs.set("date_from", `${dateFrom}T00:00:00Z`);
      if (dateTo) qs.set("date_to", `${dateTo}T23:59:59Z`);
      if (includePagination) {
        qs.set("page", String(page));
        qs.set("page_size", String(pageSize));
      }
      return qs.toString();
    },
    [filterProductId, filterUnitType, filterMovementType, filterQ, dateFrom, dateTo, page]
  );

  const loadKardex = useCallback(async () => {
    setLoading(true);
    try {
      const qs = buildQueryParams(true);
      const res = await apiFetch<KardexListResponse>(
        `/tenant/stock/kardex${qs ? `?${qs}` : ""}`,
        { merchantId }
      );
      setData(res);
    } catch (err) {
      toastError(err instanceof Error ? err.message : "Error al cargar el Kardex.");
    } finally {
      setLoading(false);
    }
  }, [buildQueryParams, merchantId, toastError]);

  useEffect(() => {
    void loadKardex();
  }, [loadKardex]);

  const handleSubmitAdjustment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedProduct) {
      toastError("Seleccioná un artículo para ajustar.");
      return;
    }
    const normalizedVal = valueInput.trim().replace(",", ".");
    const numVal = Number(normalizedVal);
    if (!normalizedVal || Number.isNaN(numVal)) {
      toastError("Ingresá una cantidad numérica válida.");
      return;
    }
    if (isUnidad && !Number.isInteger(numVal)) {
      toastError("Los artículos con tipo de unidad UNIDAD solo admiten cantidades enteras.");
      return;
    }
    if (mode === "DELTA" && numVal === 0) {
      toastError("En modo Variación (DELTA) el valor debe ser distinto de 0.");
      return;
    }

    setSubmitting(true);
    try {
      await apiFetch("/tenant/stock/adjustments", {
        method: "POST",
        merchantId,
        body: JSON.stringify({
          items: [
            {
              product_id: selectedProduct.id,
              mode,
              value: normalizedVal,
              reason_code: reasonCode.trim().toUpperCase() || "AJUSTE_MANUAL",
              notes: notes.trim() ? notes.trim().toUpperCase() : null,
            },
          ],
        }),
      });
      toastSuccess("Ajuste de stock registrado correctamente en el Kardex.");
      setValueInput("");
      setNotes("");
      await onAdjusted();
      await loadKardex();
    } catch (err) {
      toastError(err instanceof Error ? err.message : "No se pudo registrar el ajuste.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleExportCsv = async () => {
    setExporting(true);
    try {
      const token = getToken();
      const qs = buildQueryParams(false);
      const res = await fetch(
        `${API_BASE_URL}/tenant/stock/kardex/export${qs ? `?${qs}` : ""}`,
        {
          headers: {
            ...(token ? { Authorization: `Bearer ${token}` } : {}),
            "X-Merchant-ID": merchantId,
          },
        }
      );
      if (!res.ok) {
        throw new Error("No se pudo exportar el archivo CSV del Kardex.");
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `kardex_${merchantSlug}_${new Date().toISOString().slice(0, 10)}.csv`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      toastSuccess("Kardex exportado en CSV correctamente.");
    } catch (err) {
      toastError(err instanceof Error ? err.message : "Error al exportar CSV.");
    } finally {
      setExporting(false);
    }
  };

  const totalPages = data ? Math.max(1, Math.ceil(data.total / pageSize)) : 1;

  return (
    <div className="space-y-5">
      {/* 1. Formulario de Ajuste Manual Atómico (DELTA / SET_STOCK) */}
      <form
        onSubmit={handleSubmitAdjustment}
        className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-5 shadow-xs space-y-4"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="font-extrabold text-sm text-[var(--color-secondary)] flex items-center gap-2">
              <ArrowDownUp className="w-4 h-4 text-[var(--color-primary)]" />
              Ajuste Manual de Stock (Kardex Atómico)
            </h3>
            <p className="text-xs text-[var(--color-text-muted)]">
              Validación estricta por tipo de unidad: enteros para <strong>UNIDAD</strong> y hasta 4
              decimales para litros, gramos, metros cuadrados, etc.
            </p>
          </div>
          <div className="inline-flex rounded-xl border border-slate-200 bg-slate-50 p-1 text-xs font-bold">
            <button
              type="button"
              onClick={() => setMode("DELTA")}
              className={`px-3 py-1.5 rounded-lg cursor-pointer transition-colors ${
                mode === "DELTA"
                  ? "bg-[var(--color-primary)] text-white shadow-xs"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              Variación (+/- DELTA)
            </button>
            <button
              type="button"
              onClick={() => setMode("SET_STOCK")}
              className={`px-3 py-1.5 rounded-lg cursor-pointer transition-colors ${
                mode === "SET_STOCK"
                  ? "bg-[var(--color-secondary)] text-white shadow-xs"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              Fijar Stock Exacto (SET)
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-12 gap-3 items-end">
          <div className="md:col-span-4">
            <label className="block text-xs font-bold mb-1">Artículo</label>
            <select
              value={selectedProductId}
              onChange={(e) => setSelectedProductId(e.target.value)}
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs bg-white"
            >
              {products.length === 0 && <option value="">Sin artículos en inventario</option>}
              {products.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.master_name} · [{p.unit_type || "UNIDAD"}] · Stock:{" "}
                  {formatQty(p.stock_qty, p.unit_type || "UNIDAD")}
                </option>
              ))}
            </select>
          </div>

          <div className="md:col-span-2">
            <label className="block text-xs font-bold mb-1">
              {mode === "DELTA" ? "Cantidad (+/-)" : "Nuevo Stock"}
            </label>
            <input
              type="number"
              step={isUnidad ? "1" : "0.0001"}
              required
              value={valueInput}
              onChange={(e) => setValueInput(e.target.value)}
              placeholder={isUnidad ? (mode === "DELTA" ? "-2 o 10" : "25") : "1.2500"}
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs tabular-nums"
            />
          </div>

          <div className="md:col-span-2">
            <label className="block text-xs font-bold mb-1">Motivo (MAYÚSCULA)</label>
            <select
              value={reasonCode}
              onChange={(e) => setReasonCode(e.target.value)}
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs bg-white"
            >
              {PRESET_REASONS.map((r) => (
                <option key={r} value={r}>
                  {r}
                </option>
              ))}
            </select>
          </div>

          <div className="md:col-span-3">
            <label className="block text-xs font-bold mb-1">Notas (opcional)</label>
            <input
              type="text"
              value={notes}
              onChange={(e) => setNotes(e.target.value.toUpperCase())}
              placeholder="EJ. CONTEO MENSUAL DEPOSITO"
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs uppercase"
            />
          </div>

          <div className="md:col-span-1">
            <button
              type="submit"
              disabled={submitting || !selectedProduct}
              className="w-full py-2 px-3 rounded-xl text-xs font-extrabold bg-[var(--color-primary)] hover:bg-[var(--color-primary-hover)] disabled:opacity-50 text-white cursor-pointer"
            >
              {submitting ? "..." : "Aplicar"}
            </button>
          </div>
        </div>

        {previewResult && selectedProduct && (
          <div className="flex flex-wrap items-center gap-4 rounded-xl bg-slate-50 border border-slate-200 px-3.5 py-2 text-xs">
            <span className="font-semibold text-slate-600">
              Unidad:{" "}
              <strong className="text-[var(--color-secondary)]">{selectedUnitType}</strong>
            </span>
            <span className="tabular-nums">
              Anterior: <strong>{formatQty(previewResult.current, selectedUnitType)}</strong>
            </span>
            <span
              className={`font-bold tabular-nums ${
                previewResult.delta >= 0 ? "text-emerald-700" : "text-red-600"
              }`}
            >
              Delta: {previewResult.delta >= 0 ? "+" : ""}
              {formatQty(previewResult.delta, selectedUnitType)}
            </span>
            <span
              className={`font-extrabold tabular-nums ${
                previewResult.resulting < 0 ? "text-red-600" : "text-[var(--color-secondary)]"
              }`}
            >
              Resultante: {formatQty(previewResult.resulting, selectedUnitType)}
              {previewResult.resulting < 0 ? " (Negativo)" : ""}
            </span>
          </div>
        )}
      </form>

      {/* 2. Filtros avanzados, saldos por rango y exportación CSV */}
      <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-5 shadow-xs space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="font-extrabold text-sm text-[var(--color-secondary)]">
              Historial Inmutable de Kardex ({data?.total ?? 0} movimientos)
            </h3>
            <p className="text-xs text-[var(--color-text-muted)]">
              Filtrá por artículo y rango de fechas para ver saldo inicial/final y descargar CSV.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => void loadKardex()}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-bold border border-slate-300 hover:bg-slate-100 cursor-pointer"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
              Actualizar
            </button>
            <button
              type="button"
              disabled={exporting}
              onClick={handleExportCsv}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl text-xs font-extrabold bg-[var(--color-secondary)] hover:bg-[var(--color-secondary-dark)] disabled:opacity-50 text-white cursor-pointer"
            >
              <Download className="w-3.5 h-3.5" />
              {exporting ? "Exportando..." : "Exportar CSV"}
            </button>
          </div>
        </div>

        {/* Barra de filtros */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-2.5">
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2.5" />
            <input
              type="text"
              value={filterQ}
              onChange={(e) => {
                setFilterQ(e.target.value);
                setPage(1);
              }}
              placeholder="Buscar artículo, código, motivo..."
              className="w-full rounded-xl border border-slate-300 pl-8 pr-2.5 py-1.5 text-xs"
            />
          </div>

          <select
            value={filterProductId}
            onChange={(e) => {
              setFilterProductId(e.target.value);
              setPage(1);
            }}
            className="rounded-xl border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
          >
            <option value="">Artículo: TODOS</option>
            {products.map((p) => (
              <option key={p.id} value={p.id}>
                {p.master_name}
              </option>
            ))}
          </select>

          <select
            value={filterUnitType}
            onChange={(e) => {
              setFilterUnitType(e.target.value);
              setPage(1);
            }}
            className="rounded-xl border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
          >
            <option value="">Unidad: TODAS</option>
            {UNIT_TYPE_OPTIONS.map((u) => (
              <option key={u} value={u}>
                {u}
              </option>
            ))}
          </select>

          <select
            value={filterMovementType}
            onChange={(e) => {
              setFilterMovementType(e.target.value);
              setPage(1);
            }}
            className="rounded-xl border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
          >
            <option value="">Movimiento: TODOS</option>
            {MOVEMENT_TYPES.map((mt) => (
              <option key={mt} value={mt}>
                {mt}
              </option>
            ))}
          </select>

          <input
            type="date"
            value={dateFrom}
            onChange={(e) => {
              setDateFrom(e.target.value);
              setPage(1);
            }}
            aria-label="Fecha desde"
            className="rounded-xl border border-slate-300 px-2.5 py-1.5 text-xs"
          />

          <input
            type="date"
            value={dateTo}
            onChange={(e) => {
              setDateTo(e.target.value);
              setPage(1);
            }}
            aria-label="Fecha hasta"
            className="rounded-xl border border-slate-300 px-2.5 py-1.5 text-xs"
          />
        </div>

        {/* Saldos inicial y final del rango (cuando se filtra por artículo) */}
        {filterProductId && data && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 flex items-center justify-between">
              <span className="text-xs font-bold text-slate-600 uppercase">
                Saldo Inicial del Rango
              </span>
              <span className="text-lg font-extrabold text-[var(--color-secondary)] tabular-nums">
                {data.opening_balance !== null ? Number(data.opening_balance) : "—"}
              </span>
            </div>
            <div className="rounded-xl border border-orange-200 bg-orange-50/50 px-4 py-3 flex items-center justify-between">
              <span className="text-xs font-bold text-slate-700 uppercase">
                Saldo Final del Rango
              </span>
              <span className="text-lg font-extrabold text-[var(--color-primary)] tabular-nums">
                {data.closing_balance !== null ? Number(data.closing_balance) : "—"}
              </span>
            </div>
          </div>
        )}

        {/* Tabla de movimientos */}
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-50 text-[var(--color-text-muted)] uppercase">
              <tr>
                <th className="p-2.5">Fecha</th>
                <th className="p-2.5">Artículo</th>
                <th className="p-2.5">Unidad</th>
                <th className="p-2.5">Tipo</th>
                <th className="p-2.5 text-right">Anterior</th>
                <th className="p-2.5 text-right">Delta</th>
                <th className="p-2.5 text-right">Resultante</th>
                <th className="p-2.5">Motivo / Notas</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(!data || data.items.length === 0) && (
                <tr>
                  <td colSpan={8} className="p-6 text-center text-[var(--color-text-muted)]">
                    {loading
                      ? "Cargando movimientos de Kardex..."
                      : "No hay movimientos registrados para los filtros seleccionados."}
                  </td>
                </tr>
              )}
              {data?.items.map((mv: KardexMovementItem) => {
                const deltaNum = Number(mv.quantity_delta);
                return (
                  <tr key={mv.id} className="hover:bg-slate-50/70">
                    <td className="p-2.5 whitespace-nowrap text-[var(--color-text-muted)] tabular-nums">
                      {new Date(mv.created_at).toLocaleString("es-AR", {
                        dateStyle: "short",
                        timeStyle: "short",
                      })}
                    </td>
                    <td className="p-2.5">
                      <p className="font-bold text-slate-900">{mv.product_name}</p>
                      {mv.barcode && (
                        <p className="text-[10px] font-mono text-slate-500">{mv.barcode}</p>
                      )}
                    </td>
                    <td className="p-2.5">
                      <span className="inline-flex px-2 py-0.5 rounded-full text-[10px] font-bold bg-[#072083]/10 text-[#072083]">
                        {mv.unit_type}
                      </span>
                    </td>
                    <td className="p-2.5 font-semibold">{mv.movement_type}</td>
                    <td className="p-2.5 text-right tabular-nums">
                      {formatQty(mv.previous_stock, mv.unit_type)}
                    </td>
                    <td
                      className={`p-2.5 text-right font-extrabold tabular-nums ${
                        deltaNum >= 0 ? "text-emerald-600" : "text-red-600"
                      }`}
                    >
                      {deltaNum >= 0 ? "+" : ""}
                      {formatQty(mv.quantity_delta, mv.unit_type)}
                    </td>
                    <td className="p-2.5 text-right font-bold tabular-nums text-[var(--color-secondary)]">
                      {formatQty(mv.resulting_stock, mv.unit_type)}
                    </td>
                    <td className="p-2.5">
                      <span className="inline-flex px-2 py-0.5 rounded-md bg-amber-50 text-amber-900 font-bold text-[10px]">
                        {mv.reason_code}
                      </span>
                      {mv.notes && (
                        <p className="text-[11px] text-slate-500 mt-0.5">{mv.notes}</p>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        {/* Paginación */}
        {totalPages > 1 && (
          <div className="flex items-center justify-between pt-2 border-t border-slate-100 text-xs">
            <span className="text-[var(--color-text-muted)]">
              Página {page} de {totalPages}
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="px-3 py-1 rounded-lg border border-slate-300 disabled:opacity-40 cursor-pointer font-semibold"
              >
                Anterior
              </button>
              <button
                type="button"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                className="px-3 py-1 rounded-lg border border-slate-300 disabled:opacity-40 cursor-pointer font-semibold"
              >
                Siguiente
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
