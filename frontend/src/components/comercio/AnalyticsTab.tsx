"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  BarChart3,
  Bell,
  MessageSquare,
  Radar,
  Star,
  TrendingUp,
  Users,
} from "lucide-react";
import { apiFetch, formatARS } from "@/lib/api";
import type { Merchant, MerchantReviewsResponse } from "@/lib/types";

interface DailySeriesPoint {
  date: string;
  label: string;
  revenue: string;
  profit: string;
  sales_count: number;
}

interface PaymentBreakdownItem {
  method: string;
  label: string;
  amount: string;
  count: number;
  percent: number;
}

interface TopProductItem {
  name: string;
  qty: string;
  revenue: string;
  profit: string;
}

interface SellerRankingItem {
  seller_name: string;
  sales_count: number;
  revenue: string;
}

interface MerchantAlertItem {
  severity: "HIGH" | "MEDIUM" | "INFO";
  category: string;
  title: string;
  detail: string;
}

interface MerchantAnalytics {
  total_30d_revenue: string;
  total_30d_profit: string;
  total_30d_sales_count: number;
  avg_ticket: string;
  quote_total: number;
  quote_converted: number;
  quote_conversion_rate: number;
  stock_health: {
    healthy: number;
    low_stock: number;
    out_of_stock: number;
  };
  daily_series: DailySeriesPoint[];
  by_payment_method: PaymentBreakdownItem[];
  top_products: TopProductItem[];
  seller_ranking: SellerRankingItem[];
  alerts: MerchantAlertItem[];
}

interface LocalDemand {
  radius_km: number;
  total_local_searches: number;
  opportunities: { term: string; searches_count: number; merchant_offers_it: boolean }[];
  all_terms: { term: string; searches_count: number; merchant_offers_it: boolean }[];
}

interface AnalyticsTabProps {
  merchant: Merchant;
  onNotify: (msg: string) => void;
  onFail: (err: unknown) => void;
}

export default function AnalyticsTab({ merchant, onNotify, onFail }: AnalyticsTabProps) {
  const [analytics, setAnalytics] = useState<MerchantAnalytics | null>(null);
  const [demand, setDemand] = useState<LocalDemand | null>(null);
  const [rubroInsights, setRubroInsights] = useState<{
    rubro_names: string[];
    top_sold_in_rubro: { name: string; count: number }[];
    top_searched_found: { name: string; count: number }[];
    top_searched_unmet: { name: string; count: number }[];
  } | null>(null);
  const [reviews, setReviews] = useState<MerchantReviewsResponse | null>(null);
  const [replyDrafts, setReplyDrafts] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);

  const loadAnalytics = useCallback(async () => {
    setLoading(true);
    try {
      const [an, dem, rev, rIns] = await Promise.all([
        apiFetch<MerchantAnalytics>("/merchant/sales/analytics", { merchantId: merchant.id }),
        apiFetch<LocalDemand>("/merchant/sales/local-demand", { merchantId: merchant.id }).catch(
          () => null
        ),
        apiFetch<MerchantReviewsResponse>(`/merchants/${merchant.id}/reviews`, {
          auth: false,
          merchantId: null,
        }).catch(() => null),
        apiFetch<{
          rubro_names: string[];
          top_sold_in_rubro: { name: string; count: number }[];
          top_searched_found: { name: string; count: number }[];
          top_searched_unmet: { name: string; count: number }[];
        }>("/tenant/analytics/rubro-insights", { merchantId: merchant.id }).catch(() => null),
      ]);
      setAnalytics(an);
      setDemand(dem);
      setReviews(rev);
      setRubroInsights(rIns);
    } catch (err) {
      onFail(err);
    } finally {
      setLoading(false);
    }
  }, [merchant.id, onFail]);

  useEffect(() => {
    void loadAnalytics();
  }, [loadAnalytics]);

  const handleReplyReview = async (reviewId: string) => {
    const text = (replyDrafts[reviewId] || "").trim();
    if (!text) return;
    try {
      await apiFetch(`/merchant/reviews/${reviewId}/reply`, {
        method: "POST",
        merchantId: merchant.id,
        body: JSON.stringify({ reply: text }),
      });
      setReplyDrafts((prev) => ({ ...prev, [reviewId]: "" }));
      onNotify("Respuesta publicada en la reseña del cliente.");
      await loadAnalytics();
    } catch (err) {
      onFail(err);
    }
  };

  if (loading && !analytics) {
    return (
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4 animate-pulse">
        {[1, 2, 3, 4].map((i) => (
          <div key={i} className="h-24 bg-white rounded-2xl border border-slate-200" />
        ))}
      </div>
    );
  }

  if (!analytics) return null;

  const maxDailyRev = Math.max(
    1,
    ...analytics.daily_series.map((d) => parseFloat(d.revenue || "0"))
  );
  const maxTopProdRev = Math.max(
    1,
    ...analytics.top_products.map((p) => parseFloat(p.revenue || "0"))
  );

  return (
    <div className="space-y-5">
      {/* KPIs principales 30 días */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-4 shadow-xs">
          <p className="text-[11px] font-bold uppercase text-slate-500">Facturación 30 días</p>
          <p className="text-2xl font-extrabold text-[var(--color-secondary)] mt-1">
            {formatARS(analytics.total_30d_revenue)}
          </p>
          <p className="text-[11px] text-slate-500 mt-0.5">
            {analytics.total_30d_sales_count} ventas pagas
          </p>
        </div>

        <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-4 shadow-xs">
          <p className="text-[11px] font-bold uppercase text-slate-500">Ganancia Neta 30d</p>
          <p className="text-2xl font-extrabold text-emerald-700 mt-1">
            {formatARS(analytics.total_30d_profit)}
          </p>
          <p className="text-[11px] text-slate-500 mt-0.5">
            Ticket promedio: {formatARS(analytics.avg_ticket)}
          </p>
        </div>

        <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-4 shadow-xs">
          <p className="text-[11px] font-bold uppercase text-slate-500">Conversión Presupuestos</p>
          <p className="text-2xl font-extrabold text-[var(--color-primary)] mt-1">
            {analytics.quote_conversion_rate}%
          </p>
          <p className="text-[11px] text-slate-500 mt-0.5">
            {analytics.quote_converted} de {analytics.quote_total} convertidos
          </p>
        </div>

        <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-4 shadow-xs">
          <p className="text-[11px] font-bold uppercase text-slate-500">Salud del Stock</p>
          <p className="text-2xl font-extrabold text-[var(--color-secondary)] mt-1">
            {analytics.stock_health.healthy}{" "}
            <span className="text-xs font-semibold text-emerald-600">sanos</span>
          </p>
          <p className="text-[11px] text-amber-700 font-semibold mt-0.5">
            {analytics.stock_health.low_stock} bajos · {analytics.stock_health.out_of_stock} sin
            stock
          </p>
        </div>
      </div>

      {/* Alertas Inteligentes */}
      {analytics.alerts.length > 0 && (
        <div className="bg-[var(--color-surface)] border-2 border-[var(--color-accent)]/50 rounded-2xl p-4 space-y-2.5 shadow-xs">
          <h3 className="font-extrabold text-sm text-[var(--color-secondary)] flex items-center gap-1.5">
            <Bell className="w-4 h-4 text-[var(--color-primary)]" />
            Alertas Inteligentes del Local ({analytics.alerts.length})
          </h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
            {analytics.alerts.map((al, idx) => (
              <div
                key={`${al.category}-${idx}`}
                className={`rounded-xl px-3 py-2.5 text-xs border flex items-start gap-2 ${
                  al.severity === "HIGH"
                    ? "bg-red-50 border-red-200 text-red-900"
                    : al.severity === "MEDIUM"
                      ? "bg-amber-50 border-amber-200 text-amber-900"
                      : "bg-blue-50 border-blue-200 text-slate-800"
                }`}
              >
                <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
                <div>
                  <p className="font-bold">{al.title}</p>
                  <p className="opacity-85">{al.detail}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Gráfico 14 días: Facturación vs Ganancia + Distribución Medios de Pago */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-8 bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-5 shadow-xs space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-extrabold text-sm text-[var(--color-secondary)] flex items-center gap-1.5">
              <BarChart3 className="w-4 h-4 text-[var(--color-primary)]" />
              Facturación vs. Ganancia (Últimos 14 días)
            </h3>
            <div className="flex items-center gap-3 text-[11px] font-bold">
              <span className="inline-flex items-center gap-1">
                <span className="w-2.5 h-2.5 rounded-xs bg-[var(--color-secondary)]" /> Facturado
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="w-2.5 h-2.5 rounded-xs bg-[var(--color-primary)]" /> Ganancia
              </span>
            </div>
          </div>

          <div className="h-48 flex items-end gap-1.5 pt-4 border-b border-slate-100">
            {analytics.daily_series.map((d) => {
              const revH = Math.max(4, Math.round((parseFloat(d.revenue) / maxDailyRev) * 100));
              const profH = Math.max(2, Math.round((parseFloat(d.profit) / maxDailyRev) * 100));
              const hasSales = d.sales_count > 0;
              return (
                <div
                  key={d.date}
                  title={`${d.label}: Facturado ${formatARS(d.revenue)} · Ganancia ${formatARS(d.profit)} (${d.sales_count} ventas)`}
                  className="flex-1 flex flex-col items-center gap-1 h-full justify-end group"
                >
                  <div className="w-full flex items-end justify-center gap-0.5 h-36">
                    <div
                      style={{ height: `${hasSales ? revH : 2}%` }}
                      className={`w-2.5 sm:w-3 rounded-t-sm transition-all ${
                        hasSales ? "bg-[var(--color-secondary)]" : "bg-slate-200"
                      }`}
                    />
                    <div
                      style={{ height: `${hasSales ? profH : 2}%` }}
                      className={`w-2.5 sm:w-3 rounded-t-sm transition-all ${
                        hasSales ? "bg-[var(--color-primary)]" : "bg-slate-100"
                      }`}
                    />
                  </div>
                  <span className="text-[9px] text-slate-500 font-semibold">{d.label}</span>
                </div>
              );
            })}
          </div>
        </div>

        {/* Medios de Pago */}
        <div className="lg:col-span-4 bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-5 shadow-xs space-y-3">
          <h3 className="font-extrabold text-sm text-[var(--color-secondary)] flex items-center gap-1.5">
            <TrendingUp className="w-4 h-4 text-emerald-600" />
            Cobros por Medio de Pago
          </h3>
          {analytics.by_payment_method.length === 0 ? (
            <p className="text-xs text-[var(--color-text-muted)]">Sin cobros registrados aún.</p>
          ) : (
            <div className="space-y-3">
              {analytics.by_payment_method.map((pm) => (
                <div key={pm.method} className="space-y-1 text-xs">
                  <div className="flex items-center justify-between font-bold">
                    <span>{pm.label}</span>
                    <span className="text-[var(--color-secondary)]">
                      {formatARS(pm.amount)} ({pm.percent}%)
                    </span>
                  </div>
                  <div className="w-full h-2.5 bg-slate-100 rounded-full overflow-hidden">
                    <div
                      style={{ width: `${Math.min(100, pm.percent)}%` }}
                      className={`h-full rounded-full ${
                        pm.method === "CASH"
                          ? "bg-emerald-500"
                          : pm.method === "MP_QR"
                            ? "bg-[#009EE3]"
                            : pm.method === "MP_POSNET"
                              ? "bg-[var(--color-secondary)]"
                              : "bg-[var(--color-primary)]"
                      }`}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Top 5 Productos + Ranking de Vendedores */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-5 shadow-xs space-y-3">
          <h3 className="font-extrabold text-sm text-[var(--color-secondary)]">
            Top 5 Artículos Más Vendidos (30 días)
          </h3>
          {analytics.top_products.length === 0 ? (
            <p className="text-xs text-[var(--color-text-muted)]">Sin ventas en el período.</p>
          ) : (
            <div className="space-y-2.5">
              {analytics.top_products.map((p) => {
                const wPct = Math.round((parseFloat(p.revenue) / maxTopProdRev) * 100);
                return (
                  <div key={p.name} className="space-y-1 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-bold truncate">{p.name}</span>
                      <span className="shrink-0 font-bold text-[var(--color-secondary)]">
                        {formatARS(p.revenue)} ·{" "}
                        <span className="text-emerald-700">+{formatARS(p.profit)}</span>
                      </span>
                    </div>
                    <div className="w-full h-2 bg-slate-100 rounded-full overflow-hidden">
                      <div
                        style={{ width: `${Math.max(6, wPct)}%` }}
                        className="h-full bg-[var(--color-primary)] rounded-full"
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-5 shadow-xs space-y-3">
          <h3 className="font-extrabold text-sm text-[var(--color-secondary)] flex items-center gap-1.5">
            <Users className="w-4 h-4 text-[var(--color-primary)]" />
            Rendimiento por Vendedor / Caja
          </h3>
          {analytics.seller_ranking.length === 0 ? (
            <p className="text-xs text-[var(--color-text-muted)]">Sin datos de vendedores aún.</p>
          ) : (
            <div className="divide-y divide-slate-100">
              {analytics.seller_ranking.map((s, idx) => (
                <div key={s.seller_name} className="py-2 flex items-center justify-between text-xs">
                  <div className="flex items-center gap-2">
                    <span className="w-6 h-6 rounded-full bg-[var(--color-secondary)] text-white font-extrabold flex items-center justify-center text-[10px]">
                      {idx + 1}
                    </span>
                    <div>
                      <p className="font-bold text-slate-800">{s.seller_name}</p>
                      <p className="text-[11px] text-slate-500">{s.sales_count} ventas</p>
                    </div>
                  </div>
                  <span className="font-extrabold text-[var(--color-secondary)]">
                    {formatARS(s.revenue)}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Radar de Demanda Insatisfecha (Radio 5 km) */}
      <div className="bg-[var(--color-surface)] border-2 border-[var(--color-secondary)]/20 rounded-2xl p-5 shadow-xs space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="font-extrabold text-sm text-[var(--color-secondary)] flex items-center gap-1.5">
              <Radar className="w-4 h-4 text-[var(--color-primary)]" />
              Radar de Demanda en tu Zona (Radio {demand?.radius_km ?? 5} km · Últimos 30 días)
            </h3>
            <p className="text-xs text-[var(--color-text-muted)]">
              Lo que buscan los vecinos cerca de tu local. En naranja destacamos oportunidades que
              todavía no ofrecés.
            </p>
          </div>
          <span className="px-2.5 py-1 rounded-full bg-blue-50 text-[var(--color-secondary)] text-[11px] font-bold">
            {demand?.total_local_searches ?? 0} búsquedas locales
          </span>
        </div>

        {!demand || demand.all_terms.length === 0 ? (
          <p className="text-xs text-[var(--color-text-muted)]">
            Aún no hay suficientes búsquedas registradas cerca de tu local. A medida que los vecinos
            busquen en el mapa, aparecerán aquí las oportunidades de demanda.
          </p>
        ) : (
          <div className="flex flex-wrap gap-2">
            {demand.all_terms.map((item) => (
              <span
                key={item.term}
                className={`px-3 py-1.5 rounded-xl text-xs font-bold border ${
                  item.merchant_offers_it
                    ? "bg-emerald-50 text-emerald-800 border-emerald-200"
                    : "bg-orange-50 text-[var(--color-primary)] border-orange-300"
                }`}
              >
                {item.term} ({item.searches_count}){" "}
                {item.merchant_offers_it ? "· Ya lo vendés ✓" : "· Oportunidad"}
              </span>
            ))}
          </div>
        )}
      </div>

      {/* Reseñas de Clientes y Respuesta del Comerciante */}
      <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-5 shadow-xs space-y-3">
        <h3 className="font-extrabold text-sm text-[var(--color-secondary)] flex items-center gap-1.5">
          <MessageSquare className="w-4 h-4 text-[var(--color-accent)]" />
          Reseñas de Clientes ({reviews?.review_count ?? 0} · ★ {reviews?.rating_avg ?? "0.0"})
        </h3>
        {!reviews || reviews.reviews.length === 0 ? (
          <p className="text-xs text-[var(--color-text-muted)]">
            Todavía no recibiste reseñas de clientes.
          </p>
        ) : (
          <div className="space-y-3">
            {reviews.reviews.map((r) => (
              <div key={r.id} className="border border-slate-200 rounded-xl p-3.5 text-xs space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="font-bold text-slate-900">{r.consumer_name}</span>
                    {r.is_verified_purchase && (
                      <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-700 text-[10px] font-bold">
                        Compra verificada
                      </span>
                    )}
                  </div>
                  <span className="inline-flex items-center gap-0.5 font-extrabold text-amber-600">
                    <Star className="w-3.5 h-3.5 fill-amber-400 text-amber-400" /> {r.rating}/5
                  </span>
                </div>
                {r.comment && <p className="text-slate-700">{r.comment}</p>}
                {r.merchant_reply ? (
                  <div className="bg-blue-50 border-l-3 border-[var(--color-secondary)] px-3 py-2 rounded-r-lg">
                    <p className="text-[10px] font-bold text-[var(--color-secondary)]">
                      Tu respuesta:
                    </p>
                    <p className="text-slate-700">{r.merchant_reply}</p>
                  </div>
                ) : (
                  <div className="flex gap-2 pt-1">
                    <input
                      type="text"
                      value={replyDrafts[r.id] || ""}
                      onChange={(e) =>
                        setReplyDrafts((prev) => ({ ...prev, [r.id]: e.target.value }))
                      }
                      placeholder="Escribí una respuesta amable al cliente..."
                      className="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                    />
                    <button
                      type="button"
                      onClick={() => handleReplyReview(r.id)}
                      className="px-3 py-1.5 rounded-lg bg-[var(--color-secondary)] text-white font-bold cursor-pointer"
                    >
                      Responder
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Radar de Demanda y Ventas en tu Rubro */}
      {rubroInsights && (
        <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-5 shadow-xs space-y-4">
          <div>
            <h3 className="font-extrabold text-sm text-[var(--color-secondary)]">
              Inteligencia de Mercado en tu Rubro{" "}
              {rubroInsights.rubro_names.length > 0 && (
                <span className="text-[var(--color-primary)]">
                  ({rubroInsights.rubro_names.join(" · ")})
                </span>
              )}
            </h3>
            <p className="text-xs text-[var(--color-text-muted)]">
              Lo más vendido en tu rubro y lo que los vecinos buscan pero nadie ofrece todavía.
            </p>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
            <div className="rounded-xl border border-slate-200 p-3 space-y-2">
              <p className="font-bold text-[var(--color-secondary)] uppercase">
                Más vendidos en tu rubro (30d)
              </p>
              {rubroInsights.top_sold_in_rubro.length === 0 ? (
                <p className="text-slate-400">Sin ventas registradas en tu rubro aún.</p>
              ) : (
                rubroInsights.top_sold_in_rubro.map((item) => (
                  <div key={item.name} className="flex justify-between">
                    <span className="font-semibold truncate">{item.name}</span>
                    <span className="font-bold text-emerald-700">{item.count}</span>
                  </div>
                ))
              )}
            </div>
            <div className="rounded-xl border border-slate-200 p-3 space-y-2">
              <p className="font-bold text-emerald-700 uppercase">
                Más buscados y encontrados
              </p>
              {rubroInsights.top_searched_found.length === 0 ? (
                <p className="text-slate-400">Sin datos suficientes aún.</p>
              ) : (
                rubroInsights.top_searched_found.map((item) => (
                  <div key={item.name} className="flex justify-between">
                    <span className="font-semibold truncate">{item.name}</span>
                    <span className="font-bold text-slate-700">{item.count}</span>
                  </div>
                ))
              )}
            </div>
            <div className="rounded-xl border border-amber-200 bg-amber-50/40 p-3 space-y-2">
              <p className="font-bold text-[#F85B1A] uppercase">
                Oportunidades (Buscado sin oferta)
              </p>
              {rubroInsights.top_searched_unmet.length === 0 ? (
                <p className="text-slate-400">Sin demanda insatisfecha registrada.</p>
              ) : (
                rubroInsights.top_searched_unmet.map((item) => (
                  <div key={item.name} className="flex justify-between">
                    <span className="font-semibold truncate">{item.name}</span>
                    <span className="font-extrabold text-[#F85B1A]">{item.count}</span>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
