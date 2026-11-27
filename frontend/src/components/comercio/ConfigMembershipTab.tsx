"use client";

import { useEffect, useState } from "react";
import { Camera, CreditCard, Image as ImageIcon, Plus, Search, X } from "lucide-react";
import { API_URL, apiFetch, formatARS, getToken } from "@/lib/api";
import { resolveMediaUrl } from "@/lib/receipt";
import type {
  MembershipPricing,
  MembresiaItem,
  Merchant,
  MerchantBillingMethod,
  PlatformPayoutPublic,
  Rubro,
  SubscriptionPlan,
} from "@/lib/types";

interface ConfigMembershipTabProps {
  merchant: Merchant;
  isPosMode: boolean;
  allRubros: Rubro[];
  selectedRubroIds: string[];
  plans: SubscriptionPlan[];
  membershipPricing: MembershipPricing | null;
  myMemberships: MembresiaItem[];
  payoutInfo: PlatformPayoutPublic | null;
  billingMethod: MerchantBillingMethod | null;
  onAddRubro: (rubroId: string) => Promise<void>;
  onRequestRemoveRubro: (rubroId: string) => void;
  onToggleShowPrices: () => Promise<void>;
  onChangePlan: (planCode: string) => Promise<void>;
  onPayMembership: (cycle: "MONTHLY" | "ANNUAL", paymentMethod: string) => Promise<void>;
  onBillingMethodSaved: (saved: MerchantBillingMethod) => void;
  onReloadMerchant: (merchant: Merchant) => Promise<void>;
  onNotify: (msg: string) => void;
  onFail: (err: unknown) => void;
}

export default function ConfigMembershipTab({
  merchant,
  isPosMode,
  allRubros,
  selectedRubroIds,
  plans,
  membershipPricing,
  myMemberships,
  payoutInfo,
  billingMethod,
  onAddRubro,
  onRequestRemoveRubro,
  onToggleShowPrices,
  onChangePlan,
  onPayMembership,
  onBillingMethodSaved,
  onReloadMerchant,
  onNotify,
  onFail,
}: ConfigMembershipTabProps) {
  const [editBizName, setEditBizName] = useState(merchant.business_name);
  const [editDisplayName, setEditDisplayName] = useState(merchant.display_name || "");
  const [editInvoiceName, setEditInvoiceName] = useState(merchant.invoice_business_name || "");
  const [editAddress, setEditAddress] = useState(merchant.address_text);
  const [editWhatsapp, setEditWhatsapp] = useState(merchant.whatsapp_number);
  const [editDesc, setEditDesc] = useState(merchant.description || "");
  const [uploadingKind, setUploadingKind] = useState<"storefront" | "logo" | null>(null);

  useEffect(() => {
    setEditBizName(merchant.business_name);
    setEditDisplayName(merchant.display_name || "");
    setEditInvoiceName(merchant.invoice_business_name || "");
    setEditAddress(merchant.address_text);
    setEditWhatsapp(merchant.whatsapp_number);
    setEditDesc(merchant.description || "");
  }, [merchant]);

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const updated = await apiFetch<Merchant>("/merchants/current", {
        method: "PATCH",
        merchantId: merchant.id,
        body: JSON.stringify({
          business_name: editBizName.trim(),
          display_name: editDisplayName.trim() ? editDisplayName.trim().toUpperCase() : null,
          invoice_business_name: editInvoiceName.trim()
            ? editInvoiceName.trim().toUpperCase()
            : null,
          address_text: editAddress.trim(),
          whatsapp_number: editWhatsapp.trim(),
          description: editDesc.trim() || null,
        }),
      });
      onNotify("Datos del local actualizados correctamente.");
      await onReloadMerchant(updated);
    } catch (err) {
      onFail(err);
    }
  };

  const handleUploadMedia = async (kind: "storefront" | "logo", file: File | null) => {
    if (!file) return;
    setUploadingKind(kind);
    try {
      const formData = new FormData();
      formData.append("file", file);
      const token = getToken();
      const res = await fetch(`${API_URL}/merchants/current/media/${kind}`, {
        method: "POST",
        headers: {
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
          "X-Merchant-ID": merchant.id,
        },
        body: formData,
      });
      if (!res.ok) {
        const errBody = (await res.json().catch(() => null)) as { detail?: string } | null;
        throw new Error(errBody?.detail || "No se pudo subir la imagen.");
      }
      const updated = (await res.json()) as Merchant;
      onNotify(
        kind === "storefront"
          ? "Foto de fachada del comercio actualizada."
          : "Logo para facturas ARCA actualizado."
      );
      await onReloadMerchant(updated);
    } catch (err) {
      onFail(err);
    } finally {
      setUploadingKind(null);
    }
  };
  const [rubroSearch, setRubroSearch] = useState("");
  const [pendingRubroId, setPendingRubroId] = useState<string | null>(null);
  const [showRubroDropdown, setShowRubroDropdown] = useState(false);

  const [bmType, setBmType] = useState<"DEBIT_CARD" | "CREDIT_CARD" | "MERCADOPAGO_ACCOUNT">(
    billingMethod?.method_type || "DEBIT_CARD"
  );
  const [bmAutoDebit, setBmAutoDebit] = useState(billingMethod?.auto_debit_enabled ?? true);
  const [bmCycle, setBmCycle] = useState<"MONTHLY" | "ANNUAL">(
    billingMethod?.billing_cycle || "MONTHLY"
  );
  const [bmCardBrand, setBmCardBrand] = useState(billingMethod?.card_brand || "Visa");
  const [bmCardLast4, setBmCardLast4] = useState(billingMethod?.card_last4 || "");
  const [bmCardHolder, setBmCardHolder] = useState(billingMethod?.card_holder_name || "");
  const [bmExpMonth, setBmExpMonth] = useState(
    billingMethod?.card_exp_month ? String(billingMethod.card_exp_month) : "12"
  );
  const [bmExpYear, setBmExpYear] = useState(
    billingMethod?.card_exp_year ? String(billingMethod.card_exp_year) : "2028"
  );
  const [bmMpEmail, setBmMpEmail] = useState(billingMethod?.mp_payer_email || "");

  useEffect(() => {
    if (!billingMethod) return;
    setBmType(billingMethod.method_type);
    setBmAutoDebit(billingMethod.auto_debit_enabled);
    setBmCycle(billingMethod.billing_cycle);
    setBmCardBrand(billingMethod.card_brand || "Visa");
    setBmCardLast4(billingMethod.card_last4 || "");
    setBmCardHolder(billingMethod.card_holder_name || "");
    setBmExpMonth(billingMethod.card_exp_month ? String(billingMethod.card_exp_month) : "12");
    setBmExpYear(billingMethod.card_exp_year ? String(billingMethod.card_exp_year) : "2028");
    setBmMpEmail(billingMethod.mp_payer_email || "");
  }, [billingMethod]);

  const handleAddPendingRubro = async () => {
    if (!pendingRubroId) return;
    const rid = pendingRubroId;
    setRubroSearch("");
    setPendingRubroId(null);
    setShowRubroDropdown(false);
    await onAddRubro(rid);
  };

  const handleSaveBillingMethod = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const isCard = bmType === "DEBIT_CARD" || bmType === "CREDIT_CARD";
      const saved = await apiFetch<MerchantBillingMethod>("/merchant/memberships/payment-method", {
        method: "PUT",
        merchantId: merchant.id,
        body: JSON.stringify({
          method_type: bmType,
          auto_debit_enabled: bmAutoDebit,
          billing_cycle: bmCycle,
          card_brand: isCard ? bmCardBrand : null,
          card_last4: isCard ? bmCardLast4.trim() : null,
          card_holder_name: isCard ? bmCardHolder.trim() : null,
          card_exp_month: isCard ? Number(bmExpMonth) : null,
          card_exp_year: isCard ? Number(bmExpYear) : null,
          mp_payer_email: !isCard ? bmMpEmail.trim() : null,
        }),
      });
      onBillingMethodSaved(saved);
      onNotify(
        bmAutoDebit
          ? "Forma de pago guardada y débito automático activado correctamente."
          : "Forma de pago guardada correctamente."
      );
    } catch (err) {
      onFail(err);
    }
  };

  const normalizeSearch = (txt: string) =>
    txt
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase();

  const availableRubros = allRubros.filter(
    (r) =>
      !selectedRubroIds.includes(r.id) &&
      normalizeSearch(r.name).includes(normalizeSearch(rubroSearch.trim()))
  );

  return (
    <div className="space-y-5">
      {/* Datos Editables del Local */}
      <form
        onSubmit={handleSaveProfile}
        className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-5 space-y-3 shadow-xs"
      >
        <div>
          <h3 className="font-extrabold text-sm text-[var(--color-secondary)]">
            Datos del Comercio
          </h3>
          <p className="text-xs text-[var(--color-text-muted)]">
            Actualizá el nombre visible, dirección, WhatsApp o descripción de tu local.
          </p>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <div>
            <label className="block text-[11px] font-bold text-slate-600 mb-1">
              Nombre Interno del Comercio
            </label>
            <input
              required
              value={editBizName}
              onChange={(e) => setEditBizName(e.target.value)}
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
            />
          </div>
          <div>
            <label className="block text-[11px] font-bold text-slate-600 mb-1">
              Nombre para Mostrar (a Usuarios)
            </label>
            <input
              value={editDisplayName}
              onChange={(e) => setEditDisplayName(e.target.value.toUpperCase())}
              placeholder="EJ. FERRETERIA NORTE"
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs uppercase"
            />
          </div>
          <div>
            <label className="block text-[11px] font-bold text-slate-600 mb-1">
              Nombre para Imprimir en Factura ARCA
            </label>
            <input
              value={editInvoiceName}
              onChange={(e) => setEditInvoiceName(e.target.value.toUpperCase())}
              placeholder="EJ. FERRETERIA NORTE S.R.L."
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs uppercase"
            />
          </div>
          <div>
            <label className="block text-[11px] font-bold text-slate-600 mb-1">
              Dirección
            </label>
            <input
              required
              value={editAddress}
              onChange={(e) => setEditAddress(e.target.value)}
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
            />
          </div>
          <div>
            <label className="block text-[11px] font-bold text-slate-600 mb-1">
              WhatsApp de consultas
            </label>
            <input
              required
              value={editWhatsapp}
              onChange={(e) => setEditWhatsapp(e.target.value)}
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
            />
          </div>
        </div>

        {/* Imágenes del Comercio: Fachada (para usuarios) y Logo (para factura ARCA) */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-2 border-t border-slate-100">
          <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <p className="text-xs font-extrabold text-[var(--color-secondary)] flex items-center gap-1.5">
                <Camera className="w-4 h-4 text-[var(--color-primary)]" />
                Foto de Afuera del Comercio (Fachada)
              </p>
              <label className="px-2.5 py-1 rounded-lg text-[11px] font-bold bg-[#072083] hover:bg-[#04134D] text-white cursor-pointer">
                {uploadingKind === "storefront" ? "Subiendo..." : "Subir foto"}
                <input
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  className="hidden"
                  onChange={(e) => handleUploadMedia("storefront", e.target.files?.[0] || null)}
                />
              </label>
            </div>
            <p className="text-[11px] text-slate-500">
              Se muestra a los vecinos en el buscador para reconocer fácilmente tu local desde la
              calle.
            </p>
            {merchant.storefront_image_url ? (
              <img
                src={resolveMediaUrl(merchant.storefront_image_url) || ""}
                alt="Fachada del comercio"
                className="w-full h-32 object-cover rounded-lg border border-slate-200 bg-white"
              />
            ) : (
              <div className="w-full h-24 rounded-lg border border-dashed border-slate-300 flex items-center justify-center text-[11px] text-slate-400">
                Sin foto de fachada cargada todavía
              </div>
            )}
          </div>

          <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <p className="text-xs font-extrabold text-[var(--color-secondary)] flex items-center gap-1.5">
                <ImageIcon className="w-4 h-4 text-[var(--color-primary)]" />
                Logo del Comercio (para Factura ARCA)
              </p>
              <label className="px-2.5 py-1 rounded-lg text-[11px] font-bold bg-[#F85B1A] hover:bg-[#e04c10] text-white cursor-pointer">
                {uploadingKind === "logo" ? "Subiendo..." : "Subir logo"}
                <input
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  className="hidden"
                  onChange={(e) => handleUploadMedia("logo", e.target.files?.[0] || null)}
                />
              </label>
            </div>
            <p className="text-[11px] text-slate-500">
              Aparecerá automáticamente en el encabezado de tus Facturas Electrónicas ARCA.
            </p>
            {merchant.logo_image_url ? (
              <img
                src={resolveMediaUrl(merchant.logo_image_url) || ""}
                alt="Logo del comercio"
                className="h-24 max-w-full object-contain rounded-lg border border-slate-200 bg-white p-2"
              />
            ) : (
              <div className="w-full h-24 rounded-lg border border-dashed border-slate-300 flex items-center justify-center text-[11px] text-slate-400">
                Sin logo cargado todavía
              </div>
            )}
          </div>
        </div>
        <div className="flex flex-col sm:flex-row gap-3 items-end">
          <div className="flex-1 w-full">
            <label className="block text-[11px] font-bold text-slate-600 mb-1">
              Descripción breve
            </label>
            <input
              value={editDesc}
              onChange={(e) => setEditDesc(e.target.value)}
              placeholder="Rubros, entregas, medios de pago..."
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
            />
          </div>
          <button
            type="submit"
            className="px-4 py-2 rounded-xl text-xs font-bold bg-[var(--color-secondary)] hover:bg-[var(--color-secondary-dark)] text-white cursor-pointer shrink-0"
          >
            Guardar datos del local
          </button>
        </div>
      </form>

      {/* Rubros asignados al Comercio */}
      <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-5 space-y-4 shadow-xs">
        <div>
          <h3 className="font-extrabold text-sm text-[var(--color-secondary)]">
            Rubros del Comercio
          </h3>
          <p className="text-xs text-[var(--color-text-muted)]">
            Buscá el rubro que corresponde a tu local, seleccionalo y tocá{" "}
            <strong>+ Rubro</strong> para agregarlo a tu grilla. Solo verás artículos y servicios de
            estos rubros.
          </p>
        </div>

        <div className="flex flex-col sm:flex-row gap-2">
          <div className="relative flex-1">
            <div className="flex items-center gap-2 rounded-xl border border-slate-300 bg-white px-3 py-2 focus-within:border-[var(--color-secondary)]">
              <Search className="w-4 h-4 text-slate-400 shrink-0" />
              <input
                type="text"
                value={rubroSearch}
                onFocus={() => setShowRubroDropdown(true)}
                onChange={(e) => {
                  setRubroSearch(e.target.value);
                  setPendingRubroId(null);
                  setShowRubroDropdown(true);
                }}
                placeholder="Buscar rubro (ej: Ferretería, Pinturería, Electricidad...)"
                className="w-full text-sm focus:outline-none"
              />
              {rubroSearch && (
                <button
                  type="button"
                  onClick={() => {
                    setRubroSearch("");
                    setPendingRubroId(null);
                  }}
                  className="text-slate-400 hover:text-slate-600 cursor-pointer"
                >
                  <X className="w-4 h-4" />
                </button>
              )}
            </div>

            {showRubroDropdown && (
              <div className="absolute z-30 left-0 right-0 mt-1 bg-white border border-slate-200 rounded-xl shadow-lg max-h-56 overflow-y-auto divide-y divide-slate-100">
                {availableRubros.map((r) => (
                  <button
                    key={r.id}
                    type="button"
                    onClick={() => {
                      setPendingRubroId(r.id);
                      setRubroSearch(r.name);
                      setShowRubroDropdown(false);
                    }}
                    className="w-full text-left px-3.5 py-2.5 hover:bg-orange-50 transition-colors cursor-pointer"
                  >
                    <p className="text-xs font-bold text-[var(--color-text-main)]">{r.name}</p>
                    {r.description && (
                      <p className="text-[11px] text-[var(--color-text-muted)]">{r.description}</p>
                    )}
                  </button>
                ))}
                {availableRubros.length === 0 && (
                  <p className="px-3.5 py-3 text-xs text-slate-400 text-center">
                    No hay rubros disponibles que coincidan con &ldquo;{rubroSearch}&rdquo;.
                  </p>
                )}
              </div>
            )}
          </div>

          <button
            type="button"
            disabled={!pendingRubroId}
            onClick={handleAddPendingRubro}
            className="inline-flex items-center justify-center gap-1.5 px-5 py-2.5 rounded-xl text-xs font-extrabold bg-[var(--color-primary)] hover:bg-[var(--color-primary-hover)] text-white shadow-xs transition-colors disabled:opacity-40 cursor-pointer shrink-0"
          >
            <Plus className="w-4 h-4" />
            Rubro
          </button>
        </div>

        <div className="border border-slate-200 rounded-xl overflow-hidden">
          <div className="bg-slate-50 px-3.5 py-2 text-[11px] font-bold uppercase text-slate-500 flex items-center justify-between">
            <span>Rubros asignados al local ({selectedRubroIds.length})</span>
            <span>Quitar</span>
          </div>
          {selectedRubroIds.length === 0 ? (
            <p className="p-4 text-xs text-center text-[var(--color-text-muted)]">
              Todavía no agregaste rubros. Buscá uno arriba y presioná <strong>+ Rubro</strong>.
            </p>
          ) : (
            <div className="divide-y divide-slate-100">
              {selectedRubroIds.map((rid) => {
                const rubroObj = allRubros.find((r) => r.id === rid);
                if (!rubroObj) return null;
                return (
                  <div
                    key={rid}
                    className="px-3.5 py-2.5 flex items-center justify-between gap-3 hover:bg-slate-50/70"
                  >
                    <div className="min-w-0">
                      <p className="text-sm font-bold text-[var(--color-text-main)]">
                        {rubroObj.name}
                      </p>
                      {rubroObj.description && (
                        <p className="text-[11px] text-[var(--color-text-muted)] truncate">
                          {rubroObj.description}
                        </p>
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={() => onRequestRemoveRubro(rid)}
                      title={`Eliminar rubro ${rubroObj.name}`}
                      className="w-8 h-8 rounded-lg bg-red-50 hover:bg-red-600 text-red-600 hover:text-white border border-red-200 flex items-center justify-center transition-colors cursor-pointer shrink-0"
                    >
                      <X className="w-4 h-4" strokeWidth={2.75} />
                    </button>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* Membresía Mensual / Anual + Débito Automático */}
      <div className="bg-[var(--color-surface)] border-2 border-[var(--color-primary)]/40 rounded-2xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="font-extrabold text-base text-[var(--color-secondary)]">
              Membresía de Comercio (EnFuncionamiento)
            </h3>
            <p className="text-xs text-[var(--color-text-muted)]">
              Abonando tu membresía mensual o anual habilitás la visibilidad en la App del
              Consumidor y todas las funciones de Stock, Ventas POS y Mercado Pago.
            </p>
          </div>
          <span
            className={`px-3 py-1 rounded-full text-xs font-bold ${
              merchant.en_funcionamiento
                ? "bg-emerald-100 text-emerald-800"
                : "bg-orange-100 text-[var(--color-primary)]"
            }`}
          >
            {merchant.en_funcionamiento ? "Membresía Activa" : "Pendiente de Pago"}
          </span>
        </div>

        {membershipPricing && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="border border-slate-200 rounded-xl p-4 flex items-center justify-between gap-3">
              <div>
                <p className="text-xs font-bold uppercase text-[var(--color-primary)]">
                  Membresía Mensual
                </p>
                <p className="text-2xl font-extrabold text-[var(--color-secondary)]">
                  {formatARS(membershipPricing.monthly_price)}
                  <span className="text-xs font-normal text-slate-500">/mes</span>
                </p>
              </div>
              <button
                type="button"
                onClick={() => onPayMembership("MONTHLY", billingMethod?.method_type || bmType)}
                className="px-4 py-2 rounded-xl text-xs font-bold bg-[var(--color-primary)] hover:bg-[var(--color-primary-hover)] text-white cursor-pointer"
              >
                Pagar Mensual
              </button>
            </div>

            <div className="border border-slate-200 rounded-xl p-4 flex items-center justify-between gap-3 bg-blue-50/40">
              <div>
                <p className="text-xs font-bold uppercase text-[var(--color-secondary)]">
                  Membresía Anual (Ahorro)
                </p>
                <p className="text-2xl font-extrabold text-[var(--color-secondary)]">
                  {formatARS(membershipPricing.annual_price)}
                  <span className="text-xs font-normal text-slate-500">/año</span>
                </p>
              </div>
              <button
                type="button"
                onClick={() => onPayMembership("ANNUAL", billingMethod?.method_type || bmType)}
                className="px-4 py-2 rounded-xl text-xs font-bold bg-[var(--color-secondary)] hover:bg-[var(--color-secondary-dark)] text-white cursor-pointer"
              >
                Pagar Anual
              </button>
            </div>
          </div>
        )}

        {/* Forma de pago para débito automático */}
        <form onSubmit={handleSaveBillingMethod} className="pt-4 border-t border-slate-100 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h4 className="font-bold text-sm text-[var(--color-secondary)] flex items-center gap-1.5">
                <CreditCard className="w-4 h-4 text-[var(--color-primary)]" />
                Forma de Pago y Débito Automático
              </h4>
              <p className="text-xs text-[var(--color-text-muted)]">
                Elegí tarjeta de débito, tarjeta de crédito o conectá tu cuenta de Mercado Pago para
                debitar automáticamente la membresía cada mes o año.
              </p>
            </div>
            {billingMethod && (
              <span className="px-2.5 py-1 rounded-full text-[11px] font-bold bg-emerald-50 text-emerald-700 border border-emerald-200">
                {billingMethod.auto_debit_enabled
                  ? `Débito automático activo · Próx: ${
                      billingMethod.next_billing_date
                        ? new Date(billingMethod.next_billing_date).toLocaleDateString("es-AR")
                        : "—"
                    }`
                  : "Método guardado (sin débito auto)"}
              </span>
            )}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
            {(
              [
                { id: "DEBIT_CARD", label: "Tarjeta de Débito", desc: "Visa / Mastercard / Cabal" },
                { id: "CREDIT_CARD", label: "Tarjeta de Crédito", desc: "Débito automático recurrente" },
                {
                  id: "MERCADOPAGO_ACCOUNT",
                  label: "Cuenta Mercado Pago",
                  desc: "Suscripción automática MP",
                },
              ] as const
            ).map((opt) => {
              const selected = bmType === opt.id;
              return (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => setBmType(opt.id)}
                  className={`text-left p-3 rounded-xl border-2 transition-colors cursor-pointer ${
                    selected
                      ? "border-[var(--color-primary)] bg-orange-50/50"
                      : "border-slate-200 bg-white hover:border-slate-300"
                  }`}
                >
                  <p className="text-xs font-extrabold text-[var(--color-secondary)]">{opt.label}</p>
                  <p className="text-[11px] text-[var(--color-text-muted)] mt-0.5">{opt.desc}</p>
                </button>
              );
            })}
          </div>

          {bmType === "MERCADOPAGO_ACCOUNT" ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 bg-sky-50/50 border border-sky-200 rounded-xl p-3">
              <div className="sm:col-span-2">
                <label className="text-[11px] font-bold text-slate-700">
                  Correo de tu cuenta Mercado Pago (para débito automático)
                </label>
                <input
                  type="email"
                  required
                  value={bmMpEmail}
                  onChange={(e) => setBmMpEmail(e.target.value)}
                  placeholder="ej: micomercio@gmail.com"
                  className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
                />
              </div>
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-5 gap-2.5 bg-slate-50 border border-slate-200 rounded-xl p-3">
              <div>
                <label className="text-[11px] font-bold text-slate-600">Marca</label>
                <select
                  value={bmCardBrand}
                  onChange={(e) => setBmCardBrand(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs"
                >
                  <option value="Visa">Visa</option>
                  <option value="Mastercard">Mastercard</option>
                  <option value="Cabal">Cabal</option>
                  <option value="Amex">Amex</option>
                  <option value="Naranja">Naranja</option>
                </select>
              </div>
              <div>
                <label className="text-[11px] font-bold text-slate-600">Últimos 4 dígitos</label>
                <input
                  type="text"
                  required
                  maxLength={4}
                  pattern="\d{4}"
                  value={bmCardLast4}
                  onChange={(e) => setBmCardLast4(e.target.value.replace(/\D/g, "").slice(0, 4))}
                  placeholder="4242"
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs"
                />
              </div>
              <div className="sm:col-span-2">
                <label className="text-[11px] font-bold text-slate-600">Titular de la tarjeta</label>
                <input
                  type="text"
                  required
                  value={bmCardHolder}
                  onChange={(e) => setBmCardHolder(e.target.value)}
                  placeholder="Nombre y Apellido"
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs"
                />
              </div>
              <div className="grid grid-cols-2 gap-1.5">
                <div>
                  <label className="text-[11px] font-bold text-slate-600">Mes</label>
                  <input
                    type="number"
                    min={1}
                    max={12}
                    required
                    value={bmExpMonth}
                    onChange={(e) => setBmExpMonth(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2 py-2 text-xs"
                  />
                </div>
                <div>
                  <label className="text-[11px] font-bold text-slate-600">Año</label>
                  <input
                    type="number"
                    min={2025}
                    max={2045}
                    required
                    value={bmExpYear}
                    onChange={(e) => setBmExpYear(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2 py-2 text-xs"
                  />
                </div>
              </div>
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-4">
              <label className="flex items-center gap-2 text-xs font-semibold text-slate-700 cursor-pointer">
                <input
                  type="checkbox"
                  checked={bmAutoDebit}
                  onChange={(e) => setBmAutoDebit(e.target.checked)}
                  className="accent-[var(--color-primary)] w-4 h-4"
                />
                Activar débito automático
              </label>
              <select
                value={bmCycle}
                onChange={(e) => setBmCycle(e.target.value as "MONTHLY" | "ANNUAL")}
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-semibold"
              >
                <option value="MONTHLY">Ciclo Mensual</option>
                <option value="ANNUAL">Ciclo Anual</option>
              </select>
            </div>

            <button
              type="submit"
              className="px-4 py-2 rounded-xl text-xs font-bold bg-[var(--color-secondary)] hover:bg-[var(--color-secondary-dark)] text-white cursor-pointer"
            >
              Guardar forma de pago
            </button>
          </div>
        </form>

        {/* Cuenta receptora oficial de DondeCompro */}
        {payoutInfo && (
          <div className="bg-slate-50 border border-slate-200 rounded-xl p-3.5 text-xs space-y-1">
            <p className="font-bold text-[var(--color-secondary)]">
              Cuenta receptora oficial de DondeCompro (donde se acredita tu membresía)
            </p>
            <div className="flex flex-wrap gap-x-5 gap-y-1 text-[var(--color-text-muted)]">
              <span>
                Titular: <strong className="text-slate-800">{payoutInfo.account_holder_name}</strong>
              </span>
              {payoutInfo.tax_id && (
                <span>
                  CUIT: <strong className="text-slate-800">{payoutInfo.tax_id}</strong>
                </span>
              )}
              {payoutInfo.bank_name && (
                <span>
                  Entidad: <strong className="text-slate-800">{payoutInfo.bank_name}</strong>
                </span>
              )}
              {payoutInfo.alias && (
                <span>
                  Alias: <strong className="text-slate-800">{payoutInfo.alias}</strong>
                </span>
              )}
              {payoutInfo.cbu_cvu && (
                <span>
                  CBU/CVU: <strong className="text-slate-800">{payoutInfo.cbu_cvu}</strong>
                </span>
              )}
              {payoutInfo.mp_collector_email && (
                <span>
                  MP Cobro: <strong className="text-slate-800">{payoutInfo.mp_collector_email}</strong>
                </span>
              )}
            </div>
          </div>
        )}

        {myMemberships.length > 0 && (
          <div className="pt-2 border-t border-slate-100 space-y-1.5">
            <p className="text-xs font-bold text-slate-700">Historial de pagos de membresía</p>
            {myMemberships.map((mem) => (
              <div
                key={mem.id}
                className="flex items-center justify-between text-xs bg-slate-50 px-3 py-2 rounded-lg"
              >
                <span>
                  <strong>{mem.billing_cycle === "ANNUAL" ? "Anual" : "Mensual"}</strong> ·{" "}
                  {formatARS(mem.amount)} ({mem.payment_method})
                </span>
                <span className="text-emerald-700 font-bold">
                  {mem.status} · hasta {new Date(mem.period_end).toLocaleDateString("es-AR")}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Visibilidad de Precios */}
      <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h3 className="font-bold text-sm">Visibilidad de Precios en el Buscador</h3>
          <p className="text-xs text-[var(--color-text-muted)] mt-0.5">
            Elegí si mostrar tus precios al público o mostrar solo disponibilidad con tu WhatsApp (
            {merchant.whatsapp_number}) para consultas.
          </p>
        </div>
        <button
          type="button"
          onClick={onToggleShowPrices}
          className={`px-4 py-2 rounded-xl text-xs font-bold cursor-pointer ${
            merchant.show_prices
              ? "bg-emerald-600 text-white"
              : "bg-[var(--color-secondary)] text-white"
          }`}
        >
          {merchant.show_prices
            ? "Precios Visibles (clic para ocultar)"
            : "Solo Disponibilidad + WhatsApp (clic para mostrar)"}
        </button>
      </div>

      {/* Planes */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {plans.map((plan) => {
          const isCurrent =
            merchant.operating_mode === plan.allowed_mode &&
            ((plan.code === "POS_FULL" && isPosMode) ||
              (plan.code === "FREE_DIRECTORY" && !isPosMode));
          return (
            <div
              key={plan.id}
              className={`bg-[var(--color-surface)] rounded-2xl p-5 border-2 flex flex-col justify-between gap-4 ${
                plan.code === "POS_FULL" ? "border-[var(--color-primary)]" : "border-slate-200"
              }`}
            >
              <div>
                <span className="text-[11px] font-bold uppercase text-[var(--color-primary)]">
                  {plan.allowed_mode}
                </span>
                <h4 className="text-lg font-extrabold mt-1">{plan.name}</h4>
                <p className="text-2xl font-extrabold text-[var(--color-secondary)] mt-2">
                  {formatARS(plan.monthly_price)}
                  <span className="text-xs font-normal text-[var(--color-text-muted)]">/mes</span>
                </p>
              </div>
              <button
                type="button"
                onClick={() => onChangePlan(plan.code)}
                className={`w-full py-2 rounded-xl text-xs font-bold cursor-pointer ${
                  isCurrent
                    ? "bg-slate-100 text-slate-500"
                    : "bg-[var(--color-primary)] hover:bg-[var(--color-primary-hover)] text-white"
                }`}
              >
                {isCurrent ? "Plan actual" : `Cambiar a ${plan.name}`}
              </button>
            </div>
          );
        })}
      </div>
    </div>
  );
}
