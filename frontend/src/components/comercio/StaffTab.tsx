"use client";

import { useState } from "react";
import { apiFetch } from "@/lib/api";
import type { Merchant, StaffListResponse } from "@/lib/types";

interface StaffTabProps {
  merchant: Merchant;
  staffData: StaffListResponse | null;
  onReload: (merchant: Merchant) => Promise<void>;
  onToggleEarningsVisibility: (
    field: "vendedor_can_see_daily_earnings" | "vendedor_can_see_monthly_earnings",
    nextVal: boolean
  ) => Promise<void>;
  onRequestDeleteStaff: (memberId: string) => void;
  onNotify: (msg: string) => void;
  onFail: (err: unknown) => void;
}

export default function StaffTab({
  merchant,
  staffData,
  onReload,
  onToggleEarningsVisibility,
  onRequestDeleteStaff,
  onNotify,
  onFail,
}: StaffTabProps) {
  const [staffName, setStaffName] = useState("");
  const [staffEmail, setStaffEmail] = useState("");
  const [staffPassword, setStaffPassword] = useState("");
  const [staffPhone, setStaffPhone] = useState("");
  const [staffRole, setStaffRole] = useState<"SUPERVISOR" | "VENDEDOR">("VENDEDOR");

  const handleCreateStaff = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch("/merchants/current/staff", {
        method: "POST",
        merchantId: merchant.id,
        body: JSON.stringify({
          full_name: staffName,
          email: staffEmail,
          password: staffPassword,
          phone: staffPhone || null,
          role: staffRole,
        }),
      });
      setStaffName("");
      setStaffEmail("");
      setStaffPassword("");
      setStaffPhone("");
      setStaffRole("VENDEDOR");
      onNotify(
        `Sub-usuario creado con perfil ${staffRole}. Ya puede ingresar con su correo y clave.`
      );
      await onReload(merchant);
    } catch (err) {
      onFail(err);
    }
  };

  const handleToggleStaff = async (
    memberId: string,
    payload: { role?: string; is_active?: boolean }
  ) => {
    try {
      await apiFetch(`/merchants/current/staff/${memberId}`, {
        method: "PATCH",
        merchantId: merchant.id,
        body: JSON.stringify(payload),
      });
      onNotify("Sub-usuario actualizado.");
      await onReload(merchant);
    } catch (err) {
      onFail(err);
    }
  };

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-4 shadow-xs">
          <p className="text-xs text-[var(--color-text-muted)]">Sub-usuarios activos</p>
          <p className="text-2xl font-extrabold text-[var(--color-secondary)] mt-1">
            {staffData?.used_subusers ?? 0} / {staffData?.max_subusers ?? 6}
          </p>
          <p className="text-[11px] text-slate-500 mt-0.5">
            Podés administrar hasta 6 sub-usuarios en tu comercio.
          </p>
        </div>
        <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-4 shadow-xs">
          <p className="text-xs text-[var(--color-text-muted)]">Cupo de Supervisor</p>
          <p className="text-2xl font-extrabold text-[var(--color-primary)] mt-1">
            {staffData?.used_supervisors ?? 0} / {staffData?.max_supervisors ?? 1}
          </p>
          <p className="text-[11px] text-slate-500 mt-0.5">
            1 Supervisor (acceso total) y los demás como Vendedores (Caja diaria).
          </p>
        </div>
      </div>

      {/* Permisos de Visibilidad de Ganancias para Vendedores */}
      <div className="bg-[var(--color-surface)] border-2 border-[var(--color-secondary)]/15 rounded-2xl p-4 shadow-xs space-y-2.5">
        <div>
          <h3 className="font-extrabold text-sm text-[var(--color-secondary)]">
            Visibilidad de Ganancias para usuarios Vendedor
          </h3>
          <p className="text-xs text-[var(--color-text-muted)]">
            Elegí qué indicadores pueden ver los Vendedores en la barra superior de su pantalla de
            caja diaria.
          </p>
        </div>
        <div className="flex flex-wrap gap-5 pt-1">
          <label className="inline-flex items-center gap-2 text-xs font-bold text-slate-800 cursor-pointer">
            <input
              type="checkbox"
              checked={merchant.vendedor_can_see_daily_earnings}
              onChange={(e) =>
                onToggleEarningsVisibility("vendedor_can_see_daily_earnings", e.target.checked)
              }
              className="w-4 h-4 accent-[var(--color-primary)]"
            />
            Mostrar Ganancia del Día a Vendedores
          </label>
          <label className="inline-flex items-center gap-2 text-xs font-bold text-slate-800 cursor-pointer">
            <input
              type="checkbox"
              checked={merchant.vendedor_can_see_monthly_earnings}
              onChange={(e) =>
                onToggleEarningsVisibility("vendedor_can_see_monthly_earnings", e.target.checked)
              }
              className="w-4 h-4 accent-[var(--color-secondary)]"
            />
            Mostrar Ganancia del Mes a Vendedores
          </label>
        </div>
      </div>

      <form
        onSubmit={handleCreateStaff}
        className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-5 shadow-xs space-y-4"
      >
        <div>
          <h3 className="font-extrabold text-sm text-[var(--color-secondary)]">
            Crear nuevo sub-usuario
          </h3>
          <p className="text-xs text-[var(--color-text-muted)]">
            El perfil <strong>Supervisor</strong> administra todo el comercio; el perfil{" "}
            <strong>Vendedor</strong> abre una interfaz diaria solo para vender, ver Caja $, cargar
            stock y consultar artículos.
          </p>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-3">
          <input
            required
            value={staffName}
            onChange={(e) => setStaffName(e.target.value)}
            placeholder="Nombre y apellido"
            className="rounded-xl border border-slate-300 px-3 py-2 text-xs"
          />
          <input
            type="email"
            required
            value={staffEmail}
            onChange={(e) => setStaffEmail(e.target.value)}
            placeholder="Email de acceso"
            className="rounded-xl border border-slate-300 px-3 py-2 text-xs"
          />
          <input
            type="password"
            required
            minLength={8}
            value={staffPassword}
            onChange={(e) => setStaffPassword(e.target.value)}
            placeholder="Contraseña (mín. 8 caracteres)"
            className="rounded-xl border border-slate-300 px-3 py-2 text-xs"
          />
          <input
            value={staffPhone}
            onChange={(e) => setStaffPhone(e.target.value)}
            placeholder="Teléfono (opcional)"
            className="rounded-xl border border-slate-300 px-3 py-2 text-xs"
          />
          <select
            value={staffRole}
            onChange={(e) => setStaffRole(e.target.value as "SUPERVISOR" | "VENDEDOR")}
            className="rounded-xl border border-slate-300 px-3 py-2 text-xs font-semibold"
          >
            <option value="VENDEDOR">Vendedor (Ventas, Caja $, Stock y Artículos)</option>
            <option value="SUPERVISOR" disabled={(staffData?.used_supervisors ?? 0) >= 1}>
              Supervisor (Administra todo el Comercio — máx. 1)
            </option>
          </select>
          <button
            type="submit"
            disabled={(staffData?.used_subusers ?? 0) >= 6}
            className="py-2 px-4 rounded-xl text-xs font-bold bg-[var(--color-primary)] hover:bg-[var(--color-primary-hover)] text-white disabled:opacity-40 cursor-pointer"
          >
            + Crear sub-usuario
          </button>
        </div>
      </form>

      <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl p-5 shadow-xs space-y-3">
        <h3 className="font-bold text-sm">Equipo registrado ({staffData?.members.length ?? 0})</h3>
        {!staffData || staffData.members.length === 0 ? (
          <p className="text-xs text-[var(--color-text-muted)]">
            Todavía no creaste sub-usuarios para {merchant.business_name}.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 text-slate-500 uppercase">
                <tr>
                  <th className="p-2.5">Usuario</th>
                  <th className="p-2.5">Perfil</th>
                  <th className="p-2.5">Estado</th>
                  <th className="p-2.5">Acciones</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {staffData.members.map((m) => (
                  <tr key={m.id}>
                    <td className="p-2.5">
                      <p className="font-bold">{m.full_name}</p>
                      <p className="text-[11px] text-slate-500">{m.email}</p>
                    </td>
                    <td className="p-2.5">
                      <span
                        className={`px-2 py-0.5 rounded-full font-bold text-[10px] ${
                          m.role === "SUPERVISOR"
                            ? "bg-[var(--color-secondary)] text-white"
                            : "bg-orange-100 text-[var(--color-primary)]"
                        }`}
                      >
                        {m.role}
                      </span>
                    </td>
                    <td className="p-2.5">
                      <span
                        className={`px-2 py-0.5 rounded-full font-bold text-[10px] ${
                          m.is_active
                            ? "bg-emerald-100 text-emerald-700"
                            : "bg-slate-200 text-slate-600"
                        }`}
                      >
                        {m.is_active ? "Activo" : "Inactivo"}
                      </span>
                    </td>
                    <td className="p-2.5">
                      <div className="flex flex-wrap gap-1.5">
                        <button
                          type="button"
                          onClick={() =>
                            handleToggleStaff(m.id, {
                              role: m.role === "SUPERVISOR" ? "VENDEDOR" : "SUPERVISOR",
                            })
                          }
                          className="px-2 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 font-semibold cursor-pointer"
                        >
                          Pasar a {m.role === "SUPERVISOR" ? "Vendedor" : "Supervisor"}
                        </button>
                        <button
                          type="button"
                          onClick={() => handleToggleStaff(m.id, { is_active: !m.is_active })}
                          className="px-2 py-1 rounded-lg bg-blue-50 hover:bg-blue-100 text-[var(--color-secondary)] font-semibold cursor-pointer"
                        >
                          {m.is_active ? "Desactivar" : "Reactivar"}
                        </button>
                        <button
                          type="button"
                          onClick={() => onRequestDeleteStaff(m.id)}
                          className="px-2 py-1 rounded-lg bg-red-50 hover:bg-red-100 text-red-600 font-semibold cursor-pointer"
                        >
                          Eliminar
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
