"use client";

import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import type { Merchant, MpConfig } from "@/lib/types";

interface MpSetupTabProps {
  merchant: Merchant;
  mpConfig: MpConfig | null;
  onReload: (merchant: Merchant) => Promise<void>;
  onNotify: (msg: string) => void;
  onFail: (err: unknown) => void;
}

export default function MpSetupTab({
  merchant,
  mpConfig,
  onReload,
  onNotify,
  onFail,
}: MpSetupTabProps) {
  const [mpStoreId, setMpStoreId] = useState(mpConfig?.mp_store_id || "");
  const [mpPosId, setMpPosId] = useState(mpConfig?.mp_pos_id || "");
  const [mpQrExternalId, setMpQrExternalId] = useState(mpConfig?.mp_qr_external_id || "");
  const [mpPointDeviceId, setMpPointDeviceId] = useState(mpConfig?.point_devices?.[0]?.id || "");

  useEffect(() => {
    setMpStoreId(mpConfig?.mp_store_id || "");
    setMpPosId(mpConfig?.mp_pos_id || "");
    setMpQrExternalId(mpConfig?.mp_qr_external_id || "");
    setMpPointDeviceId(mpConfig?.point_devices?.[0]?.id || "");
  }, [mpConfig]);

  const handleSaveMpConfig = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch("/merchant/payments/mp/config", {
        method: "PATCH",
        merchantId: merchant.id,
        body: JSON.stringify({
          mp_store_id: mpStoreId || null,
          mp_pos_id: mpPosId || null,
          mp_qr_external_id: mpQrExternalId || null,
          point_devices: mpPointDeviceId ? [{ id: mpPointDeviceId, name: "POSNET Principal" }] : [],
          enable_dev_simulation: true,
        }),
      });
      onNotify("Configuración de Mercado Pago (QR y POSNET) guardada correctamente.");
      await onReload(merchant);
    } catch (err) {
      onFail(err);
    }
  };

  const handleOAuthLink = async () => {
    try {
      const oauth = await apiFetch<{ authorization_url: string; sandbox_mode: boolean }>(
        "/merchant/payments/mp/oauth/url",
        { merchantId: merchant.id }
      );
      if (oauth.sandbox_mode) {
        await apiFetch("/merchant/payments/mp/config", {
          method: "PATCH",
          merchantId: merchant.id,
          body: JSON.stringify({ enable_dev_simulation: true }),
        });
        onNotify("Cuenta Mercado Pago vinculada en modo desarrollo/sandbox.");
        await onReload(merchant);
      } else {
        window.open(oauth.authorization_url, "_blank", "noopener,noreferrer");
      }
    } catch (err) {
      onFail(err);
    }
  };

  return (
    <div className="space-y-5">
      <div className="bg-[var(--color-secondary)] text-white rounded-2xl p-5 space-y-1">
        <h2 className="text-lg font-extrabold">
          Configuración de Cuenta Mercado Pago, QR y POSNET
        </h2>
        <p className="text-xs text-blue-200">
          Seguí estas instrucciones para vincular tu cuenta de Mercado Pago y empezar a cobrar
          directo desde tu pantalla de ventas.
        </p>
      </div>

      {/* 3 Tarjetas de Instrucciones Paso a Paso */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-4 space-y-2.5 shadow-xs">
          <div className="w-9 h-9 rounded-xl bg-[#009EE3]/15 text-[#009EE3] flex items-center justify-center font-extrabold">
            1
          </div>
          <h3 className="font-extrabold text-sm text-[var(--color-secondary)]">
            Cómo configurar tu cuenta MP
          </h3>
          <ol className="text-xs text-slate-600 space-y-1.5 list-decimal pl-4">
            <li>
              Ingresá a tu cuenta de <strong>Mercado Pago</strong> (idealmente cuenta
              vendedor/comercio) y verificá tu identidad.
            </li>
            <li>
              Desde <strong>Tu negocio → Locales y cajas</strong> creá tu sucursal (copiá el{" "}
              <code className="bg-slate-100 px-1 rounded">Store ID</code>) y al menos una caja
              (copiá el <code className="bg-slate-100 px-1 rounded">POS ID</code>).
            </li>
            <li>
              Hacé clic en <strong>Vincular cuenta Mercado Pago</strong> abajo para autorizar el
              acceso seguro vía OAuth (nunca compartís tu contraseña).
            </li>
          </ol>
        </div>

        <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-4 space-y-2.5 shadow-xs">
          <div className="w-9 h-9 rounded-xl bg-[var(--color-primary)]/15 text-[var(--color-primary)] flex items-center justify-center font-extrabold">
            2
          </div>
          <h3 className="font-extrabold text-sm text-[var(--color-secondary)]">
            Cómo funciona el cobro por QR
          </h3>
          <ol className="text-xs text-slate-600 space-y-1.5 list-decimal pl-4">
            <li>
              Cargá el identificador externo de tu caja (
              <code className="bg-slate-100 px-1 rounded">QR External ID</code>) en el formulario de
              abajo.
            </li>
            <li>
              En la pestaña <strong>POS y Ventas</strong>, armá el carrito y elegí{" "}
              <strong>QR Mercado Pago</strong>.
            </li>
            <li>
              DondeCompro genera un <strong>QR dinámico con el monto exacto</strong>. Cuando el
              cliente escanea y paga, Mercado Pago avisa por webhook y la venta pasa a{" "}
              <strong>PAID</strong> automáticamente.
            </li>
          </ol>
        </div>

        <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-4 space-y-2.5 shadow-xs">
          <div className="w-9 h-9 rounded-xl bg-[var(--color-accent)]/25 text-amber-800 flex items-center justify-center font-extrabold">
            3
          </div>
          <h3 className="font-extrabold text-sm text-[var(--color-secondary)]">
            Cómo conectar POSNET / Point MP
          </h3>
          <ol className="text-xs text-slate-600 space-y-1.5 list-decimal pl-4">
            <li>
              Encendé tu lector <strong>Mercado Pago Point Smart / Pro</strong> conectado a Wi-Fi o
              4G con la misma cuenta MP.
            </li>
            <li>
              En la app de Mercado Pago → <strong>Point → Modo de operación</strong>, activá{" "}
              <strong>Modo Integrado (PDV)</strong>.
            </li>
            <li>
              Copiá el <strong>Device ID</strong> de la terminal (ej.{" "}
              <code className="bg-slate-100 px-1 rounded">PAX_A910__...</code>) abajo. Al cobrar en
              POS con <strong>POSNET / Point</strong>, el monto aparecerá directamente en la
              pantalla del lector.
            </li>
          </ol>
        </div>
      </div>

      {/* Formulario de Credenciales / Cajas / Dispositivo Point */}
      <form
        onSubmit={handleSaveMpConfig}
        className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-5 space-y-4 shadow-xs"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="font-bold text-sm text-[var(--color-secondary)]">
              Parámetros de Conexión de {merchant.business_name}
            </h3>
            <p className="text-xs text-[var(--color-text-muted)]">
              Estado actual:{" "}
              <strong className={mpConfig?.is_connected ? "text-emerald-600" : "text-amber-600"}>
                {mpConfig?.is_connected ? "Cuenta Conectada" : "Pendiente de vinculación"}
              </strong>
            </p>
          </div>
          <button
            type="button"
            onClick={handleOAuthLink}
            className="px-4 py-2 rounded-xl text-xs font-bold bg-[#009EE3] hover:bg-[#0082BC] text-white cursor-pointer"
          >
            Vincular cuenta Mercado Pago (OAuth)
          </button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="block text-xs font-semibold mb-1">Store ID (Sucursal MP)</label>
            <input
              value={mpStoreId}
              onChange={(e) => setMpStoreId(e.target.value)}
              placeholder="Ej: 47792478"
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">POS ID (Caja MP)</label>
            <input
              value={mpPosId}
              onChange={(e) => setMpPosId(e.target.value)}
              placeholder="Ej: 12345678"
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">
              QR External ID (Identificador externo de caja)
            </label>
            <input
              value={mpQrExternalId}
              onChange={(e) => setMpQrExternalId(e.target.value)}
              placeholder="Ej: CAJA_NQN_01"
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">POSNET / Point Device ID</label>
            <input
              value={mpPointDeviceId}
              onChange={(e) => setMpPointDeviceId(e.target.value)}
              placeholder="Ej: PAX_A910__SMARTPOS123"
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
            />
          </div>
        </div>

        <button
          type="submit"
          className="px-5 py-2.5 rounded-xl text-xs font-bold bg-[var(--color-primary)] hover:bg-[var(--color-primary-hover)] text-white cursor-pointer"
        >
          Guardar configuración de Mercado Pago
        </button>
      </form>
    </div>
  );
}
