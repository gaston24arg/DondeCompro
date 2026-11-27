"use client";

import { useCallback, useEffect, useState } from "react";
import {
  CheckCircle2,
  DatabaseBackup,
  History,
  Image as ImageIcon,
  KeyRound,
  RotateCcw,
  ShieldAlert,
  Store,
  Trash2,
  Users,
} from "lucide-react";
import SystemAlertBox from "@/components/SystemAlertBox";
import { useToast } from "@/components/ToastProvider";
import { API_URL, apiFetch, getToken } from "@/lib/api";
import { resolveMediaUrl } from "@/lib/receipt";

interface VitalConfigItem {
  key: string;
  title: string;
  category: string;
  configured: boolean;
  env_vars: string[];
  description: string;
}

interface AuditHistoryItem {
  id: string;
  table_name: string;
  record_id: string;
  action: string;
  previous_data: Record<string, unknown> | null;
  new_data: Record<string, unknown> | null;
  changed_fields: string[] | null;
  user_email: string | null;
  reverted: boolean;
  created_at: string;
}

interface AdminUserDetail {
  id: string;
  email: string;
  full_name: string;
  phone: string | null;
  global_role: string;
  auth_provider: string;
  email_verified: boolean;
  is_active: boolean;
  last_login_at: string | null;
  created_at: string;
  merchants: {
    merchant_id: string;
    business_name: string;
    role: string;
    sub_users: {
      user_id: string;
      full_name: string;
      email: string;
      role: string;
      is_active: boolean;
    }[];
  }[];
}

interface SystemAdminTabProps {
  initialSection?: "vital" | "clients" | "merchants_users" | "audit";
}

export default function SystemAdminTab({ initialSection = "vital" }: SystemAdminTabProps) {
  const { toastSuccess, toastError } = useToast();
  const [section, setSection] = useState<"vital" | "clients" | "merchants_users" | "audit">(
    initialSection
  );

  // Configuraciones Vitales + Logo DC
  const [vitalItems, setVitalItems] = useState<VitalConfigItem[]>([]);
  const [branding, setBranding] = useState<{
    company_name: string;
    logo_url: string | null;
  }>({ company_name: "DondeCompro", logo_url: null });
  const [uploadingLogo, setUploadingLogo] = useState(false);

  // Usuarios Clientes y Usuarios Comercio
  const [clients, setClients] = useState<AdminUserDetail[]>([]);
  const [merchantUsers, setMerchantUsers] = useState<AdminUserDetail[]>([]);
  const [userSearch, setUserSearch] = useState("");
  const [editingUser, setEditingUser] = useState<AdminUserDetail | null>(null);
  const [editName, setEditName] = useState("");
  const [editPhone, setEditPhone] = useState("");
  const [editActive, setEditActive] = useState(true);

  // Historial + Deshacer
  const [audits, setAudits] = useState<AuditHistoryItem[]>([]);
  const [tableFilter, setTableFilter] = useState("");

  const loadAll = useCallback(async () => {
    try {
      const [vit, br, cli, mer, aud] = await Promise.all([
        apiFetch<VitalConfigItem[]>("/admin/vital-config", { merchantId: null }),
        apiFetch<{ company_name: string; logo_url: string | null }>("/system/branding", {
          auth: false,
          merchantId: null,
        }),
        apiFetch<AdminUserDetail[]>("/admin/users?segment=CLIENTS", { merchantId: null }),
        apiFetch<AdminUserDetail[]>("/admin/users?segment=MERCHANTS", { merchantId: null }),
        apiFetch<AuditHistoryItem[]>(
          `/admin/audit-history${tableFilter ? `?table_name=${tableFilter}` : ""}`,
          { merchantId: null }
        ),
      ]);
      setVitalItems(vit);
      setBranding(br);
      setClients(cli);
      setMerchantUsers(mer);
      setAudits(aud);
    } catch (err) {
      toastError(err instanceof Error ? err.message : "Error cargando administración del sistema.");
    }
  }, [tableFilter, toastError]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleUploadDcLogo = async (file: File | null) => {
    if (!file) return;
    setUploadingLogo(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const token = getToken();
      const res = await fetch(`${API_URL}/admin/system/branding/logo`, {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        body: fd,
      });
      if (!res.ok) {
        const b = (await res.json().catch(() => null)) as { detail?: string } | null;
        throw new Error(b?.detail || "No se pudo actualizar el Logo del Sistema DC.");
      }
      toastSuccess("Logo del Sistema DC y favicon del navegador actualizados.");
      window.dispatchEvent(new Event("dc-branding-change"));
      await loadAll();
    } catch (err) {
      toastError(err instanceof Error ? err.message : "Error subiendo logo DC.");
    } finally {
      setUploadingLogo(false);
    }
  };

  const handleResetPassword = async (u: AdminUserDetail) => {
    try {
      const res = await apiFetch<{ message: string; dev_verification_code?: string | null }>(
        `/admin/users/${u.id}/reset-password`,
        { method: "POST", merchantId: null }
      );
      toastSuccess(
        res.dev_verification_code
          ? `${res.message} (Código dev: ${res.dev_verification_code})`
          : res.message
      );
      await loadAll();
    } catch (err) {
      toastError(err instanceof Error ? err.message : "Error enviando reseteo de contraseña.");
    }
  };

  const handleSaveUserEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingUser) return;
    try {
      await apiFetch(`/admin/users/${editingUser.id}`, {
        method: "PATCH",
        merchantId: null,
        body: JSON.stringify({
          full_name: editName.trim(),
          phone: editPhone.trim() || null,
          is_active: editActive,
        }),
      });
      setEditingUser(null);
      toastSuccess("Usuario actualizado (registrado en Historial con opción Deshacer).");
      await loadAll();
    } catch (err) {
      toastError(err instanceof Error ? err.message : "Error actualizando usuario.");
    }
  };

  const handleDeactivateUser = async (u: AdminUserDetail) => {
    try {
      await apiFetch(`/admin/users/${u.id}`, { method: "DELETE", merchantId: null });
      toastSuccess(`Usuario ${u.email} desactivado (reversible en Historial).`);
      await loadAll();
    } catch (err) {
      toastError(err instanceof Error ? err.message : "Error desactivando usuario.");
    }
  };

  const handleRevertAudit = async (auditId: string) => {
    try {
      await apiFetch(`/admin/audit-history/${auditId}/revert`, {
        method: "POST",
        merchantId: null,
      });
      toastSuccess("Modificación revertida al estado anterior correctamente.");
      window.dispatchEvent(new Event("dc-branding-change"));
      await loadAll();
    } catch (err) {
      toastError(err instanceof Error ? err.message : "No se pudo revertir el cambio.");
    }
  };

  const handleDownloadBackup = async () => {
    try {
      const token = getToken();
      const res = await fetch(`${API_URL}/admin/backup/export`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!res.ok) throw new Error("Error generando copia de seguridad.");
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `backup_dondecompro_${new Date().toISOString().slice(0, 10)}.json`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      toastSuccess("Copia de seguridad descargada correctamente.");
    } catch (err) {
      toastError(err instanceof Error ? err.message : "No se pudo descargar el backup.");
    }
  };

  const missingVitalCount = vitalItems.filter((v) => !v.configured).length;
  const activeUsersList = section === "clients" ? clients : merchantUsers;
  const filteredUsers = activeUsersList.filter(
    (u) =>
      !userSearch.trim() ||
      u.full_name.toLowerCase().includes(userSearch.toLowerCase()) ||
      u.email.toLowerCase().includes(userSearch.toLowerCase())
  );

  return (
    <div className="space-y-5">
      {/* Sub-pestañas del Sistema */}
      <div className="flex flex-wrap gap-2 bg-white border border-slate-200 p-1.5 rounded-2xl shadow-2xs">
        {(
          [
            {
              id: "vital",
              label: `Configuraciones Vitales y Logo DC${missingVitalCount > 0 ? ` (${missingVitalCount} pend.)` : ""}`,
              icon: ShieldAlert,
            },
            { id: "clients", label: `Usuarios Clientes (${clients.length})`, icon: Users },
            {
              id: "merchants_users",
              label: `Usuarios Comercio (${merchantUsers.length})`,
              icon: Store,
            },
            { id: "audit", label: `Historial y Backup (${audits.length})`, icon: History },
          ] as const
        ).map((t) => {
          const Icon = t.icon;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => setSection(t.id)}
              className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-extrabold cursor-pointer transition-colors ${
                section === t.id
                  ? "bg-[#072083] text-white"
                  : "text-slate-600 hover:bg-slate-100"
              }`}
            >
              <Icon className="w-4 h-4" />
              {t.label}
            </button>
          );
        })}
      </div>

      {/* 1. CONFIGURACIONES VITALES DEL SISTEMA + LOGO DC */}
      {section === "vital" && (
        <div className="space-y-4">
          {missingVitalCount > 0 && (
            <SystemAlertBox
              variant="warning"
              title={`Faltan ${missingVitalCount} configuraciones vitales para Producción`}
              description="Antes de publicar DondeCompro en producción, completá las variables de entorno pendientes en tu servidor (.env) para habilitar OAuth real, Mercado Pago, SMTP, Maps/Vision y Storage persistente."
              hint="Revisá cada tarjeta en amarillo de la lista inferior."
            />
          )}

          {/* Logo del Sistema DC */}
          <div className="bg-white border-2 border-[#072083]/15 rounded-2xl p-5 flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-4">
              {branding.logo_url ? (
                <img
                  src={resolveMediaUrl(branding.logo_url) || ""}
                  alt="Logo DC"
                  className="w-16 h-16 rounded-2xl object-contain border border-slate-200 p-1.5 bg-white"
                />
              ) : (
                <div className="w-16 h-16 rounded-2xl bg-[#072083] text-white flex items-center justify-center font-black text-xl">
                  DC
                </div>
              )}
              <div>
                <h3 className="font-extrabold text-sm text-[#072083] flex items-center gap-1.5">
                  <ImageIcon className="w-4 h-4 text-[#F85B1A]" />
                  Logo del Sistema DC (DondeCompro)
                </h3>
                <p className="text-xs text-slate-500 max-w-xl">
                  Esta imagen se muestra automáticamente en la barra principal, en el centro de las
                  pantallas de error y como icono (favicon) en la miniatura del navegador.
                </p>
              </div>
            </div>
            <label className="px-4 py-2 rounded-xl text-xs font-extrabold bg-[#F85B1A] hover:bg-[#e04c10] text-white cursor-pointer">
              {uploadingLogo ? "Subiendo..." : "Cambiar Logo del Sistema DC"}
              <input
                type="file"
                accept="image/jpeg,image/png,image/webp"
                className="hidden"
                onChange={(e) => handleUploadDcLogo(e.target.files?.[0] || null)}
              />
            </label>
          </div>

          {/* Checklist de Configuraciones Vitales */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {vitalItems.map((item) => (
              <div
                key={item.key}
                className={`rounded-2xl border-2 p-4 space-y-2 ${
                  item.configured
                    ? "bg-emerald-50/40 border-emerald-200"
                    : "bg-amber-50/50 border-amber-300"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <span className="text-[10px] font-bold uppercase text-slate-500">
                      {item.category}
                    </span>
                    <h4 className="font-extrabold text-sm text-[#072083]">{item.title}</h4>
                  </div>
                  <span
                    className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[10px] font-extrabold ${
                      item.configured
                        ? "bg-emerald-100 text-emerald-800"
                        : "bg-[#F5B700]/30 text-amber-950"
                    }`}
                  >
                    {item.configured ? (
                      <>
                        <CheckCircle2 className="w-3 h-3" /> Configurado
                      </>
                    ) : (
                      "Pendiente en .env"
                    )}
                  </span>
                </div>
                <p className="text-xs text-slate-600">{item.description}</p>
                <div className="flex flex-wrap gap-1 pt-1">
                  {item.env_vars.map((v) => (
                    <code
                      key={v}
                      className="px-2 py-0.5 rounded bg-white border border-slate-200 text-[10px] font-mono text-slate-700"
                    >
                      {v}
                    </code>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* 2 y 3. USUARIOS CLIENTES / USUARIOS COMERCIO */}
      {(section === "clients" || section === "merchants_users") && (
        <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="font-extrabold text-sm text-[#072083]">
                {section === "clients"
                  ? "Administración de Usuarios Clientes (Consumidores)"
                  : "Administración de Usuarios Comercio (Titulares y Sub-usuarios)"}
              </h3>
              <p className="text-xs text-slate-500">
                Consultá última conexión, perfil, sub-usuarios, enviá reseteo de clave al correo o
                modificá/desactivá cuentas.
              </p>
            </div>
            <input
              value={userSearch}
              onChange={(e) => setUserSearch(e.target.value)}
              placeholder="Buscar por nombre o email..."
              className="rounded-xl border border-slate-300 px-3 py-1.5 text-xs w-64"
            />
          </div>

          {editingUser && (
            <form
              onSubmit={handleSaveUserEdit}
              className="rounded-xl bg-blue-50 border border-blue-200 p-4 grid grid-cols-1 sm:grid-cols-4 gap-2.5 items-end"
            >
              <div>
                <label className="block text-[11px] font-bold mb-1">Nombre completo</label>
                <input
                  required
                  value={editName}
                  onChange={(e) => setEditName(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                />
              </div>
              <div>
                <label className="block text-[11px] font-bold mb-1">Teléfono</label>
                <input
                  value={editPhone}
                  onChange={(e) => setEditPhone(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                />
              </div>
              <label className="flex items-center gap-2 text-xs font-bold py-1.5">
                <input
                  type="checkbox"
                  checked={editActive}
                  onChange={(e) => setEditActive(e.target.checked)}
                />
                Cuenta activa
              </label>
              <div className="flex gap-2">
                <button
                  type="submit"
                  className="px-3 py-1.5 rounded-lg bg-[#072083] text-white text-xs font-bold cursor-pointer"
                >
                  Guardar
                </button>
                <button
                  type="button"
                  onClick={() => setEditingUser(null)}
                  className="px-3 py-1.5 rounded-lg bg-white border border-slate-300 text-xs font-bold cursor-pointer"
                >
                  Cancelar
                </button>
              </div>
            </form>
          )}

          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 uppercase text-slate-500">
                <tr>
                  <th className="p-2.5">Usuario / Perfil</th>
                  <th className="p-2.5">Última Conexión</th>
                  {section === "merchants_users" && <th className="p-2.5">Comercios y Sub-usuarios</th>}
                  <th className="p-2.5">Estado</th>
                  <th className="p-2.5">Acciones</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredUsers.map((u) => (
                  <tr key={u.id} className={!u.is_active ? "bg-red-50/40" : ""}>
                    <td className="p-2.5">
                      <p className="font-bold text-slate-900">{u.full_name}</p>
                      <p className="text-[11px] text-slate-500">
                        {u.email} · {u.auth_provider}
                      </p>
                    </td>
                    <td className="p-2.5 whitespace-nowrap tabular-nums text-slate-600">
                      {u.last_login_at
                        ? new Date(u.last_login_at).toLocaleString("es-AR")
                        : "Sin ingresos recientes"}
                    </td>
                    {section === "merchants_users" && (
                      <td className="p-2.5 space-y-1">
                        {u.merchants.length === 0 ? (
                          <span className="text-slate-400">Sin comercio asignado</span>
                        ) : (
                          u.merchants.map((m) => (
                            <div key={m.merchant_id} className="text-[11px]">
                              <span className="font-bold text-[#072083]">{m.business_name}</span>{" "}
                              <span className="text-slate-500">({m.role})</span>
                              {m.sub_users.length > 0 && (
                                <p className="text-[10px] text-slate-500">
                                  Sub-usuarios:{" "}
                                  {m.sub_users.map((s) => `${s.full_name} [${s.role}]`).join(", ")}
                                </p>
                              )}
                            </div>
                          ))
                        )}
                      </td>
                    )}
                    <td className="p-2.5">
                      <span
                        className={`px-2 py-0.5 rounded-full font-bold text-[10px] ${
                          u.is_active
                            ? "bg-emerald-100 text-emerald-700"
                            : "bg-red-100 text-red-700"
                        }`}
                      >
                        {u.is_active ? "Activo" : "Inactivo"}
                      </span>
                    </td>
                    <td className="p-2.5">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => {
                            setEditingUser(u);
                            setEditName(u.full_name);
                            setEditPhone(u.phone || "");
                            setEditActive(u.is_active);
                          }}
                          className="px-2 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 font-bold cursor-pointer"
                        >
                          Editar
                        </button>
                        <button
                          type="button"
                          onClick={() => handleResetPassword(u)}
                          className="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-amber-100 hover:bg-amber-200 text-amber-900 font-bold cursor-pointer"
                        >
                          <KeyRound className="w-3 h-3" /> Reset Clave
                        </button>
                        {u.is_active && (
                          <button
                            type="button"
                            onClick={() => handleDeactivateUser(u)}
                            className="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-red-50 hover:bg-red-100 text-red-600 font-bold cursor-pointer"
                          >
                            <Trash2 className="w-3 h-3" /> Baja
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* 4. HISTORIAL DE MODIFICACIONES + BOTÓN DESHACER + BACKUP */}
      {section === "audit" && (
        <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="font-extrabold text-sm text-[#072083]">
                Historial de Modificaciones y Copia de Seguridad
              </h3>
              <p className="text-xs text-slate-500">
                Cada cambio guarda estado anterior y nuevo, tabla, usuario y fecha/hora, con
                reversión en 1 clic.
              </p>
            </div>
            <div className="flex items-center gap-2">
              <select
                value={tableFilter}
                onChange={(e) => setTableFilter(e.target.value)}
                className="rounded-xl border border-slate-300 px-3 py-1.5 text-xs bg-white"
              >
                <option value="">Tabla: TODAS</option>
                <option value="users">users</option>
                <option value="merchants">merchants</option>
                <option value="system_branding_config">system_branding_config</option>
              </select>
              <button
                type="button"
                onClick={handleDownloadBackup}
                className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl text-xs font-extrabold bg-[#072083] hover:bg-[#04134D] text-white cursor-pointer"
              >
                <DatabaseBackup className="w-4 h-4" />
                Descargar Copia de Seguridad (JSON)
              </button>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 uppercase text-slate-500">
                <tr>
                  <th className="p-2.5">Fecha y Hora</th>
                  <th className="p-2.5">Tabla / Acción</th>
                  <th className="p-2.5">Usuario</th>
                  <th className="p-2.5">Anterior → Nuevo</th>
                  <th className="p-2.5">Deshacer</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {audits.length === 0 && (
                  <tr>
                    <td colSpan={5} className="p-6 text-center text-slate-400">
                      Aún no hay modificaciones registradas en el historial.
                    </td>
                  </tr>
                )}
                {audits.map((a) => (
                  <tr key={a.id} className={a.reverted ? "bg-slate-50 opacity-70" : ""}>
                    <td className="p-2.5 whitespace-nowrap tabular-nums">
                      {new Date(a.created_at).toLocaleString("es-AR")}
                    </td>
                    <td className="p-2.5">
                      <span className="font-mono font-bold text-[#072083]">{a.table_name}</span>
                      <span className="ml-1.5 px-1.5 py-0.5 rounded bg-slate-100 text-[10px] font-bold">
                        {a.action}
                      </span>
                    </td>
                    <td className="p-2.5 text-slate-600">{a.user_email || "Sistema"}</td>
                    <td className="p-2.5 font-mono text-[10px] max-w-xs break-all">
                      <p className="text-red-700">Ant: {JSON.stringify(a.previous_data)}</p>
                      <p className="text-emerald-700">Nvo: {JSON.stringify(a.new_data)}</p>
                    </td>
                    <td className="p-2.5">
                      {a.previous_data && !a.reverted && a.action !== "REVERT" ? (
                        <button
                          type="button"
                          onClick={() => handleRevertAudit(a.id)}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-[#F85B1A] hover:bg-[#e04c10] text-white font-bold cursor-pointer"
                        >
                          <RotateCcw className="w-3 h-3" /> Deshacer
                        </button>
                      ) : (
                        <span className="text-[10px] text-slate-400">
                          {a.reverted ? "Revertido" : "—"}
                        </span>
                      )}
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
