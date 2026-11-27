"use client";

import { useCallback, useEffect, useState } from "react";
import { Building2, FileSpreadsheet, Receipt, Users } from "lucide-react";
import { useToast } from "@/components/ToastProvider";
import { apiFetch, formatARS } from "@/lib/api";
import type { MerchantProduct } from "@/lib/types";

interface ErpTabProps {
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
}

interface FiscalInvoiceItem {
  id: string;
  invoice_type: string;
  punto_venta: number;
  cbte_numero: number;
  receptor_name: string;
  total_amount: string;
  cae: string;
  cae_vto: string;
  qr_url: string;
  environment: string;
  created_at: string;
}

export default function ErpTab({ merchantId, products, onRefreshInventory }: ErpTabProps) {
  const { toastSuccess, toastError } = useToast();
  const [subTab, setSubTab] = useState<"purchases" | "accounts" | "afip">("purchases");

  // Compras a Proveedores
  const [suppliers, setSuppliers] = useState<SupplierItem[]>([]);
  const [purchases, setPurchases] = useState<PurchaseItem[]>([]);
  const [supName, setSupName] = useState("");
  const [supTaxId, setSupTaxId] = useState("");
  const [supPhone, setSupPhone] = useState("");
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

  // AFIP / ARCA
  const [afipCfg, setAfipCfg] = useState<AfipConfigItem | null>(null);
  const [invoices, setInvoices] = useState<FiscalInvoiceItem[]>([]);
  const [cuit, setCuit] = useState("20123456789");
  const [ptoVta, setPtoVta] = useState("1");
  const [ivaCond, setIvaCond] = useState<"RESPONSABLE_INSCRIPTO" | "MONOTRIBUTO" | "EXENTO">(
    "MONOTRIBUTO"
  );
  const [env, setEnv] = useState<"HOMOLOGACION" | "PRODUCCION">("HOMOLOGACION");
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
      }
    } catch (err) {
      toastError(err instanceof Error ? err.message : "Error cargando módulos ERP.");
    }
  }, [merchantId, pProductId, pSupplierId, products, toastError]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleCreateSupplier = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch("/tenant/suppliers", {
        method: "POST",
        merchantId,
        body: JSON.stringify({
          name: supName,
          tax_id: supTaxId || null,
          phone: supPhone || null,
        }),
      });
      setSupName("");
      setSupTaxId("");
      setSupPhone("");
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
        }),
      });
      toastSuccess("Configuración AFIP / ARCA guardada.");
      await loadAll();
    } catch (err) {
      toastError(err instanceof Error ? err.message : "Error guardando configuración ARCA.");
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
              <h3 className="font-extrabold text-sm text-[var(--color-secondary)]">
                Nuevo Proveedor
              </h3>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                <input
                  required
                  value={supName}
                  onChange={(e) => setSupName(e.target.value.toUpperCase())}
                  placeholder="RAZON SOCIAL / NOMBRE"
                  className="rounded-xl border border-slate-300 px-3 py-2 text-xs uppercase"
                />
                <input
                  value={supTaxId}
                  onChange={(e) => setSupTaxId(e.target.value)}
                  placeholder="CUIT (opcional)"
                  className="rounded-xl border border-slate-300 px-3 py-2 text-xs"
                />
                <input
                  value={supPhone}
                  onChange={(e) => setSupPhone(e.target.value)}
                  placeholder="Teléfono"
                  className="rounded-xl border border-slate-300 px-3 py-2 text-xs"
                />
              </div>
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

      {/* 3. FACTURACIÓN FISCAL AFIP / ARCA */}
      {subTab === "afip" && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <form
              onSubmit={handleSaveAfipConfig}
              className="bg-white border border-slate-200 rounded-2xl p-4 space-y-3"
            >
              <h3 className="font-extrabold text-sm text-[var(--color-secondary)] flex items-center gap-1.5">
                <FileSpreadsheet className="w-4 h-4" /> Configuración AFIP / ARCA
              </h3>
              <div className="grid grid-cols-2 gap-2">
                <input
                  required
                  maxLength={11}
                  value={cuit}
                  onChange={(e) => setCuit(e.target.value.replace(/\D/g, ""))}
                  placeholder="CUIT (11 dígitos)"
                  className="rounded-xl border border-slate-300 px-3 py-2 text-xs"
                />
                <input
                  type="number"
                  min={1}
                  required
                  value={ptoVta}
                  onChange={(e) => setPtoVta(e.target.value)}
                  placeholder="Punto de Venta"
                  className="rounded-xl border border-slate-300 px-3 py-2 text-xs"
                />
                <select
                  value={ivaCond}
                  onChange={(e) =>
                    setIvaCond(
                      e.target.value as "RESPONSABLE_INSCRIPTO" | "MONOTRIBUTO" | "EXENTO"
                    )
                  }
                  className="rounded-xl border border-slate-300 px-2.5 py-2 text-xs bg-white"
                >
                  <option value="MONOTRIBUTO">MONOTRIBUTO</option>
                  <option value="RESPONSABLE_INSCRIPTO">RESPONSABLE INSCRIPTO</option>
                  <option value="EXENTO">EXENTO</option>
                </select>
                <select
                  value={env}
                  onChange={(e) => setEnv(e.target.value as "HOMOLOGACION" | "PRODUCCION")}
                  className="rounded-xl border border-slate-300 px-2.5 py-2 text-xs bg-white"
                >
                  <option value="HOMOLOGACION">HOMOLOGACIÓN (Pruebas)</option>
                  <option value="PRODUCCION">PRODUCCIÓN</option>
                </select>
              </div>
              <button
                type="submit"
                className="px-4 py-2 rounded-xl text-xs font-extrabold bg-[var(--color-secondary)] text-white cursor-pointer"
              >
                Guardar Configuración Fiscal
              </button>
              {afipCfg && (
                <p className="text-[11px] text-emerald-700 font-semibold">
                  Activo: CUIT {afipCfg.cuit} · PV {afipCfg.punto_venta} · {afipCfg.environment}
                </p>
              )}
            </form>

            <form
              onSubmit={handleEmitInvoice}
              className="bg-white border border-slate-200 rounded-2xl p-4 space-y-3"
            >
              <h3 className="font-extrabold text-sm text-[var(--color-primary)]">
                Emitir Factura Electrónica (CAE + QR ARCA)
              </h3>
              <div className="grid grid-cols-3 gap-2">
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
                  className="col-span-2 rounded-xl border border-slate-300 px-3 py-2 text-xs uppercase"
                />
                <input
                  type="number"
                  step="0.01"
                  required
                  value={invTotal}
                  onChange={(e) => setInvTotal(e.target.value)}
                  placeholder="Importe total ($)"
                  className="col-span-2 rounded-xl border border-slate-300 px-3 py-2 text-xs"
                />
                <button
                  type="submit"
                  className="py-2 rounded-xl text-xs font-extrabold bg-[var(--color-primary)] text-white cursor-pointer"
                >
                  Emitir CAE
                </button>
              </div>
            </form>
          </div>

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
                      <a
                        href={inv.qr_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="text-[var(--color-primary)] font-bold underline"
                      >
                        Ver QR Oficial
                      </a>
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
