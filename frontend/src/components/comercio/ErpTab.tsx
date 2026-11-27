"use client";

import { useCallback, useEffect, useState } from "react";
import {
  BookOpen,
  Building2,
  CheckCircle2,
  FileSpreadsheet,
  Receipt,
  Search,
  Users,
} from "lucide-react";
import { useToast } from "@/components/ToastProvider";
import { apiFetch, formatARS } from "@/lib/api";
import { printFiscalInvoice } from "@/lib/receipt";
import type { Merchant, MerchantProduct } from "@/lib/types";

interface ErpTabProps {
  merchant: Merchant;
  merchantId: string;
  products: MerchantProduct[];
  onRefreshInventory: () => Promise<void> | void;
}

interface SupplierItem {
  id: string;
  name: string;
  tax_id: string | null;
  phone: string | null;
}

interface PurchaseItem {
  id: string;
  supplier_name: string;
  invoice_number: string | null;
  total_amount: string;
  items_count: number;
  created_at: string;
}

interface CustomerAccountItem {
  id: string;
  full_name: string;
  tax_id: string | null;
  phone: string | null;
  credit_limit: string;
  current_balance: string;
}

interface AfipConfigItem {
  cuit: string;
  punto_venta: number;
  iva_condition: "RESPONSABLE_INSCRIPTO" | "MONOTRIBUTO" | "EXENTO";
  environment: "HOMOLOGACION" | "PRODUCCION";
  has_certificate: boolean;
  padron_enabled: boolean;
  padron_service: "ws_sr_constancia_inscripcion" | "ws_sr_padron_a5" | "ws_sr_padron_a13";
  padron_environment: "HOMOLOGACION" | "PRODUCCION";
  padron_use_same_cert: boolean;
  padron_has_certificate: boolean;
}

interface AfipPadronLookup {
  cuit: string;
  razon_social: string;
  tipo_persona: string;
  condicion_iva: string;
  domicilio_fiscal: string | null;
  localidad: string | null;
  provincia: string | null;
  actividad_principal: string | null;
  estado_clave: string;
  service_used: string;
  environment: string;
  simulated: boolean;
}

interface FiscalInvoiceItem {
  id: string;
  invoice_type: string;
  punto_venta: number;
  cbte_numero: number;
  receptor_name: string;
  receptor_doc_nro?: string;
  net_amount: string;
  iva_amount: string;
  total_amount: string;
  cae: string;
  cae_vto: string;
  qr_url: string;
  environment: string;
  created_at: string;
}

export default function ErpTab({ merchant, merchantId, products, onRefreshInventory }: ErpTabProps) {
  const { toastSuccess, toastError } = useToast();
  const [subTab, setSubTab] = useState<"purchases" | "accounts" | "afip">("purchases");

  // Compras a Proveedores
  const [suppliers, setSuppliers] = useState<SupplierItem[]>([]);
  const [purchases, setPurchases] = useState<PurchaseItem[]>([]);
  const [supName, setSupName] = useState("");
  const [supTaxId, setSupTaxId] = useState("");
  const [supPhone, setSupPhone] = useState("");
  const [supNotes, setSupNotes] = useState("");
  const [supArcaInfo, setSupArcaInfo] = useState<AfipPadronLookup | null>(null);
  const [lookingUpSupplier, setLookingUpSupplier] = useState(false);
  const [pSupplierId, setPSupplierId] = useState("");
  const [pInvoice, setPInvoice] = useState("");
  const [pProductId, setPProductId] = useState("");
  const [pQty, setPQty] = useState("10");
  const [pCost, setPCost] = useState("1000");

  // Cuentas Corrientes
  const [accounts, setAccounts] = useState<CustomerAccountItem[]>([]);
  const [accName, setAccName] = useState("");
  const [accTaxId, setAccTaxId] = useState("");
  const [accPhone, setAccPhone] = useState("");
  const [accLimit, setAccLimit] = useState("100000");
  const [movAmount, setMovAmount] = useState<Record<string, string>>({});

  // AFIP / ARCA — Parte 1 (Facturación) y Parte 2 (Padrón / Proveedores)
  const [afipCfg, setAfipCfg] = useState<AfipConfigItem | null>(null);
  const [invoices, setInvoices] = useState<FiscalInvoiceItem[]>([]);
  const [cuit, setCuit] = useState("20123456789");
  const [ptoVta, setPtoVta] = useState("1");
  const [ivaCond, setIvaCond] = useState<"RESPONSABLE_INSCRIPTO" | "MONOTRIBUTO" | "EXENTO">(
    "MONOTRIBUTO"
  );
  const [env, setEnv] = useState<"HOMOLOGACION" | "PRODUCCION">("HOMOLOGACION");
  const [feCertPem, setFeCertPem] = useState("");
  const [feKeyPem, setFeKeyPem] = useState("");
  const [showFeGuide, setShowFeGuide] = useState(true);

  const [padronEnabled, setPadronEnabled] = useState(false);
  const [padronService, setPadronService] = useState<
    "ws_sr_constancia_inscripcion" | "ws_sr_padron_a5" | "ws_sr_padron_a13"
  >("ws_sr_constancia_inscripcion");
  const [padronEnv, setPadronEnv] = useState<"HOMOLOGACION" | "PRODUCCION">("HOMOLOGACION");
  const [padronUseSameCert, setPadronUseSameCert] = useState(true);
  const [padronCertPem, setPadronCertPem] = useState("");
  const [padronKeyPem, setPadronKeyPem] = useState("");
  const [showPadronGuide, setShowPadronGuide] = useState(true);
  const [testCuit, setTestCuit] = useState("30500010912");
  const [testLookup, setTestLookup] = useState<AfipPadronLookup | null>(null);

  const [invType, setInvType] = useState<"A" | "B" | "C">("C");
  const [invReceptor, setInvReceptor] = useState("CONSUMIDOR FINAL");
  const [invTotal, setInvTotal] = useState("");

  const loadAll = useCallback(async () => {
    try {
      const [sups, purchs, accs, cfg, invs] = await Promise.all([
        apiFetch<SupplierItem[]>("/tenant/suppliers", { merchantId }),
        apiFetch<PurchaseItem[]>("/tenant/purchases", { merchantId }),
        apiFetch<CustomerAccountItem[]>("/tenant/customer-accounts", { merchantId }),
        apiFetch<AfipConfigItem | null>("/tenant/afip/config", { merchantId }).catch(() => null),
        apiFetch<FiscalInvoiceItem[]>("/tenant/afip/invoices", { merchantId }).catch(() => []),
      ]);
      setSuppliers(sups);
      setPurchases(purchs);
      setAccounts(accs);
      setAfipCfg(cfg);
      setInvoices(invs);
      if (sups.length > 0 && !pSupplierId) setPSupplierId(sups[0].id);
      if (products.length > 0 && !pProductId) setPProductId(products[0].id);
      if (cfg) {
        setCuit(cfg.cuit);
        setPtoVta(String(cfg.punto_venta));
        setIvaCond(cfg.iva_condition);
        setEnv(cfg.environment);
        setPadronEnabled(cfg.padron_enabled);
        setPadronService(cfg.padron_service);
        setPadronEnv(cfg.padron_environment);
        setPadronUseSameCert(cfg.padron_use_same_cert);
      }
    } catch (err) {
      toastError(err instanceof Error ? err.message : "Error cargando módulos ERP.");
    }
  }, [merchantId, pProductId, pSupplierId, products, toastError]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleLookupSupplierArca = async () => {
    const clean = supTaxId.replace(/\D/g, "");
    if (clean.length !== 11) {
      toastError("Ingresá un CUIT de 11 dígitos para consultar en ARCA.");
      return;
    }
    setLookingUpSupplier(true);
    try {
      const data = await apiFetch<AfipPadronLookup>(`/tenant/afip/padron/${clean}`, {
        merchantId,
      });
      setSupArcaInfo(data);
      setSupName(data.razon_social);
      const fiscalDetail = [
        data.condicion_iva,
        data.domicilio_fiscal,
        data.localidad,
        data.provincia,
      ]
        .filter(Boolean)
        .join(" · ");
      setSupNotes(fiscalDetail);
      toastSuccess(`Datos traídos desde ARCA: ${data.razon_social}`);
    } catch (err) {
      toastError(err instanceof Error ? err.message : "No se pudo consultar el CUIT en ARCA.");
    } finally {
      setLookingUpSupplier(false);
    }
  };

  const handleCreateSupplier = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch("/tenant/suppliers", {
        method: "POST",
        merchantId,
        body: JSON.stringify({
          name: supName,
          tax_id: supTaxId.replace(/\D/g, "") || null,
          phone: supPhone || null,
          notes: supNotes || null,
        }),
      });
      setSupName("");
      setSupTaxId("");
      setSupPhone("");
      setSupNotes("");
      setSupArcaInfo(null);
      toastSuccess("Proveedor registrado correctamente.");
      await loadAll();
    } catch (err) {
      toastError(err instanceof Error ? err.message : "Error al crear proveedor.");
    }
  };

  const handleCreatePurchase = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!pSupplierId || !pProductId) {
      toastError("Seleccioná proveedor y artículo.");
      return;
    }
    try {
      await apiFetch("/tenant/purchases", {
        method: "POST",
        merchantId,
        body: JSON.stringify({
          supplier_id: pSupplierId,
          invoice_number: pInvoice || null,
          items: [{ product_id: pProductId, quantity: pQty, unit_cost: pCost }],
        }),
      });
      setPInvoice("");
      toastSuccess("Compra registrada: stock y Kardex actualizados.");
      await onRefreshInventory();
      await loadAll();
    } catch (err) {
      toastError(err instanceof Error ? err.message : "Error al registrar compra.");
    }
  };

  const handleCreateAccount = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch("/tenant/customer-accounts", {
        method: "POST",
        merchantId,
        body: JSON.stringify({
          full_name: accName,
          tax_id: accTaxId || null,
          phone: accPhone || null,
          credit_limit: accLimit || "0",
        }),
      });
      setAccName("");
      setAccTaxId("");
      setAccPhone("");
      toastSuccess("Cuenta corriente de cliente creada.");
      await loadAll();
    } catch (err) {
      toastError(err instanceof Error ? err.message : "Error creando cuenta corriente.");
    }
  };

  const handleAccountMove = async (accountId: string, type: "CHARGE_SALE" | "PAYMENT_IN") => {
    const raw = (movAmount[accountId] || "").trim();
    if (!raw || Number(raw) <= 0) {
      toastError("Ingresá un importe mayor a 0.");
      return;
    }
    try {
      await apiFetch(`/tenant/customer-accounts/${accountId}/movements`, {
        method: "POST",
        merchantId,
        body: JSON.stringify({
          movement_type: type,
          amount: raw,
          notes: type === "CHARGE_SALE" ? "CARGO EN CUENTA CORRIENTE" : "PAGO RECIBIDO",
        }),
      });
      setMovAmount((prev) => ({ ...prev, [accountId]: "" }));
      toastSuccess(type === "CHARGE_SALE" ? "Cargo registrado." : "Pago registrado.");
      await loadAll();
    } catch (err) {
      toastError(err instanceof Error ? err.message : "Error en movimiento de cuenta corriente.");
    }
  };

  const handleSaveAfipConfig = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch("/tenant/afip/config", {
        method: "PUT",
        merchantId,
        body: JSON.stringify({
          cuit: cuit.replace(/\D/g, ""),
          punto_venta: Number(ptoVta),
          iva_condition: ivaCond,
          environment: env,
          cert_pem: feCertPem.trim() || null,
          private_key_pem: feKeyPem.trim() || null,
        }),
      });
      setFeCertPem("");
      setFeKeyPem("");
      toastSuccess("Configuración de Facturación AFIP / ARCA guardada.");
      await loadAll();
    } catch (err) {
      toastError(err instanceof Error ? err.message : "Error guardando configuración ARCA.");
    }
  };

  const handleSavePadronConfig = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch("/tenant/afip/padron-config", {
        method: "PUT",
        merchantId,
        body: JSON.stringify({
          cuit: cuit.replace(/\D/g, ""),
          padron_enabled: padronEnabled,
          padron_service: padronService,
          padron_environment: padronEnv,
          padron_use_same_cert: padronUseSameCert,
          padron_cert_pem: !padronUseSameCert && padronCertPem.trim() ? padronCertPem.trim() : null,
          padron_private_key_pem:
            !padronUseSameCert && padronKeyPem.trim() ? padronKeyPem.trim() : null,
        }),
      });
      setPadronCertPem("");
      setPadronKeyPem("");
      toastSuccess("Configuración de Búsqueda de Proveedores (Padrón ARCA) guardada.");
      await loadAll();
    } catch (err) {
      toastError(err instanceof Error ? err.message : "Error guardando Padrón ARCA.");
    }
  };

  const handleTestPadronLookup = async () => {
    const clean = testCuit.replace(/\D/g, "");
    if (clean.length !== 11) {
      toastError("Ingresá un CUIT de 11 dígitos para probar.");
      return;
    }
    try {
      const data = await apiFetch<AfipPadronLookup>(`/tenant/afip/padron/${clean}`, {
        merchantId,
      });
      setTestLookup(data);
      toastSuccess(`Consulta exitosa: ${data.razon_social}`);
    } catch (err) {
      setTestLookup(null);
      toastError(err instanceof Error ? err.message : "Error consultando Padrón ARCA.");
    }
  };

  const handleEmitInvoice = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch("/tenant/afip/invoices", {
        method: "POST",
        merchantId,
        body: JSON.stringify({
          invoice_type: invType,
          receptor_name: invReceptor || "CONSUMIDOR FINAL",
          total_amount: invTotal,
        }),
      });
      setInvTotal("");
      toastSuccess("Comprobante fiscal emitido con CAE y QR oficial ARCA.");
      await loadAll();
    } catch (err) {
      toastError(err instanceof Error ? err.message : "Error emitiendo comprobante fiscal.");
    }
  };

  return (
    <div className="space-y-5">
      {/* Sub-navegación ERP */}
      <div className="flex flex-wrap gap-2 bg-white border border-slate-200 p-1.5 rounded-2xl shadow-2xs">
        {(
          [
            { id: "purchases", label: "Compras a Proveedores", icon: Building2 },
            { id: "accounts", label: "Cuentas Corrientes Clientes", icon: Users },
            { id: "afip", label: "Facturación AFIP / ARCA", icon: Receipt },
          ] as const
        ).map((t) => {
          const Icon = t.icon;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => setSubTab(t.id)}
              className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-extrabold cursor-pointer transition-colors ${
                subTab === t.id
                  ? "bg-[var(--color-secondary)] text-white"
                  : "text-slate-600 hover:bg-slate-100"
              }`}
            >
              <Icon className="w-4 h-4" />
              {t.label}
            </button>
          );
        })}
      </div>

      {/* 1. COMPRAS A PROVEEDORES */}
      {subTab === "purchases" && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <form
              onSubmit={handleCreateSupplier}
              className="bg-white border border-slate-200 rounded-2xl p-4 space-y-3"
            >
              <div className="flex items-center justify-between gap-2">
                <h3 className="font-extrabold text-sm text-[var(--color-secondary)]">
                  Nuevo Proveedor (con Autocompletado ARCA)
                </h3>
                {afipCfg?.padron_enabled && (
                  <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-100 text-emerald-700">
                    Padrón ARCA activo
                  </span>
                )}
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                <div className="sm:col-span-2 flex gap-1.5">
                  <input
                    value={supTaxId}
                    onChange={(e) => setSupTaxId(e.target.value.replace(/\D/g, ""))}
                    maxLength={11}
                    placeholder="CUIT (11 dígitos sin guiones)"
                    className="flex-1 rounded-xl border border-slate-300 px-3 py-2 text-xs font-mono"
                  />
                  <button
                    type="button"
                    disabled={lookingUpSupplier}
                    onClick={handleLookupSupplierArca}
                    className="inline-flex items-center gap-1 px-3 py-2 rounded-xl text-xs font-extrabold bg-[#072083] hover:bg-[#04134D] text-white cursor-pointer disabled:opacity-50 shrink-0"
                  >
                    <Search className="w-3.5 h-3.5" />
                    {lookingUpSupplier ? "Buscando..." : "Buscar en ARCA"}
                  </button>
                </div>
                <input
                  value={supPhone}
                  onChange={(e) => setSupPhone(e.target.value)}
                  placeholder="Teléfono / WhatsApp"
                  className="rounded-xl border border-slate-300 px-3 py-2 text-xs"
                />
                <input
                  required
                  value={supName}
                  onChange={(e) => setSupName(e.target.value.toUpperCase())}
                  placeholder="RAZON SOCIAL / NOMBRE"
                  className="sm:col-span-3 rounded-xl border border-slate-300 px-3 py-2 text-xs uppercase font-semibold"
                />
                <input
                  value={supNotes}
                  onChange={(e) => setSupNotes(e.target.value.toUpperCase())}
                  placeholder="CONDICION IVA / DOMICILIO FISCAL / NOTAS (SE COMPLETA DESDE ARCA)"
                  className="sm:col-span-3 rounded-xl border border-slate-300 px-3 py-2 text-xs uppercase"
                />
              </div>
              {supArcaInfo && (
                <div className="rounded-xl bg-emerald-50 border border-emerald-200 px-3 py-2 text-[11px] text-emerald-900 flex flex-wrap items-center gap-2">
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                  <span>
                    <strong>ARCA ({supArcaInfo.environment}):</strong> {supArcaInfo.condicion_iva} ·{" "}
                    {supArcaInfo.domicilio_fiscal} ({supArcaInfo.provincia}) · Estado:{" "}
                    <strong>{supArcaInfo.estado_clave}</strong>
                  </span>
                </div>
              )}
              <button
                type="submit"
                className="px-4 py-2 rounded-xl text-xs font-extrabold bg-[var(--color-secondary)] text-white cursor-pointer"
              >
                Guardar Proveedor
              </button>
            </form>

            <form
              onSubmit={handleCreatePurchase}
              className="bg-white border border-slate-200 rounded-2xl p-4 space-y-3"
            >
              <h3 className="font-extrabold text-sm text-[var(--color-primary)]">
                Registrar Compra (Suma Stock + Kardex)
              </h3>
              <div className="grid grid-cols-2 gap-2">
                <select
                  value={pSupplierId}
                  onChange={(e) => setPSupplierId(e.target.value)}
                  className="rounded-xl border border-slate-300 px-2.5 py-2 text-xs bg-white"
                >
                  <option value="">Proveedor...</option>
                  {suppliers.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
                <input
                  value={pInvoice}
                  onChange={(e) => setPInvoice(e.target.value.toUpperCase())}
                  placeholder="N° FACTURA / REMITO"
                  className="rounded-xl border border-slate-300 px-2.5 py-2 text-xs uppercase"
                />
                <select
                  value={pProductId}
                  onChange={(e) => setPProductId(e.target.value)}
                  className="col-span-2 rounded-xl border border-slate-300 px-2.5 py-2 text-xs bg-white"
                >
                  {products.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.master_name} [{p.unit_type || "UNIDAD"}]
                    </option>
                  ))}
                </select>
                <input
                  type="number"
                  step="0.0001"
                  required
                  value={pQty}
                  onChange={(e) => setPQty(e.target.value)}
                  placeholder="Cantidad"
                  className="rounded-xl border border-slate-300 px-2.5 py-2 text-xs"
                />
                <input
                  type="number"
                  step="0.01"
                  required
                  value={pCost}
                  onChange={(e) => setPCost(e.target.value)}
                  placeholder="Costo unitario ($)"
                  className="rounded-xl border border-slate-300 px-2.5 py-2 text-xs"
                />
              </div>
              <button
                type="submit"
                className="px-4 py-2 rounded-xl text-xs font-extrabold bg-[var(--color-primary)] text-white cursor-pointer"
              >
                Registrar Compra e Ingresar Stock
              </button>
            </form>
          </div>

          <div className="bg-white border border-slate-200 rounded-2xl p-4 overflow-x-auto">
            <h4 className="font-bold text-xs uppercase text-slate-500 mb-2">
              Compras Recientes ({purchases.length})
            </h4>
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 uppercase text-slate-500">
                <tr>
                  <th className="p-2">Fecha</th>
                  <th className="p-2">Proveedor</th>
                  <th className="p-2">Comprobante</th>
                  <th className="p-2 text-right">Total</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {purchases.map((p) => (
                  <tr key={p.id}>
                    <td className="p-2">{new Date(p.created_at).toLocaleDateString("es-AR")}</td>
                    <td className="p-2 font-bold">{p.supplier_name}</td>
                    <td className="p-2">{p.invoice_number || "S/N"}</td>
                    <td className="p-2 text-right font-extrabold">{formatARS(p.total_amount)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* 2. CUENTAS CORRIENTES DE CLIENTES */}
      {subTab === "accounts" && (
        <div className="space-y-4">
          <form
            onSubmit={handleCreateAccount}
            className="bg-white border border-slate-200 rounded-2xl p-4 grid grid-cols-1 sm:grid-cols-5 gap-2 items-end"
          >
            <input
              required
              value={accName}
              onChange={(e) => setAccName(e.target.value.toUpperCase())}
              placeholder="NOMBRE DEL CLIENTE"
              className="rounded-xl border border-slate-300 px-3 py-2 text-xs uppercase"
            />
            <input
              value={accTaxId}
              onChange={(e) => setAccTaxId(e.target.value)}
              placeholder="DNI / CUIT"
              className="rounded-xl border border-slate-300 px-3 py-2 text-xs"
            />
            <input
              value={accPhone}
              onChange={(e) => setAccPhone(e.target.value)}
              placeholder="WhatsApp"
              className="rounded-xl border border-slate-300 px-3 py-2 text-xs"
            />
            <input
              type="number"
              step="0.01"
              value={accLimit}
              onChange={(e) => setAccLimit(e.target.value)}
              placeholder="Límite crédito ($)"
              className="rounded-xl border border-slate-300 px-3 py-2 text-xs"
            />
            <button
              type="submit"
              className="py-2 px-4 rounded-xl text-xs font-extrabold bg-[var(--color-primary)] text-white cursor-pointer"
            >
              + Alta Cliente
            </button>
          </form>

          <div className="bg-white border border-slate-200 rounded-2xl p-4 overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 uppercase text-slate-500">
                <tr>
                  <th className="p-2">Cliente</th>
                  <th className="p-2 text-right">Límite</th>
                  <th className="p-2 text-right">Saldo Adeudado</th>
                  <th className="p-2">Registrar Cargo / Pago</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {accounts.map((a) => (
                  <tr key={a.id}>
                    <td className="p-2">
                      <p className="font-bold">{a.full_name}</p>
                      <p className="text-[10px] text-slate-500">{a.tax_id || a.phone || "—"}</p>
                    </td>
                    <td className="p-2 text-right tabular-nums">{formatARS(a.credit_limit)}</td>
                    <td
                      className={`p-2 text-right font-extrabold tabular-nums ${
                        Number(a.current_balance) > 0 ? "text-red-600" : "text-emerald-700"
                      }`}
                    >
                      {formatARS(a.current_balance)}
                    </td>
                    <td className="p-2">
                      <div className="flex items-center gap-1.5">
                        <input
                          type="number"
                          step="0.01"
                          value={movAmount[a.id] || ""}
                          onChange={(e) =>
                            setMovAmount((prev) => ({ ...prev, [a.id]: e.target.value }))
                          }
                          placeholder="Importe $"
                          className="w-24 rounded-lg border border-slate-300 px-2 py-1 text-xs"
                        />
                        <button
                          type="button"
                          onClick={() => handleAccountMove(a.id, "CHARGE_SALE")}
                          className="px-2.5 py-1 rounded-lg bg-amber-100 hover:bg-amber-200 text-amber-900 font-bold cursor-pointer"
                        >
                          + Fiado
                        </button>
                        <button
                          type="button"
                          onClick={() => handleAccountMove(a.id, "PAYMENT_IN")}
                          className="px-2.5 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-bold cursor-pointer"
                        >
                          Cobrar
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

      {/* 3. FACTURACIÓN FISCAL AFIP / ARCA (2 PARTES CON INSTRUCTIVOS) */}
      {subTab === "afip" && (
        <div className="space-y-5">
          {/* DOS CONFIGURACIONES SEPARADAS CON SUS INSTRUCTIVOS */}
          <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
            {/* PARTE 1: CONFIGURACIÓN ARCA PARA FACTURACIÓN ELECTRÓNICA */}
            <form
              onSubmit={handleSaveAfipConfig}
              className="bg-white border-2 border-[#072083]/20 rounded-2xl p-5 space-y-3.5 shadow-xs"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <span className="inline-block px-2 py-0.5 rounded-full text-[10px] font-extrabold bg-[#072083]/10 text-[#072083] mb-1">
                    PARTE 1 · FACTURACIÓN ELECTRÓNICA (WSFEv1)
                  </span>
                  <h3 className="font-extrabold text-sm text-[var(--color-secondary)] flex items-center gap-1.5">
                    <FileSpreadsheet className="w-4 h-4 text-[var(--color-primary)]" />
                    Configuración de ARCA para Facturar
                  </h3>
                </div>
                <button
                  type="button"
                  onClick={() => setShowFeGuide((v) => !v)}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-bold bg-slate-100 hover:bg-slate-200 text-[#072083] cursor-pointer shrink-0"
                >
                  <BookOpen className="w-3.5 h-3.5" />
                  {showFeGuide ? "Ocultar instructivo" : "Ver instructivo"}
                </button>
              </div>

              {showFeGuide && (
                <div className="rounded-xl bg-blue-50/70 border border-blue-200 p-3 text-[11px] text-slate-700 space-y-1">
                  <p className="font-extrabold text-[#072083]">
                    Instructivo paso a paso — Habilitar Facturación Electrónica en ARCA:
                  </p>
                  <ol className="list-decimal list-inside space-y-1 leading-relaxed">
                    <li>
                      Ingresá a <strong>ARCA (afip.gob.ar)</strong> con tu CUIT y{" "}
                      <strong>Clave Fiscal (Nivel 3+)</strong>.
                    </li>
                    <li>
                      Entrá a <em>Administrador de Relaciones de Clave Fiscal</em> →{" "}
                      <strong>Adherir Servicio</strong> → ARCA → Servicios Interactivos →{" "}
                      <strong>Administración de Certificados Digitales</strong> (en pruebas usá{" "}
                      <em>WSASS</em>).
                    </li>
                    <li>
                      Generá tu clave privada (<code>.key</code>) y solicitud (<code>.csr</code>),
                      creá un <strong>Computador Fiscal (Alias)</strong> y descargá el certificado{" "}
                      <code>.crt</code>.
                    </li>
                    <li>
                      Volvé a <em>Administrador de Relaciones</em> → <strong>Nueva Relación</strong>{" "}
                      → ARCA → Web Services → <strong>Facturación Electrónica (wsfe)</strong> y
                      asocialo a tu Computador Fiscal.
                    </li>
                    <li>
                      En <em>Administración de Puntos de Venta</em>, creá un Punto de Venta con
                      sistema <strong>RECE para Aplicativo y Web Services</strong>.
                    </li>
                    <li>
                      Cargá aquí tu CUIT, Punto de Venta, <code>.crt</code> y <code>.key</code> (se
                      guardan cifrados).
                    </li>
                  </ol>
                </div>
              )}

              <div className="grid grid-cols-2 gap-2.5">
                <div>
                  <label className="block text-[11px] font-bold mb-1">CUIT del Comercio</label>
                  <input
                    required
                    maxLength={11}
                    value={cuit}
                    onChange={(e) => setCuit(e.target.value.replace(/\D/g, ""))}
                    placeholder="20123456789"
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs font-mono"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-bold mb-1">Punto de Venta (WS)</label>
                  <input
                    type="number"
                    min={1}
                    required
                    value={ptoVta}
                    onChange={(e) => setPtoVta(e.target.value)}
                    placeholder="1"
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-bold mb-1">Condición frente al IVA</label>
                  <select
                    value={ivaCond}
                    onChange={(e) =>
                      setIvaCond(
                        e.target.value as "RESPONSABLE_INSCRIPTO" | "MONOTRIBUTO" | "EXENTO"
                      )
                    }
                    className="w-full rounded-xl border border-slate-300 px-2.5 py-2 text-xs bg-white"
                  >
                    <option value="MONOTRIBUTO">MONOTRIBUTO</option>
                    <option value="RESPONSABLE_INSCRIPTO">RESPONSABLE INSCRIPTO</option>
                    <option value="EXENTO">EXENTO</option>
                  </select>
                </div>
                <div>
                  <label className="block text-[11px] font-bold mb-1">Ambiente Facturación</label>
                  <select
                    value={env}
                    onChange={(e) => setEnv(e.target.value as "HOMOLOGACION" | "PRODUCCION")}
                    className="w-full rounded-xl border border-slate-300 px-2.5 py-2 text-xs bg-white"
                  >
                    <option value="HOMOLOGACION">HOMOLOGACIÓN (Pruebas)</option>
                    <option value="PRODUCCION">PRODUCCIÓN (Real)</option>
                  </select>
                </div>
                <div className="col-span-2">
                  <label className="block text-[11px] font-bold mb-1">
                    Certificado Digital (.crt PEM) — opcional en Homologación
                  </label>
                  <textarea
                    rows={2}
                    value={feCertPem}
                    onChange={(e) => setFeCertPem(e.target.value)}
                    placeholder="-----BEGIN CERTIFICATE----- ..."
                    className="w-full rounded-xl border border-slate-300 px-3 py-1.5 text-[11px] font-mono"
                  />
                </div>
                <div className="col-span-2">
                  <label className="block text-[11px] font-bold mb-1">
                    Clave Privada (.key PEM) — se cifra con Fernet
                  </label>
                  <textarea
                    rows={2}
                    value={feKeyPem}
                    onChange={(e) => setFeKeyPem(e.target.value)}
                    placeholder="-----BEGIN PRIVATE KEY----- ..."
                    className="w-full rounded-xl border border-slate-300 px-3 py-1.5 text-[11px] font-mono"
                  />
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                <button
                  type="submit"
                  className="px-4 py-2 rounded-xl text-xs font-extrabold bg-[#072083] hover:bg-[#04134D] text-white cursor-pointer"
                >
                  Guardar Configuración de Facturación
                </button>
                {afipCfg && (
                  <span className="text-[11px] text-emerald-700 font-bold">
                    ✓ CUIT {afipCfg.cuit} · PV {afipCfg.punto_venta} · {afipCfg.environment}
                    {afipCfg.has_certificate ? " · Cert. cargado" : ""}
                  </span>
                )}
              </div>
            </form>

            {/* PARTE 2: CONFIGURACIÓN ARCA PARA BÚSQUEDA DE PROVEEDORES Y CONSULTA DE PADRÓN */}
            <form
              onSubmit={handleSavePadronConfig}
              className="bg-white border-2 border-[#F85B1A]/25 rounded-2xl p-5 space-y-3.5 shadow-xs"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <span className="inline-block px-2 py-0.5 rounded-full text-[10px] font-extrabold bg-[#F85B1A]/15 text-[#F85B1A] mb-1">
                    PARTE 2 · PADRÓN Y PROVEEDORES (WS_SR_PADRON)
                  </span>
                  <h3 className="font-extrabold text-sm text-[var(--color-secondary)] flex items-center gap-1.5">
                    <Search className="w-4 h-4 text-[var(--color-primary)]" />
                    Configuración para Búsqueda de Proveedores y Consulta
                  </h3>
                </div>
                <button
                  type="button"
                  onClick={() => setShowPadronGuide((v) => !v)}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-bold bg-orange-50 hover:bg-orange-100 text-[#F85B1A] cursor-pointer shrink-0"
                >
                  <BookOpen className="w-3.5 h-3.5" />
                  {showPadronGuide ? "Ocultar instructivo" : "Ver instructivo"}
                </button>
              </div>

              {showPadronGuide && (
                <div className="rounded-xl bg-amber-50/70 border border-amber-200 p-3 text-[11px] text-slate-700 space-y-1">
                  <p className="font-extrabold text-amber-900">
                    Instructivo paso a paso — Habilitar Búsqueda de Proveedores por CUIT en ARCA:
                  </p>
                  <ol className="list-decimal list-inside space-y-1 leading-relaxed">
                    <li>
                      Ingresá a <strong>ARCA</strong> con Clave Fiscal →{" "}
                      <em>Administrador de Relaciones de Clave Fiscal</em>.
                    </li>
                    <li>
                      Hacé clic en <strong>Nueva Relación</strong> → <strong>ARCA</strong> →{" "}
                      <strong>Web Services</strong>.
                    </li>
                    <li>
                      Elegí <strong>Consulta de Constancia de Inscripción</strong> (
                      <code>ws_sr_constancia_inscripcion</code>) o{" "}
                      <strong>Consulta de Padrón Alcance 5</strong> (<code>ws_sr_padron_a5</code>).
                    </li>
                    <li>
                      En <em>Representante</em>, seleccioná el{" "}
                      <strong>mismo Computador Fiscal (Alias)</strong> creado en la Parte 1 (o uno
                      exclusivo) y confirmá la delegación.
                    </li>
                    <li>
                      Activá el interruptor de abajo y guardá: al cargar un proveedor en{" "}
                      <strong>Compras</strong>, ingresá solo el CUIT y tocá{" "}
                      <strong>“Buscar en ARCA”</strong> para traer Razón Social, IVA y Domicilio.
                    </li>
                  </ol>
                </div>
              )}

              <div className="space-y-2.5">
                <label className="flex items-center gap-2 text-xs font-bold text-slate-800 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={padronEnabled}
                    onChange={(e) => setPadronEnabled(e.target.checked)}
                    className="accent-[var(--color-primary)] w-4 h-4"
                  />
                  Habilitar consulta automática de Proveedores y Clientes desde Padrón ARCA
                </label>

                <div className="grid grid-cols-2 gap-2.5">
                  <div>
                    <label className="block text-[11px] font-bold mb-1">Web Service Padrón</label>
                    <select
                      value={padronService}
                      onChange={(e) =>
                        setPadronService(
                          e.target.value as
                            | "ws_sr_constancia_inscripcion"
                            | "ws_sr_padron_a5"
                            | "ws_sr_padron_a13"
                        )
                      }
                      className="w-full rounded-xl border border-slate-300 px-2.5 py-2 text-xs bg-white"
                    >
                      <option value="ws_sr_constancia_inscripcion">
                        Constancia de Inscripción (Recomendado)
                      </option>
                      <option value="ws_sr_padron_a5">Padrón Alcance 5 (ws_sr_padron_a5)</option>
                      <option value="ws_sr_padron_a13">Padrón Alcance 13 (ws_sr_padron_a13)</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-[11px] font-bold mb-1">Ambiente Padrón</label>
                    <select
                      value={padronEnv}
                      onChange={(e) =>
                        setPadronEnv(e.target.value as "HOMOLOGACION" | "PRODUCCION")
                      }
                      className="w-full rounded-xl border border-slate-300 px-2.5 py-2 text-xs bg-white"
                    >
                      <option value="HOMOLOGACION">HOMOLOGACIÓN (Pruebas)</option>
                      <option value="PRODUCCION">PRODUCCIÓN (Real)</option>
                    </select>
                  </div>
                </div>

                <label className="flex items-center gap-2 text-xs font-semibold text-slate-700 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={padronUseSameCert}
                    onChange={(e) => setPadronUseSameCert(e.target.checked)}
                    className="accent-[var(--color-secondary)]"
                  />
                  Reutilizar el mismo Certificado Digital (.crt/.key) de Facturación Electrónica
                </label>

                {!padronUseSameCert && (
                  <div className="space-y-2">
                    <textarea
                      rows={2}
                      value={padronCertPem}
                      onChange={(e) => setPadronCertPem(e.target.value)}
                      placeholder="Certificado .crt exclusivo para Padrón ARCA..."
                      className="w-full rounded-xl border border-slate-300 px-3 py-1.5 text-[11px] font-mono"
                    />
                    <textarea
                      rows={2}
                      value={padronKeyPem}
                      onChange={(e) => setPadronKeyPem(e.target.value)}
                      placeholder="Clave Privada .key exclusiva para Padrón ARCA..."
                      className="w-full rounded-xl border border-slate-300 px-3 py-1.5 text-[11px] font-mono"
                    />
                  </div>
                )}
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                <button
                  type="submit"
                  className="px-4 py-2 rounded-xl text-xs font-extrabold bg-[#F85B1A] hover:bg-[#e04c10] text-white cursor-pointer"
                >
                  Guardar Configuración de Padrón
                </button>
                {afipCfg?.padron_enabled && (
                  <span className="text-[11px] text-emerald-700 font-bold">
                    ✓ Padrón activo ({afipCfg.padron_service} · {afipCfg.padron_environment})
                  </span>
                )}
              </div>

              {/* Probador rápido de consulta por CUIT */}
              <div className="pt-3 border-t border-slate-100 space-y-2">
                <p className="text-[11px] font-bold text-slate-600">
                  Probar búsqueda de proveedor por CUIT en ARCA:
                </p>
                <div className="flex gap-2">
                  <input
                    value={testCuit}
                    maxLength={11}
                    onChange={(e) => setTestCuit(e.target.value.replace(/\D/g, ""))}
                    placeholder="Ej. 30500010912"
                    className="flex-1 rounded-xl border border-slate-300 px-3 py-1.5 text-xs font-mono"
                  />
                  <button
                    type="button"
                    onClick={handleTestPadronLookup}
                    className="px-3 py-1.5 rounded-xl text-xs font-bold bg-slate-900 hover:bg-slate-800 text-white cursor-pointer"
                  >
                    Consultar CUIT
                  </button>
                </div>
                {testLookup && (
                  <div className="rounded-xl bg-emerald-50 border border-emerald-200 p-2.5 text-[11px] text-emerald-950 space-y-0.5">
                    <p className="font-extrabold">{testLookup.razon_social}</p>
                    <p>
                      CUIT: <span className="font-mono">{testLookup.cuit}</span> ·{" "}
                      {testLookup.condicion_iva} · Estado: <strong>{testLookup.estado_clave}</strong>
                    </p>
                    <p className="text-slate-600">
                      {testLookup.domicilio_fiscal} · {testLookup.localidad}, {testLookup.provincia}
                    </p>
                  </div>
                )}
              </div>
            </form>
          </div>

          {/* EMISOR DE COMPROBANTES FISCALES */}
          <form
            onSubmit={handleEmitInvoice}
            className="bg-white border border-slate-200 rounded-2xl p-4 space-y-3"
          >
            <h3 className="font-extrabold text-sm text-[var(--color-primary)]">
              Emitir Factura Electrónica (CAE + QR ARCA)
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-6 gap-2">
              <select
                value={invType}
                onChange={(e) => setInvType(e.target.value as "A" | "B" | "C")}
                className="rounded-xl border border-slate-300 px-2.5 py-2 text-xs bg-white"
              >
                <option value="C">Factura C</option>
                <option value="B">Factura B</option>
                <option value="A">Factura A</option>
              </select>
              <input
                value={invReceptor}
                onChange={(e) => setInvReceptor(e.target.value.toUpperCase())}
                placeholder="RECEPTOR"
                className="sm:col-span-2 rounded-xl border border-slate-300 px-3 py-2 text-xs uppercase"
              />
              <input
                type="number"
                step="0.01"
                required
                value={invTotal}
                onChange={(e) => setInvTotal(e.target.value)}
                placeholder="Importe total ($)"
                className="sm:col-span-2 rounded-xl border border-slate-300 px-3 py-2 text-xs"
              />
              <button
                type="submit"
                className="py-2 rounded-xl text-xs font-extrabold bg-[var(--color-primary)] text-white cursor-pointer"
              >
                Emitir CAE
              </button>
            </div>
          </form>

          <div className="bg-white border border-slate-200 rounded-2xl p-4 overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 uppercase text-slate-500">
                <tr>
                  <th className="p-2">Comprobante</th>
                  <th className="p-2">Receptor</th>
                  <th className="p-2 text-right">Total</th>
                  <th className="p-2">CAE / Vto</th>
                  <th className="p-2">QR ARCA</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {invoices.map((inv) => (
                  <tr key={inv.id}>
                    <td className="p-2 font-bold">
                      FC {inv.invoice_type} {String(inv.punto_venta).padStart(4, "0")}-
                      {String(inv.cbte_numero).padStart(8, "0")}
                    </td>
                    <td className="p-2">{inv.receptor_name}</td>
                    <td className="p-2 text-right font-extrabold">{formatARS(inv.total_amount)}</td>
                    <td className="p-2 font-mono text-[11px]">
                      {inv.cae} ({inv.cae_vto})
                    </td>
                    <td className="p-2">
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => printFiscalInvoice(merchant, inv)}
                          className="px-2.5 py-1 rounded-lg bg-[#072083] hover:bg-[#04134D] text-white font-bold cursor-pointer"
                        >
                          Imprimir Factura
                        </button>
                        <a
                          href={inv.qr_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="text-[var(--color-primary)] font-bold underline"
                        >
                          QR ARCA
                        </a>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
