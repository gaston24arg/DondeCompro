"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  Check,
  CreditCard,
  Landmark,
  Map as MapIcon,
  Package,
  Plus,
  ShieldCheck,
  Store,
  Users,
  Wrench,
  X,
} from "lucide-react";

const AdminMerchantsMap = dynamic(() => import("@/components/AdminMerchantsMap"), {
  ssr: false,
  loading: () => (
    <div className="w-full h-[540px] rounded-2xl bg-slate-200 animate-pulse flex items-center justify-center text-sm text-slate-500">
      Cargando mapa de comercios...
    </div>
  ),
});
import ConfirmDialog from "@/components/ConfirmDialog";
import DcErrorScreen from "@/components/DcErrorScreen";
import MaintenanceTab from "@/components/admin/MaintenanceTab";
import SystemAdminTab from "@/components/admin/SystemAdminTab";
import { useToast } from "@/components/ToastProvider";
import { apiFetch, formatARS, getToken } from "@/lib/api";
import type {
  AdminConsumer,
  AdminMerchantSummary,
  Category,
  MasterProduct,
  MasterService,
  MembershipPricing,
  MembresiaItem,
  PlatformPayoutAdmin,
  Rubro,
  UserProfile,
} from "@/lib/types";

type AdminTab =
  | "merchants"
  | "map"
  | "consumers"
  | "memberships"
  | "payout"
  | "catalog"
  | "maintenance"
  | "system";

export default function AdminGlobalPage() {
  const { toastSuccess, toastError } = useToast();
  const [confirmDeactivate, setConfirmDeactivate] = useState<{
    id: string;
    name: string;
  } | null>(null);
  const [user, setUser] = useState<UserProfile | null>(null);
  const [tab, setTab] = useState<AdminTab>("merchants");

  const [merchants, setMerchants] = useState<AdminMerchantSummary[]>([]);
  const [merchantSearch, setMerchantSearch] = useState("");
  const [merchantFilter, setMerchantFilter] = useState<"ALL" | "ENABLED" | "PENDING" | "UNPAID">(
    "ALL"
  );
  const [consumers, setConsumers] = useState<AdminConsumer[]>([]);
  const [consumerSearch, setConsumerSearch] = useState("");
  const [geoQuota, setGeoQuota] = useState<{
    google_configured: boolean;
    google_monthly_limit: number;
    google_used_this_month: number;
    google_daily_limit: number;
    google_used_today: number;
    free_fallback_active: boolean;
    cache_entries: number;
    cache_total_hits: number;
  } | null>(null);
  const [demandSummary, setDemandSummary] = useState<{
    total_searches_30d: number;
    top_terms: { term: string; searches_count: number; zero_result_searches: number }[];
    unmet_terms: { term: string; searches_count: number; zero_result_searches: number }[];
  } | null>(null);
  const [memberships, setMemberships] = useState<MembresiaItem[]>([]);
  const [pricing, setPricing] = useState<MembershipPricing | null>(null);
  const [monthlyInput, setMonthlyInput] = useState("");
  const [annualInput, setAnnualInput] = useState("");

  // Configuración cuenta receptora de membresías (Admin Global)
  const [payoutCfg, setPayoutCfg] = useState<PlatformPayoutAdmin | null>(null);
  const [poHolder, setPoHolder] = useState("");
  const [poTaxId, setPoTaxId] = useState("");
  const [poBank, setPoBank] = useState("");
  const [poCbu, setPoCbu] = useState("");
  const [poAlias, setPoAlias] = useState("");
  const [poMpEmail, setPoMpEmail] = useState("");
  const [poMpPublicKey, setPoMpPublicKey] = useState("");
  const [poMpAccessToken, setPoMpAccessToken] = useState("");
  const [poSupportEmail, setPoSupportEmail] = useState("");

  const [categories, setCategories] = useState<Category[]>([]);
  const [rubros, setRubros] = useState<Rubro[]>([]);
  const [newRubroName, setNewRubroName] = useState("");
  const [products, setProducts] = useState<MasterProduct[]>([]);
  const [services, setServices] = useState<MasterService[]>([]);
  const [pendingProducts, setPendingProducts] = useState<MasterProduct[]>([]);
  const [pendingServices, setPendingServices] = useState<MasterService[]>([]);

  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  // Forms Catálogo Maestro
  const [prodName, setProdName] = useState("");
  const [prodBrand, setProdBrand] = useState("");
  const [prodCatId, setProdCatId] = useState("");
  const [prodRubroId, setProdRubroId] = useState("");
  const [prodSynonyms, setProdSynonyms] = useState("");

  const [svcName, setSvcName] = useState("");
  const [svcCatId, setSvcCatId] = useState("");
  const [svcRubroId, setSvcRubroId] = useState("");
  const [svcSynonyms, setSvcSynonyms] = useState("");

  const loadAll = useCallback(async () => {
    if (!getToken()) return;
    try {
      const profile = await apiFetch<UserProfile>("/auth/me", { merchantId: null });
      setUser(profile);
      if (profile.global_role !== "GLOBAL_ADMIN" && profile.global_role !== "DB_ADMIN") return;
      const isDbAdminOnly = profile.global_role === "DB_ADMIN";
      if (isDbAdminOnly) {
        setTab((prev) =>
          prev === "consumers" || prev === "memberships" || prev === "payout"
            ? "maintenance"
            : prev
        );
      }

      const [
        mList,
        cList,
        memList,
        priceCfg,
        payoutData,
        cats,
        rubrosList,
        prods,
        svcs,
        pendP,
        pendS,
        geoQ,
        demSum,
      ] = await Promise.all([
        isDbAdminOnly
          ? apiFetch<AdminMerchantSummary[]>("/dbadmin/merchants", { merchantId: null }).catch(
              () => []
            )
          : apiFetch<AdminMerchantSummary[]>("/admin/merchants", { merchantId: null }),
        isDbAdminOnly
          ? Promise.resolve([])
          : apiFetch<AdminConsumer[]>("/admin/consumers", { merchantId: null }),
        isDbAdminOnly
          ? Promise.resolve([])
          : apiFetch<MembresiaItem[]>("/admin/memberships", { merchantId: null }),
        isDbAdminOnly
          ? Promise.resolve(null)
          : apiFetch<MembershipPricing>("/memberships/pricing", { merchantId: null }),
        isDbAdminOnly
          ? Promise.resolve(null)
          : apiFetch<PlatformPayoutAdmin>("/admin/payout-config", { merchantId: null }),
        apiFetch<Category[]>("/catalog/categories", { merchantId: null }),
        apiFetch<Rubro[]>("/catalog/rubros", { merchantId: null }),
        apiFetch<MasterProduct[]>("/catalog/products?limit=100", { merchantId: null }),
        apiFetch<MasterService[]>("/catalog/services?limit=100", { merchantId: null }),
        isDbAdminOnly
          ? Promise.resolve([])
          : apiFetch<MasterProduct[]>("/catalog/admin/products/pending", { merchantId: null }),
        isDbAdminOnly
          ? Promise.resolve([])
          : apiFetch<MasterService[]>("/catalog/admin/services/pending", { merchantId: null }),
        apiFetch<{
          google_configured: boolean;
          google_monthly_limit: number;
          google_used_this_month: number;
          google_daily_limit: number;
          google_used_today: number;
          free_fallback_active: boolean;
          cache_entries: number;
          cache_total_hits: number;
        }>("/geo/quota-status", { merchantId: null }).catch(() => null),
        isDbAdminOnly
          ? Promise.resolve(null)
          : apiFetch<{
              total_searches_30d: number;
              top_terms: { term: string; searches_count: number; zero_result_searches: number }[];
              unmet_terms: { term: string; searches_count: number; zero_result_searches: number }[];
            }>("/geo/admin/demand-summary", { merchantId: null }).catch(() => null),
      ]);

      setMerchants(mList);
      setConsumers(cList);
      setGeoQuota(geoQ);
      setDemandSummary(demSum);
      setMemberships(memList);
      if (priceCfg) {
        setPricing(priceCfg);
        setMonthlyInput(String(Number(priceCfg.monthly_price)));
        setAnnualInput(String(Number(priceCfg.annual_price)));
      }
      if (payoutData) {
        setPayoutCfg(payoutData);
        setPoHolder(payoutData.account_holder_name || "");
        setPoTaxId(payoutData.tax_id || "");
        setPoBank(payoutData.bank_name || "");
        setPoCbu(payoutData.cbu_cvu || "");
        setPoAlias(payoutData.alias || "");
        setPoMpEmail(payoutData.mp_collector_email || "");
        setPoMpPublicKey(payoutData.mp_public_key || "");
        setPoSupportEmail(payoutData.support_email || "");
      }
      setCategories(cats);
      setRubros(rubrosList);
      setProducts(prods);
      setServices(svcs);
      setPendingProducts(pendP);
      setPendingServices(pendS);

      const firstProdCat = cats.find((c) => c.scope === "PRODUCT" || c.scope === "BOTH");
      const firstSvcCat = cats.find((c) => c.scope === "SERVICE" || c.scope === "BOTH");
      if (firstProdCat && !prodCatId) setProdCatId(firstProdCat.id);
      if (firstSvcCat && !svcCatId) setSvcCatId(firstSvcCat.id);
      if (rubrosList.length > 0 && !prodRubroId) setProdRubroId(rubrosList[0].id);
      if (rubrosList.length > 0 && !svcRubroId) setSvcRubroId(rubrosList[0].id);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Error al cargar el panel.");
    }
  }, [prodCatId, svcCatId, prodRubroId, svcRubroId]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleMerchantAction = async (
    merchantId: string,
    payload: { activo?: boolean; en_funcionamiento?: boolean; approval_status?: string },
    successText: string
  ) => {
    setErr(null);
    try {
      await apiFetch(`/admin/merchants/${merchantId}/status`, {
        method: "PATCH",
        merchantId: null,
        body: JSON.stringify(payload),
      });
      setMsg(successText);
      toastSuccess(successText);
      await loadAll();
    } catch (e) {
      const m = e instanceof Error ? e.message : "Error actualizando comercio.";
      setErr(m);
      toastError(m);
    }
  };

  const handleAdminRecordPayment = async (
    merchantId: string,
    cycle: "MONTHLY" | "ANNUAL"
  ) => {
    setErr(null);
    try {
      await apiFetch("/admin/memberships/record-payment", {
        method: "POST",
        merchantId: null,
        body: JSON.stringify({ merchant_id: merchantId, billing_cycle: cycle }),
      });
      const text = `Pago de membresía ${cycle === "ANNUAL" ? "Anual" : "Mensual"} registrado. EnFuncionamiento = Sí.`;
      setMsg(text);
      toastSuccess(text);
      await loadAll();
    } catch (e) {
      const m = e instanceof Error ? e.message : "No se pudo registrar el pago.";
      setErr(m);
      toastError(m);
    }
  };

  const handleUpdatePricing = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    try {
      await apiFetch("/admin/memberships/pricing", {
        method: "PUT",
        merchantId: null,
        body: JSON.stringify({
          monthly_price: monthlyInput,
          annual_price: annualInput,
          currency: "ARS",
        }),
      });
      setMsg("Montos de membresía mensual y anual actualizados correctamente.");
      await loadAll();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "No se pudieron actualizar las tarifas.");
    }
  };

  const handleSavePayoutConfig = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    try {
      await apiFetch("/admin/payout-config", {
        method: "PUT",
        merchantId: null,
        body: JSON.stringify({
          account_holder_name: poHolder,
          tax_id: poTaxId || null,
          bank_name: poBank || null,
          cbu_cvu: poCbu || null,
          alias: poAlias || null,
          mp_collector_email: poMpEmail || null,
          mp_public_key: poMpPublicKey || null,
          mp_access_token: poMpAccessToken || null,
          support_email: poSupportEmail || null,
        }),
      });
      setPoMpAccessToken("");
      setMsg("Datos de la cuenta receptora de membresías guardados correctamente.");
      await loadAll();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "No se pudo guardar la configuración de cobro.");
    }
  };

  const handleCreateRubro = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newRubroName.trim()) return;
    setErr(null);
    try {
      await apiFetch("/catalog/admin/rubros", {
        method: "POST",
        merchantId: null,
        body: JSON.stringify({ name: newRubroName.trim() }),
      });
      setNewRubroName("");
      setMsg("Rubro agregado correctamente.");
      await loadAll();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Error creando rubro.");
    }
  };

  const handleCreateProduct = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    try {
      await apiFetch("/catalog/admin/products", {
        method: "POST",
        merchantId: null,
        body: JSON.stringify({
          category_id: prodCatId,
          rubro_id: prodRubroId || null,
          name: prodName,
          brand: prodBrand || null,
          synonyms: prodSynonyms
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
        }),
      });
      setProdName("");
      setProdBrand("");
      setProdSynonyms("");
      setMsg("Producto agregado al Catálogo Maestro General.");
      await loadAll();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Error creando producto.");
    }
  };

  const handleCreateService = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    try {
      await apiFetch("/catalog/admin/services", {
        method: "POST",
        merchantId: null,
        body: JSON.stringify({
          category_id: svcCatId,
          rubro_id: svcRubroId || null,
          name: svcName,
          is_home_service_eligible: true,
          synonyms: svcSynonyms
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
        }),
      });
      setSvcName("");
      setSvcSynonyms("");
      setMsg("Servicio agregado al Catálogo Maestro General.");
      await loadAll();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Error creando servicio.");
    }
  };

  const approveProduct = async (id: string) => {
    await apiFetch(`/catalog/admin/products/${id}/approve`, { method: "POST", merchantId: null });
    setMsg("Producto sugerido aprobado.");
    await loadAll();
  };

  const approveService = async (id: string) => {
    await apiFetch(`/catalog/admin/services/${id}/approve`, { method: "POST", merchantId: null });
    setMsg("Servicio sugerido aprobado.");
    await loadAll();
  };

  if (!user || (user.global_role !== "GLOBAL_ADMIN" && user.global_role !== "DB_ADMIN")) {
    return (
      <DcErrorScreen
        code="403"
        title="Acceso restringido — Panel de Administración"
        explanation="Se requiere iniciar sesión con una cuenta GLOBAL_ADMIN o DB_ADMIN para acceder a la administración de DondeCompro."
      />
    );
  }

  const isDbAdminOnly = user.global_role === "DB_ADMIN";
  const pendingMerchantsCount = merchants.filter((m) => m.approval_status === "PENDING_APPROVAL").length;

  return (
    <div className="max-w-7xl w-full mx-auto px-4 py-6 space-y-6">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold text-[var(--color-secondary)]">
            {isDbAdminOnly ? "Panel DBAdmin (Base de Datos y Catálogo)" : "Panel de Administración Global"}
          </h1>
          <p className="text-sm text-[var(--color-text-muted)]">
            {isDbAdminOnly
              ? "Gestión integral de comercios, artículos, marcas y rubros (sin acceso a pagos, MP ni tarjetas)."
              : "Gestión de comercios, aprobaciones, usuarios consumidores, membresías y catálogo maestro."}
          </p>
        </div>

        {/* Pestañas Admin */}
        <div className="flex flex-wrap gap-1.5 bg-white border border-slate-200 p-1 rounded-xl shadow-2xs">
          {(
            [
              {
                id: "merchants",
                label: `Comercios (${merchants.length})`,
                badge: pendingMerchantsCount,
                icon: Store,
              },
              {
                id: "map",
                label: "Ver Mapa",
                badge: 0,
                icon: MapIcon,
              },
              ...(isDbAdminOnly
                ? []
                : [
                    {
                      id: "consumers",
                      label: `Consumidores (${consumers.length})`,
                      badge: 0,
                      icon: Users,
                    },
                    {
                      id: "memberships",
                      label: `Membresías (${memberships.length})`,
                      badge: 0,
                      icon: CreditCard,
                    },
                    {
                      id: "payout" as const,
                      label: "Cuenta de Cobro",
                      badge: 0,
                      icon: Landmark,
                    },
                  ]),
              { id: "catalog" as const, label: "Catálogos Maestros", badge: pendingProducts.length + pendingServices.length, icon: Package },
              { id: "maintenance" as const, label: "Mantenimiento", badge: 0, icon: Wrench },
              ...(isDbAdminOnly
                ? []
                : [
                    {
                      id: "system" as const,
                      label: "Sistema, Usuarios y Backup",
                      badge: 0,
                      icon: ShieldCheck,
                    },
                  ]),
            ]
          ).map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setTab(item.id as AdminTab)}
                className={`inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-bold transition-colors cursor-pointer ${
                  tab === item.id
                    ? "bg-[var(--color-secondary)] text-white"
                    : "text-slate-600 hover:bg-slate-100"
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                <span>{item.label}</span>
                {item.badge > 0 && (
                  <span className="px-1.5 py-0.5 rounded-full text-[10px] bg-[var(--color-primary)] text-white">
                    {item.badge}
                  </span>
                )}
              </button>
            );
          })}
        </div>
      </div>

      {/* KPIs Globales + Monitor de Caché y Cuota Geo */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-4 shadow-xs">
          <p className="text-[11px] font-bold uppercase text-slate-500">Comercios Habilitados</p>
          <p className="text-2xl font-extrabold text-[var(--color-secondary)] mt-1">
            {
              merchants.filter(
                (m) => m.activo && m.en_funcionamiento && m.approval_status === "APPROVED"
              ).length
            }{" "}
            <span className="text-xs font-semibold text-slate-400">/ {merchants.length}</span>
          </p>
          <p className="text-[11px] text-[var(--color-primary)] font-semibold mt-0.5">
            {pendingMerchantsCount} pendientes de aprobación
          </p>
        </div>

        <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-4 shadow-xs">
          <p className="text-[11px] font-bold uppercase text-slate-500">Consumidores</p>
          <p className="text-2xl font-extrabold text-[var(--color-secondary)] mt-1">
            {consumers.length}
          </p>
          <p className="text-[11px] text-emerald-700 font-semibold mt-0.5">
            {consumers.filter((c) => c.email_verified).length} con correo validado
          </p>
        </div>

        <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-4 shadow-xs">
          <p className="text-[11px] font-bold uppercase text-slate-500">Recaudado Membresías</p>
          <p className="text-2xl font-extrabold text-emerald-700 mt-1">
            {formatARS(
              memberships
                .filter((m) => m.status === "PAID" || m.status === "EXPIRED")
                .reduce((acc, m) => acc + Number(m.amount || 0), 0)
            )}
          </p>
          <p className="text-[11px] text-slate-500 mt-0.5">
            {memberships.length} registros históricos
          </p>
        </div>

        <div className="bg-[var(--color-secondary)] text-white rounded-2xl p-4 shadow-xs">
          <p className="text-[11px] font-bold uppercase text-[var(--color-accent)]">
            Caché Mapas y Cuota Geo
          </p>
          <p className="text-2xl font-extrabold mt-1">
            {geoQuota?.cache_total_hits ?? 0}{" "}
            <span className="text-xs font-normal text-blue-200">ahorros caché</span>
          </p>
          <p className="text-[11px] text-blue-200 mt-0.5">
            {geoQuota?.google_configured
              ? `Google: ${geoQuota.google_used_this_month}/${geoQuota.google_monthly_limit} mes`
              : `Modo Gratuito activo (${geoQuota?.cache_entries ?? 0} dirs en caché)`}
          </p>
        </div>
      </div>

      {/* Radar Global de Demanda de Vecinos (30 días) */}
      {demandSummary && demandSummary.top_terms.length > 0 && (
        <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-4 shadow-xs space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-extrabold text-xs uppercase text-[var(--color-secondary)]">
              Radar de Demanda de Vecinos (Últimos 30 días · {demandSummary.total_searches_30d}{" "}
              búsquedas)
            </h3>
            {demandSummary.unmet_terms.length > 0 && (
              <span className="px-2.5 py-0.5 rounded-full bg-orange-100 text-[var(--color-primary)] text-[11px] font-bold">
                {demandSummary.unmet_terms.length} términos con demanda sin cobertura
              </span>
            )}
          </div>
          <div className="flex flex-wrap gap-1.5">
            {demandSummary.top_terms.map((t) => (
              <span
                key={t.term}
                className={`px-2.5 py-1 rounded-lg text-[11px] font-bold border ${
                  t.zero_result_searches > 0
                    ? "bg-orange-50 text-[var(--color-primary)] border-orange-200"
                    : "bg-slate-50 text-slate-700 border-slate-200"
                }`}
              >
                {t.term} ({t.searches_count})
                {t.zero_result_searches > 0 ? ` · ${t.zero_result_searches} sin resultado` : ""}
              </span>
            ))}
          </div>
        </div>
      )}

      {msg && (
        <div className="bg-emerald-50 border border-emerald-200 text-emerald-800 text-sm px-4 py-2.5 rounded-xl">
          {msg}
        </div>
      )}
      {err && (
        <div className="bg-red-50 border border-red-200 text-red-700 text-sm px-4 py-2.5 rounded-xl">
          {err}
        </div>
      )}

      {/* TAB 1: COMERCIOS (Aprobaciones, Activo, EnFuncionamiento y Registro de Pago) */}
      {tab === "merchants" && (
        <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-5 shadow-xs space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="font-extrabold text-base text-[var(--color-secondary)]">
                Comercios registrados ({merchants.length})
              </h2>
              <p className="text-xs text-[var(--color-text-muted)]">
                Un comercio solo aparece en la App del Consumidor si está <strong>Aprobado</strong>,{" "}
                <strong>Activo = Sí</strong> y <strong>EnFuncionamiento = Sí</strong>.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <input
                type="text"
                value={merchantSearch}
                onChange={(e) => setMerchantSearch(e.target.value)}
                placeholder="Buscar comercio, dueño o ciudad..."
                className="rounded-xl border border-slate-300 px-3 py-1.5 text-xs w-56"
              />
              <select
                value={merchantFilter}
                onChange={(e) =>
                  setMerchantFilter(e.target.value as "ALL" | "ENABLED" | "PENDING" | "UNPAID")
                }
                className="rounded-xl border border-slate-300 px-2.5 py-1.5 text-xs font-semibold"
              >
                <option value="ALL">Todos</option>
                <option value="ENABLED">Habilitados</option>
                <option value="PENDING">Pendientes de aprobación</option>
                <option value="UNPAID">Sin membresía paga</option>
              </select>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 text-[var(--color-text-muted)] uppercase">
                <tr>
                  <th className="p-2.5">Comercio / Dueño</th>
                  <th className="p-2.5">Ubicación</th>
                  <th className="p-2.5">Aprobación</th>
                  <th className="p-2.5">Activo</th>
                  <th className="p-2.5">EnFuncionamiento (Membresía)</th>
                  <th className="p-2.5">Acciones</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {merchants
                  .filter((m) => {
                    const q = merchantSearch.trim().toLowerCase();
                    if (
                      q &&
                      !m.business_name.toLowerCase().includes(q) &&
                      !(m.owner_name || "").toLowerCase().includes(q) &&
                      !(m.owner_email || "").toLowerCase().includes(q) &&
                      !m.city.toLowerCase().includes(q)
                    ) {
                      return false;
                    }
                    if (merchantFilter === "ENABLED") {
                      return m.activo && m.en_funcionamiento && m.approval_status === "APPROVED";
                    }
                    if (merchantFilter === "PENDING") {
                      return m.approval_status === "PENDING_APPROVAL";
                    }
                    if (merchantFilter === "UNPAID") {
                      return !m.en_funcionamiento;
                    }
                    return true;
                  })
                  .map((m) => (
                  <tr key={m.id} className="hover:bg-slate-50/70">
                    <td className="p-2.5">
                      <p className="font-bold text-slate-900">{m.business_name}</p>
                      <p className="text-[11px] text-slate-500">
                        {m.owner_name || "—"} ({m.owner_email || "—"})
                      </p>
                    </td>
                    <td className="p-2.5">
                      <p>{m.address_text}</p>
                      <p className="text-[11px] text-slate-500">
                        {m.city}, {m.province}
                      </p>
                    </td>
                    <td className="p-2.5">
                      <span
                        className={`px-2 py-0.5 rounded-full font-bold text-[10px] ${
                          m.approval_status === "APPROVED"
                            ? "bg-emerald-100 text-emerald-700"
                            : m.approval_status === "REJECTED"
                              ? "bg-red-100 text-red-700"
                              : "bg-amber-100 text-amber-800"
                        }`}
                      >
                        {m.approval_status}
                      </span>
                    </td>
                    <td className="p-2.5">
                      <button
                        type="button"
                        onClick={() => {
                          if (m.activo) {
                            setConfirmDeactivate({ id: m.id, name: m.business_name });
                          } else {
                            handleMerchantAction(
                              m.id,
                              { activo: true },
                              `Comercio ${m.business_name}: Activo = Sí.`
                            );
                          }
                        }}
                        className={`px-2.5 py-1 rounded-lg font-bold text-[11px] cursor-pointer ${
                          m.activo
                            ? "bg-emerald-100 text-emerald-800 hover:bg-emerald-200"
                            : "bg-slate-200 text-slate-600 hover:bg-slate-300"
                        }`}
                      >
                        {m.activo ? "Sí (Activo)" : "No (Baja)"}
                      </button>
                    </td>
                    <td className="p-2.5">
                      <button
                        type="button"
                        onClick={() =>
                          handleMerchantAction(
                            m.id,
                            { en_funcionamiento: !m.en_funcionamiento },
                            `Comercio ${m.business_name}: EnFuncionamiento = ${
                              !m.en_funcionamiento ? "Sí" : "No"
                            }.`
                          )
                        }
                        className={`px-2.5 py-1 rounded-lg font-bold text-[11px] cursor-pointer ${
                          m.en_funcionamiento
                            ? "bg-blue-100 text-[var(--color-secondary)] hover:bg-blue-200"
                            : "bg-orange-100 text-[var(--color-primary)] hover:bg-orange-200"
                        }`}
                      >
                        {m.en_funcionamiento ? "Sí (Al día)" : "No (Impaga)"}
                      </button>
                    </td>
                    <td className="p-2.5">
                      <div className="flex flex-wrap gap-1">
                        {m.approval_status !== "APPROVED" && (
                          <button
                            type="button"
                            onClick={() =>
                              handleMerchantAction(
                                m.id,
                                { approval_status: "APPROVED" },
                                `Comercio "${m.business_name}" aprobado.`
                              )
                            }
                            className="inline-flex items-center gap-1 px-2 py-1 rounded-lg font-bold bg-emerald-600 text-white cursor-pointer"
                          >
                            <Check className="w-3 h-3" /> Aprobar
                          </button>
                        )}
                        {m.approval_status === "PENDING_APPROVAL" && (
                          <button
                            type="button"
                            onClick={() =>
                              handleMerchantAction(
                                m.id,
                                { approval_status: "REJECTED" },
                                `Comercio "${m.business_name}" rechazado.`
                              )
                            }
                            className="inline-flex items-center gap-1 px-2 py-1 rounded-lg font-bold bg-red-600 text-white cursor-pointer"
                          >
                            <X className="w-3 h-3" /> Rechazar
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => handleAdminRecordPayment(m.id, "MONTHLY")}
                          className="px-2 py-1 rounded-lg font-bold bg-[var(--color-primary)] text-white cursor-pointer"
                        >
                          + Pago Mes
                        </button>
                        <button
                          type="button"
                          onClick={() => handleAdminRecordPayment(m.id, "ANNUAL")}
                          className="px-2 py-1 rounded-lg font-bold bg-[var(--color-secondary)] text-white cursor-pointer"
                        >
                          + Pago Año
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* TAB MAPA: TODOS LOS LOCALES REGISTRADOS (Color = Habilitados, Grises = Sin membresía) */}
      {tab === "map" && (
        <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-5 shadow-xs space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="font-extrabold text-base text-[var(--color-secondary)]">
                Mapa Global de Comercios Registrados ({merchants.length})
              </h2>
              <p className="text-xs text-[var(--color-text-muted)]">
                Visualizá de un vistazo los comercios habilitados a color y los que aún no abonaron
                su membresía en escala de grises.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-3 text-xs font-semibold">
              <span className="inline-flex items-center gap-1.5">
                <span className="w-3.5 h-3.5 rounded-full bg-[var(--color-primary)] inline-block border border-white shadow-xs" />
                Habilitados a color (
                {
                  merchants.filter(
                    (m) => m.activo && m.en_funcionamiento && m.approval_status === "APPROVED"
                  ).length
                }
                )
              </span>
              <span className="inline-flex items-center gap-1.5 text-slate-500">
                <span className="w-3.5 h-3.5 rounded-full bg-slate-500 inline-block border border-slate-300 grayscale" />
                Sin membresía / No habilitados (
                {
                  merchants.filter(
                    (m) => !(m.activo && m.en_funcionamiento && m.approval_status === "APPROVED")
                  ).length
                }
                )
              </span>
            </div>
          </div>

          <AdminMerchantsMap merchants={merchants} />
        </div>
      )}

      {/* TAB 2: USUARIOS CONSUMIDORES */}
      {tab === "consumers" && (
        <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-5 shadow-xs space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-extrabold text-base text-[var(--color-secondary)]">
              Usuarios Consumidores ({consumers.length})
            </h2>
            <input
              type="text"
              value={consumerSearch}
              onChange={(e) => setConsumerSearch(e.target.value)}
              placeholder="Buscar consumidor por nombre o email..."
              className="rounded-xl border border-slate-300 px-3 py-1.5 text-xs w-64"
            />
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 text-[var(--color-text-muted)] uppercase">
                <tr>
                  <th className="p-2.5">Nombre</th>
                  <th className="p-2.5">Correo</th>
                  <th className="p-2.5">Proveedor</th>
                  <th className="p-2.5">Correo Validado</th>
                  <th className="p-2.5">Alta</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {consumers
                  .filter((c) => {
                    const q = consumerSearch.trim().toLowerCase();
                    if (!q) return true;
                    return (
                      c.full_name.toLowerCase().includes(q) || c.email.toLowerCase().includes(q)
                    );
                  })
                  .map((c) => (
                  <tr key={c.id}>
                    <td className="p-2.5 font-bold">{c.full_name}</td>
                    <td className="p-2.5">{c.email}</td>
                    <td className="p-2.5">
                      <span className="px-2 py-0.5 rounded-full bg-slate-100 font-bold text-[10px]">
                        {c.auth_provider}
                      </span>
                    </td>
                    <td className="p-2.5">
                      <span
                        className={`px-2 py-0.5 rounded-full font-bold text-[10px] ${
                          c.email_verified
                            ? "bg-emerald-100 text-emerald-700"
                            : "bg-amber-100 text-amber-800"
                        }`}
                      >
                        {c.email_verified ? "Validado" : "Pendiente"}
                      </span>
                    </td>
                    <td className="p-2.5 text-slate-500">
                      {new Date(c.created_at).toLocaleDateString("es-AR")}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* TAB 3: MEMBRESÍAS Y TARIFAS */}
      {tab === "memberships" && (
        <div className="space-y-5">
          <form
            onSubmit={handleUpdatePricing}
            className="bg-[var(--color-surface)] border-2 border-[var(--color-secondary)]/20 rounded-2xl p-5 shadow-xs space-y-4"
          >
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="font-extrabold text-base text-[var(--color-secondary)]">
                  Configurar Monto de Membresía (Mensual y Anual)
                </h2>
                <p className="text-xs text-[var(--color-text-muted)]">
                  Estos valores se muestran automáticamente a todos los comercios al abonar su
                  membresía.
                </p>
              </div>
              <button
                type="button"
                onClick={async () => {
                  try {
                    const res = await apiFetch<{
                      expired_memberships: number;
                      deactivated_merchants: number;
                    }>("/admin/memberships/expire-overdue", {
                      method: "POST",
                      merchantId: null,
                    });
                    const text = `Barrido completado: ${res.expired_memberships} membresías vencidas, ${res.deactivated_merchants} comercios pausados.`;
                    setMsg(text);
                    toastSuccess(text);
                    await loadAll();
                  } catch (e) {
                    const m = e instanceof Error ? e.message : "Error verificando vencimientos.";
                    setErr(m);
                    toastError(m);
                  }
                }}
                className="px-3.5 py-2 rounded-xl text-xs font-bold bg-amber-100 hover:bg-amber-200 text-amber-900 cursor-pointer shrink-0"
              >
                Verificar vencimientos ahora
              </button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 items-end">
              <div>
                <label className="block text-xs font-bold mb-1">Monto Mensual (ARS)</label>
                <input
                  type="number"
                  required
                  min={1}
                  value={monthlyInput}
                  onChange={(e) => setMonthlyInput(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm font-bold"
                />
              </div>
              <div>
                <label className="block text-xs font-bold mb-1">Monto Anual (ARS)</label>
                <input
                  type="number"
                  required
                  min={1}
                  value={annualInput}
                  onChange={(e) => setAnnualInput(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm font-bold"
                />
              </div>
              <button
                type="submit"
                className="py-2.5 px-4 rounded-xl text-xs font-bold bg-[var(--color-primary)] hover:bg-[var(--color-primary-hover)] text-white cursor-pointer"
              >
                Guardar tarifas ({pricing ? formatARS(pricing.monthly_price) : "..."})
              </button>
            </div>
          </form>

          <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-5 shadow-xs space-y-3">
            <h3 className="font-bold text-sm">
              Historial de Pagos de Membresías ({memberships.length})
            </h3>
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="bg-slate-50 text-[var(--color-text-muted)] uppercase">
                  <tr>
                    <th className="p-2.5">Comercio</th>
                    <th className="p-2.5">Ciclo</th>
                    <th className="p-2.5">Monto</th>
                    <th className="p-2.5">Método</th>
                    <th className="p-2.5">Vigencia</th>
                    <th className="p-2.5">Estado</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {memberships.map((mem) => (
                    <tr key={mem.id}>
                      <td className="p-2.5 font-bold">{mem.merchant_name || mem.merchant_id}</td>
                      <td className="p-2.5">
                        {mem.billing_cycle === "ANNUAL" ? "Anual" : "Mensual"}
                      </td>
                      <td className="p-2.5 font-bold text-[var(--color-secondary)]">
                        {formatARS(mem.amount)}
                      </td>
                      <td className="p-2.5">{mem.payment_method}</td>
                      <td className="p-2.5 text-slate-500">
                        {new Date(mem.period_start).toLocaleDateString("es-AR")} →{" "}
                        {new Date(mem.period_end).toLocaleDateString("es-AR")}
                      </td>
                      <td className="p-2.5">
                        <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-700 font-bold text-[10px]">
                          {mem.status}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* TAB CONFIGURACIÓN CUENTA RECEPTORA DE MEMBRESÍAS (ADMIN GLOBAL) */}
      {tab === "payout" && (
        <form
          onSubmit={handleSavePayoutConfig}
          className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-6 shadow-xs space-y-5"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="font-extrabold text-base text-[var(--color-secondary)]">
                Configuración de Cuenta Receptora de Membresías
              </h2>
              <p className="text-xs text-[var(--color-text-muted)]">
                Definí aquí los datos bancarios y de Mercado Pago donde se acreditan y depositan
                las membresías mensuales y anuales de los comercios.
              </p>
            </div>
            {payoutCfg?.has_mp_access_token && (
              <span className="px-3 py-1 rounded-full bg-emerald-100 text-emerald-800 text-xs font-bold">
                Access Token MP cifrado guardado
              </span>
            )}
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-bold mb-1">Titular / Razón Social *</label>
              <input
                required
                value={poHolder}
                onChange={(e) => setPoHolder(e.target.value)}
                placeholder="Ej: DondeCompro SAS"
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-bold mb-1">CUIT / CUIL</label>
              <input
                value={poTaxId}
                onChange={(e) => setPoTaxId(e.target.value)}
                placeholder="Ej: 30-71234567-9"
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-bold mb-1">Banco o Billetera</label>
              <input
                value={poBank}
                onChange={(e) => setPoBank(e.target.value)}
                placeholder="Ej: Banco Provincia del Neuquén / Mercado Pago"
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-bold mb-1">Alias de depósito</label>
              <input
                value={poAlias}
                onChange={(e) => setPoAlias(e.target.value)}
                placeholder="Ej: DONDECOMPRO.NQN"
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm font-semibold"
              />
            </div>
            <div>
              <label className="block text-xs font-bold mb-1">CBU / CVU (22 dígitos)</label>
              <input
                value={poCbu}
                onChange={(e) => setPoCbu(e.target.value)}
                placeholder="00000031000..."
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm font-mono"
              />
            </div>
            <div>
              <label className="block text-xs font-bold mb-1">
                Email de Cuenta Mercado Pago Receptora
              </label>
              <input
                type="email"
                value={poMpEmail}
                onChange={(e) => setPoMpEmail(e.target.value)}
                placeholder="pagos@dondecompro.app"
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-bold mb-1">
                Mercado Pago Public Key (Débito automático)
              </label>
              <input
                value={poMpPublicKey}
                onChange={(e) => setPoMpPublicKey(e.target.value)}
                placeholder="APP_USR-..."
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs font-mono"
              />
            </div>
            <div>
              <label className="block text-xs font-bold mb-1">
                Mercado Pago Access Token (se cifra en BD)
              </label>
              <input
                type="password"
                value={poMpAccessToken}
                onChange={(e) => setPoMpAccessToken(e.target.value)}
                placeholder={
                  payoutCfg?.has_mp_access_token
                    ? "•••••••• (dejar vacío para mantener el actual)"
                    : "APP_USR-..."
                }
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs font-mono"
              />
            </div>
            <div className="md:col-span-2">
              <label className="block text-xs font-bold mb-1">
                Correo para comprobantes / soporte de membresías
              </label>
              <input
                type="email"
                value={poSupportEmail}
                onChange={(e) => setPoSupportEmail(e.target.value)}
                placeholder="soporte@dondecompro.app"
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>

          <button
            type="submit"
            className="px-6 py-2.5 rounded-xl text-xs font-bold bg-[var(--color-primary)] hover:bg-[var(--color-primary-hover)] text-white shadow-xs cursor-pointer"
          >
            Guardar Cuenta de Cobro de Membresías
          </button>
        </form>
      )}

      {/* TAB 4: CATÁLOGOS MAESTROS */}
      {tab === "catalog" && (
        <div className="space-y-5">
          {/* Gestión de Rubros */}
          <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-4 shadow-xs space-y-3">
            <form onSubmit={handleCreateRubro} className="flex flex-wrap items-center gap-2">
              <span className="font-extrabold text-sm text-[var(--color-secondary)] mr-2">
                Rubros ({rubros.length})
              </span>
              <input
                required
                value={newRubroName}
                onChange={(e) => setNewRubroName(e.target.value)}
                placeholder="Nuevo rubro (ej: Librería y Papelería)"
                className="flex-1 min-w-[200px] rounded-xl border border-slate-300 px-3 py-1.5 text-xs"
              />
              <button
                type="submit"
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl text-xs font-bold bg-[var(--color-secondary)] text-white cursor-pointer"
              >
                <Plus className="w-3.5 h-3.5" /> Agregar Rubro
              </button>
            </form>
            <div className="flex flex-wrap gap-1.5">
              {rubros.map((r) => (
                <span
                  key={r.id}
                  className="px-2.5 py-1 rounded-full bg-slate-100 text-slate-700 text-[11px] font-semibold"
                >
                  {r.name}
                </span>
              ))}
            </div>
          </div>
          {(pendingProducts.length > 0 || pendingServices.length > 0) && (
            <div className="bg-amber-50 border border-amber-300 rounded-2xl p-4 space-y-2">
              <h2 className="font-bold text-sm text-amber-900">
                Sugerencias pendientes ({pendingProducts.length + pendingServices.length})
              </h2>
              {pendingProducts.map((p) => (
                <div
                  key={p.id}
                  className="flex items-center justify-between bg-white px-3 py-2 rounded-xl text-xs"
                >
                  <span>
                    <strong>[Producto]</strong> {p.name}
                  </span>
                  <button
                    onClick={() => approveProduct(p.id)}
                    className="inline-flex items-center gap-1 px-3 py-1 rounded-lg font-bold bg-emerald-600 text-white cursor-pointer"
                  >
                    <Check className="w-3.5 h-3.5" /> Aprobar
                  </button>
                </div>
              ))}
              {pendingServices.map((s) => (
                <div
                  key={s.id}
                  className="flex items-center justify-between bg-white px-3 py-2 rounded-xl text-xs"
                >
                  <span>
                    <strong>[Servicio]</strong> {s.name}
                  </span>
                  <button
                    onClick={() => approveService(s.id)}
                    className="inline-flex items-center gap-1 px-3 py-1 rounded-lg font-bold bg-emerald-600 text-white cursor-pointer"
                  >
                    <Check className="w-3.5 h-3.5" /> Aprobar
                  </button>
                </div>
              ))}
            </div>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-5 space-y-4 shadow-xs">
              <h2 className="font-extrabold text-base text-[var(--color-primary)]">
                Tabla General de Productos ({products.length})
              </h2>
              <form onSubmit={handleCreateProduct} className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                <input
                  required
                  value={prodName}
                  onChange={(e) => setProdName(e.target.value)}
                  placeholder="Nombre del producto"
                  className="rounded-xl border border-slate-300 px-3 py-2 text-xs"
                />
                <input
                  value={prodBrand}
                  onChange={(e) => setProdBrand(e.target.value)}
                  placeholder="Marca (opcional)"
                  className="rounded-xl border border-slate-300 px-3 py-2 text-xs"
                />
                <select
                  value={prodCatId}
                  onChange={(e) => setProdCatId(e.target.value)}
                  className="rounded-xl border border-slate-300 px-3 py-2 text-xs"
                >
                  {categories
                    .filter((c) => c.scope === "PRODUCT" || c.scope === "BOTH")
                    .map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                </select>
                <select
                  required
                  value={prodRubroId}
                  onChange={(e) => setProdRubroId(e.target.value)}
                  className="rounded-xl border border-slate-300 px-3 py-2 text-xs font-semibold"
                >
                  {rubros.map((r) => (
                    <option key={r.id} value={r.id}>
                      Rubro: {r.name}
                    </option>
                  ))}
                </select>
                <input
                  value={prodSynonyms}
                  onChange={(e) => setProdSynonyms(e.target.value)}
                  placeholder="Sinónimos (separados por coma)"
                  className="sm:col-span-2 rounded-xl border border-slate-300 px-3 py-2 text-xs"
                />
                <button
                  type="submit"
                  className="sm:col-span-2 inline-flex items-center justify-center gap-1.5 py-2 rounded-xl text-xs font-bold bg-[var(--color-primary)] hover:bg-[var(--color-primary-hover)] text-white cursor-pointer"
                >
                  <Plus className="w-4 h-4" /> Agregar Producto Maestro
                </button>
              </form>
              <div className="divide-y divide-slate-100 max-h-80 overflow-y-auto">
                {products.map((p) => (
                  <div key={p.id} className="py-2 flex items-center justify-between text-xs">
                    <div>
                      <p className="font-semibold">
                        {p.name}{" "}
                        {p.rubro_name && (
                          <span className="ml-1 px-1.5 py-0.5 rounded bg-orange-50 text-[var(--color-primary)] text-[10px] font-bold">
                            {p.rubro_name}
                          </span>
                        )}
                      </p>
                      <p className="text-[var(--color-text-muted)]">
                        {p.brand || "Sin marca"} · Sinónimos: {p.synonyms.join(", ") || "—"}
                      </p>
                    </div>
                    <span className="px-2 py-0.5 rounded-full bg-slate-100 font-semibold">
                      {p.unit_measure}
                    </span>
                  </div>
                ))}
              </div>
            </div>

            <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-5 space-y-4 shadow-xs">
              <h2 className="font-extrabold text-base text-[var(--color-secondary)]">
                Tabla General de Servicios ({services.length})
              </h2>
              <form onSubmit={handleCreateService} className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                <input
                  required
                  value={svcName}
                  onChange={(e) => setSvcName(e.target.value)}
                  placeholder="Nombre del servicio"
                  className="rounded-xl border border-slate-300 px-3 py-2 text-xs"
                />
                <select
                  value={svcCatId}
                  onChange={(e) => setSvcCatId(e.target.value)}
                  className="rounded-xl border border-slate-300 px-3 py-2 text-xs"
                >
                  {categories
                    .filter((c) => c.scope === "SERVICE" || c.scope === "BOTH")
                    .map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                </select>
                <select
                  required
                  value={svcRubroId}
                  onChange={(e) => setSvcRubroId(e.target.value)}
                  className="sm:col-span-2 rounded-xl border border-slate-300 px-3 py-2 text-xs font-semibold"
                >
                  {rubros.map((r) => (
                    <option key={r.id} value={r.id}>
                      Rubro: {r.name}
                    </option>
                  ))}
                </select>
                <input
                  value={svcSynonyms}
                  onChange={(e) => setSvcSynonyms(e.target.value)}
                  placeholder="Sinónimos (separados por coma)"
                  className="sm:col-span-2 rounded-xl border border-slate-300 px-3 py-2 text-xs"
                />
                <button
                  type="submit"
                  className="sm:col-span-2 inline-flex items-center justify-center gap-1.5 py-2 rounded-xl text-xs font-bold bg-[var(--color-secondary)] hover:bg-[var(--color-secondary-dark)] text-white cursor-pointer"
                >
                  <Plus className="w-4 h-4" /> Agregar Servicio Maestro
                </button>
              </form>
              <div className="divide-y divide-slate-100 max-h-80 overflow-y-auto">
                {services.map((s) => (
                  <div key={s.id} className="py-2 flex items-center justify-between text-xs">
                    <div>
                      <p className="font-semibold">
                        {s.name}{" "}
                        {s.rubro_name && (
                          <span className="ml-1 px-1.5 py-0.5 rounded bg-blue-50 text-[var(--color-secondary)] text-[10px] font-bold">
                            {s.rubro_name}
                          </span>
                        )}
                      </p>
                      <p className="text-[var(--color-text-muted)]">
                        Sinónimos: {s.synonyms.join(", ") || "—"}
                      </p>
                    </div>
                    <span className="px-2 py-0.5 rounded-full bg-blue-50 text-[var(--color-secondary)] font-semibold">
                      {s.billing_unit}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* ===================== TAB 7: MANTENIMIENTO (ARTÍCULOS, MARCAS, RUBROS Y SUBRUBROS) ===================== */}
      {tab === "maintenance" && <MaintenanceTab />}

      {/* ===================== TAB 8: SISTEMA VITAL, LOGO DC, USUARIOS CLIENTES/COMERCIO, HISTORIAL Y BACKUP ===================== */}
      {tab === "system" && !isDbAdminOnly && <SystemAdminTab />}

      <ConfirmDialog
        open={Boolean(confirmDeactivate)}
        title="Dar de baja comercio"
        description={`¿Seguro que querés marcar a "${confirmDeactivate?.name || ""}" como Activo = No (Baja)? Dejará de mostrarse en la app del consumidor y sus usuarios no podrán operar.`}
        confirmLabel="Sí, dar de baja"
        onConfirm={() => {
          if (confirmDeactivate) {
            const target = confirmDeactivate;
            setConfirmDeactivate(null);
            void handleMerchantAction(
              target.id,
              { activo: false },
              `Comercio ${target.name}: Activo = No.`
            );
          }
        }}
        onCancel={() => setConfirmDeactivate(null)}
      />
    </div>
  );
}
