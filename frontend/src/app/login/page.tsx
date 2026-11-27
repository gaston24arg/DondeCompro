"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { MailCheck, ShieldCheck } from "lucide-react";
import { apiFetch, setSessionTokens } from "@/lib/api";
import type { GlobalRole, UserProfile } from "@/lib/types";

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "register" | "verify" | "forgot" | "reset">("login");
  const [newResetPassword, setNewResetPassword] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [phone, setPhone] = useState("");
  const [role, setRole] = useState<GlobalRole>("CONSUMER");

  // Verificación por código de 6 dígitos
  const [verifyCode, setVerifyCode] = useState("");
  const [devCodeHint, setDevCodeHint] = useState<string | null>(null);
  const [infoMsg, setInfoMsg] = useState<string | null>(null);

  // Modal OAuth rápido (Google / Apple)
  const [oauthProvider, setOauthProvider] = useState<"GOOGLE" | "APPLE" | null>(null);
  const [oauthEmail, setOauthEmail] = useState("");
  const [oauthName, setOauthName] = useState("");

  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [acceptTerms, setAcceptTerms] = useState(false);
  const [oauthAcceptTerms, setOauthAcceptTerms] = useState(false);

  const redirectByRole = async () => {
    try {
      const profile = await apiFetch<UserProfile>("/auth/me", { merchantId: null });
      if (profile.global_role === "GLOBAL_ADMIN" || profile.global_role === "DB_ADMIN") {
        router.push("/admin");
      } else if (profile.global_role === "MERCHANT") {
        router.push("/comercio");
      } else {
        router.push("/");
      }
    } catch {
      router.push("/");
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setInfoMsg(null);
    setLoading(true);
    try {
      if (mode === "register") {
        if (!acceptTerms) {
          setError("Debés aceptar las Bases y Condiciones de Uso para crear una cuenta.");
          setLoading(false);
          return;
        }
        const res = await apiFetch<{
          message: string;
          dev_verification_code?: string | null;
        }>("/auth/register", {
          method: "POST",
          auth: false,
          merchantId: null,
          body: JSON.stringify({
            email,
            password,
            full_name: fullName,
            phone: phone || null,
            role,
            accept_terms: acceptTerms,
            terms_version: "1.0",
          }),
        });
        setInfoMsg(res.message);
        setDevCodeHint(res.dev_verification_code || null);
        setMode("verify");
        return;
      }

      if (mode === "forgot") {
        const res = await apiFetch<{ message: string; dev_verification_code?: string | null }>(
          "/auth/forgot-password",
          {
            method: "POST",
            auth: false,
            merchantId: null,
            body: JSON.stringify({ email }),
          }
        );
        setInfoMsg(res.message);
        setDevCodeHint(res.dev_verification_code || null);
        setMode("reset");
        return;
      }

      if (mode === "reset") {
        const res = await apiFetch<{ message: string }>("/auth/reset-password", {
          method: "POST",
          auth: false,
          merchantId: null,
          body: JSON.stringify({
            email,
            code: verifyCode.trim(),
            new_password: newResetPassword,
          }),
        });
        setInfoMsg(res.message);
        setPassword("");
        setVerifyCode("");
        setNewResetPassword("");
        setDevCodeHint(null);
        setMode("login");
        return;
      }

      if (mode === "verify") {
        const tokens = await apiFetch<{ access_token: string; refresh_token: string }>(
          "/auth/verify-email",
          {
            method: "POST",
            auth: false,
            merchantId: null,
            body: JSON.stringify({ email, code: verifyCode.trim() }),
          }
        );
        setSessionTokens(tokens.access_token, tokens.refresh_token);
        await redirectByRole();
        return;
      }

      const tokens = await apiFetch<{ access_token: string; refresh_token: string }>("/auth/login", {
        method: "POST",
        auth: false,
        merchantId: null,
        body: JSON.stringify({ email, password }),
      });
      setSessionTokens(tokens.access_token, tokens.refresh_token);
      await redirectByRole();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Error de autenticación.";
      setError(msg);
      if (msg.toLowerCase().includes("validar tu correo")) {
        setMode("verify");
      }
    } finally {
      setLoading(false);
    }
  };

  const handleResendCode = async () => {
    setError(null);
    setInfoMsg(null);
    try {
      const res = await apiFetch<{ message: string; dev_verification_code?: string | null }>(
        "/auth/resend-code",
        {
          method: "POST",
          auth: false,
          merchantId: null,
          body: JSON.stringify({ email }),
        }
      );
      setInfoMsg(res.message);
      setDevCodeHint(res.dev_verification_code || null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo reenviar el código.");
    }
  };

  const handleOAuthConfirm = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!oauthProvider) return;
    if (!oauthAcceptTerms) {
      setError("Debés aceptar las Bases y Condiciones de Uso para ingresar.");
      return;
    }
    setError(null);
    setLoading(true);
    try {
      const tokens = await apiFetch<{ access_token: string; refresh_token: string }>("/auth/oauth", {
        method: "POST",
        auth: false,
        merchantId: null,
        body: JSON.stringify({
          provider: oauthProvider,
          email: oauthEmail,
          full_name: oauthName || undefined,
          accept_terms: oauthAcceptTerms,
          terms_version: "1.0",
        }),
      });
      setSessionTokens(tokens.access_token, tokens.refresh_token);
      router.push("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error al iniciar con OAuth.");
    } finally {
      setLoading(false);
    }
  };

  const quickLogin = async (targetEmail: string, targetPass: string, redirectPath: string) => {
    setError(null);
    setLoading(true);
    try {
      const tokens = await apiFetch<{ access_token: string; refresh_token: string }>("/auth/login", {
        method: "POST",
        auth: false,
        merchantId: null,
        body: JSON.stringify({ email: targetEmail, password: targetPass }),
      });
      setSessionTokens(tokens.access_token, tokens.refresh_token);
      router.push(redirectPath);
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo iniciar sesión.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex-1 flex items-center justify-center p-4">
      <div className="bg-[var(--color-surface)] border border-slate-200 rounded-2xl shadow-lg max-w-md w-full p-6 space-y-5">
        {mode !== "verify" && (
          <div className="flex rounded-xl bg-slate-100 p-1">
            <button
              type="button"
              onClick={() => {
                setMode("login");
                setError(null);
              }}
              className={`flex-1 py-2 text-sm font-bold rounded-lg transition-colors cursor-pointer ${
                mode === "login"
                  ? "bg-[var(--color-secondary)] text-white"
                  : "text-[var(--color-text-muted)]"
              }`}
            >
              Iniciar Sesión
            </button>
            <button
              type="button"
              onClick={() => {
                setMode("register");
                setError(null);
              }}
              className={`flex-1 py-2 text-sm font-bold rounded-lg transition-colors cursor-pointer ${
                mode === "register"
                  ? "bg-[var(--color-secondary)] text-white"
                  : "text-[var(--color-text-muted)]"
              }`}
            >
              Crear Cuenta
            </button>
          </div>
        )}

        {/* Opciones de Consumidor: Google y Apple */}
        {mode !== "verify" && (
          <div className="space-y-2">
            <p className="text-[11px] font-bold uppercase text-center text-[var(--color-text-muted)]">
              Acceso rápido para Consumidores
            </p>
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => {
                  setOauthProvider("GOOGLE");
                  setOauthEmail("vecino.google@gmail.com");
                  setOauthName("Usuario Google Neuquén");
                }}
                className="flex items-center justify-center gap-2 py-2.5 px-3 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-xs font-bold text-slate-800 cursor-pointer shadow-2xs"
              >
                <span className="font-extrabold text-[#4285F4]">G</span>
                Continuar con Google
              </button>
              <button
                type="button"
                onClick={() => {
                  setOauthProvider("APPLE");
                  setOauthEmail("vecino.apple@icloud.com");
                  setOauthName("Usuario Apple Neuquén");
                }}
                className="flex items-center justify-center gap-2 py-2.5 px-3 rounded-xl bg-slate-950 hover:bg-slate-800 text-xs font-bold text-white cursor-pointer shadow-2xs"
              >
                <span></span>
                Continuar con Apple
              </button>
            </div>
          </div>
        )}

        {oauthProvider && (
          <form
            onSubmit={handleOAuthConfirm}
            className="bg-blue-50 border border-blue-200 rounded-xl p-3.5 space-y-2.5"
          >
            <p className="text-xs font-bold text-[var(--color-secondary)]">
              Confirmar cuenta de {oauthProvider === "GOOGLE" ? "Google" : "Apple"} (Consumidor)
            </p>
            <input
              type="email"
              required
              value={oauthEmail}
              onChange={(e) => setOauthEmail(e.target.value)}
              placeholder="tu@correo.com"
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
            />
            <input
              type="text"
              required
              value={oauthName}
              onChange={(e) => setOauthName(e.target.value)}
              placeholder="Tu nombre"
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
            />
            <label className="flex items-start gap-2 text-[11px] text-slate-700 cursor-pointer">
              <input
                type="checkbox"
                required
                checked={oauthAcceptTerms}
                onChange={(e) => setOauthAcceptTerms(e.target.checked)}
                className="mt-0.5 accent-[var(--color-primary)] w-3.5 h-3.5 shrink-0"
              />
              <span>
                Acepto las{" "}
                <Link
                  href="/terminos"
                  target="_blank"
                  className="font-bold text-[var(--color-secondary)] underline hover:text-[var(--color-primary)]"
                >
                  Bases y Condiciones de Uso y Política de Privacidad (v1.0)
                </Link>
                .
              </span>
            </label>
            <div className="flex gap-2">
              <button
                type="submit"
                disabled={loading || !oauthAcceptTerms}
                className="flex-1 py-2 rounded-lg text-xs font-bold bg-[var(--color-primary)] text-white cursor-pointer disabled:opacity-40"
              >
                Ingresar con {oauthProvider === "GOOGLE" ? "Google" : "Apple"}
              </button>
              <button
                type="button"
                onClick={() => setOauthProvider(null)}
                className="px-3 py-2 rounded-lg text-xs font-semibold bg-white border border-slate-300 text-slate-600 cursor-pointer"
              >
                Cancelar
              </button>
            </div>
          </form>
        )}

        {mode === "verify" ? (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="text-center space-y-1.5">
              <div className="w-12 h-12 rounded-2xl bg-[var(--color-secondary)] text-white flex items-center justify-center mx-auto">
                <MailCheck className="w-6 h-6" />
              </div>
              <h2 className="text-lg font-extrabold text-[var(--color-secondary)]">
                Validá tu correo electrónico
              </h2>
              <p className="text-xs text-[var(--color-text-muted)]">
                Ingresá el código de 6 dígitos que enviamos a <strong>{email}</strong>.
              </p>
            </div>

            {devCodeHint && (
              <div className="bg-amber-50 border border-amber-300 text-amber-900 text-xs px-3 py-2 rounded-xl text-center">
                Modo Desarrollo (sin SMTP): tu código es{" "}
                <strong className="font-mono text-sm">{devCodeHint}</strong>
              </div>
            )}

            <input
              type="text"
              required
              maxLength={6}
              pattern="\d{6}"
              value={verifyCode}
              onChange={(e) => setVerifyCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
              placeholder="000000"
              className="w-full text-center tracking-[0.4em] font-mono text-2xl font-extrabold rounded-xl border border-slate-300 px-3 py-3 focus:outline-none focus:border-[var(--color-primary)]"
            />

            {infoMsg && (
              <p className="text-xs text-emerald-700 bg-emerald-50 border border-emerald-200 px-3 py-2 rounded-lg">
                {infoMsg}
              </p>
            )}
            {error && (
              <p className="text-xs text-red-700 bg-red-50 border border-red-200 px-3 py-2 rounded-lg">
                {error}
              </p>
            )}

            <button
              type="submit"
              disabled={loading || verifyCode.length !== 6}
              className="w-full py-2.5 rounded-xl text-sm font-bold bg-[var(--color-primary)] hover:bg-[var(--color-primary-hover)] text-white cursor-pointer disabled:opacity-50"
            >
              {loading ? "Validando..." : "Confirmar código y entrar"}
            </button>

            <div className="flex items-center justify-between text-xs">
              <button
                type="button"
                onClick={handleResendCode}
                className="text-[var(--color-secondary)] font-semibold underline cursor-pointer"
              >
                Reenviar código
              </button>
              <button
                type="button"
                onClick={() => setMode("login")}
                className="text-slate-500 hover:text-slate-800 cursor-pointer"
              >
                Volver al login
              </button>
            </div>
          </form>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-3.5">
            {mode === "register" && (
              <>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    Nombre completo
                  </label>
                  <input
                    type="text"
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Ej: Juan Pérez"
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:border-[var(--color-primary)]"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    Tipo de cuenta
                  </label>
                  <select
                    value={role}
                    onChange={(e) => setRole(e.target.value as GlobalRole)}
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:border-[var(--color-primary)]"
                  >
                    <option value="CONSUMER">Consumidor (Buscar en el mapa y reseñar)</option>
                    <option value="MERCHANT">Comercio (Registrar local, stock y POS)</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    Teléfono / WhatsApp (opcional)
                  </label>
                  <input
                    type="text"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    placeholder="+549299..."
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:border-[var(--color-primary)]"
                  />
                </div>
              </>
            )}

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Email</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="correo@ejemplo.com"
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:border-[var(--color-primary)]"
              />
            </div>

            {mode === "forgot" && (
              <div className="bg-blue-50 border border-blue-200 text-[var(--color-secondary)] text-xs px-3 py-2 rounded-xl">
                Ingresá tu correo y te enviaremos un código de 6 dígitos para crear una nueva
                contraseña.
              </div>
            )}

            {mode === "reset" && (
              <div className="space-y-3">
                {devCodeHint && (
                  <div className="bg-amber-50 border border-amber-300 text-amber-900 text-xs px-3 py-2 rounded-xl text-center">
                    Modo Desarrollo: tu código de recuperación es{" "}
                    <strong className="font-mono text-sm">{devCodeHint}</strong>
                  </div>
                )}
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    Código de 6 dígitos
                  </label>
                  <input
                    type="text"
                    required
                    maxLength={6}
                    pattern="\d{6}"
                    value={verifyCode}
                    onChange={(e) => setVerifyCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
                    placeholder="000000"
                    className="w-full text-center tracking-[0.35em] font-mono text-lg font-extrabold rounded-xl border border-slate-300 px-3 py-2"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    Nueva contraseña
                  </label>
                  <input
                    type="password"
                    required
                    minLength={8}
                    value={newResetPassword}
                    onChange={(e) => setNewResetPassword(e.target.value)}
                    placeholder="Mínimo 8 caracteres"
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
              </div>
            )}

            {mode !== "forgot" && mode !== "reset" && (
              <div>
                <div className="flex items-center justify-between mb-1">
                  <label className="block text-xs font-semibold text-slate-700">Contraseña</label>
                  {mode === "login" && (
                    <button
                      type="button"
                      onClick={() => {
                        setError(null);
                        setInfoMsg(null);
                        setMode("forgot");
                      }}
                      className="text-[11px] font-semibold text-[var(--color-secondary)] hover:text-[var(--color-primary)] underline cursor-pointer"
                    >
                      ¿Olvidaste tu contraseña?
                    </button>
                  )}
                </div>
                <input
                  type="password"
                  required
                  minLength={mode === "register" ? 8 : 4}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder={mode === "register" ? "Mínimo 8 caracteres" : "Tu contraseña"}
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:border-[var(--color-primary)]"
                />
              </div>
            )}

            {infoMsg && (
              <div className="bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs px-3 py-2 rounded-lg">
                {infoMsg}
              </div>
            )}

            {mode === "register" && (
              <label className="flex items-start gap-2 text-xs text-slate-700 bg-slate-50 border border-slate-200 rounded-xl p-3 cursor-pointer">
                <input
                  type="checkbox"
                  required
                  checked={acceptTerms}
                  onChange={(e) => setAcceptTerms(e.target.checked)}
                  className="mt-0.5 accent-[var(--color-primary)] w-4 h-4 shrink-0"
                />
                <span className="leading-snug">
                  Leí y acepto las{" "}
                  <Link
                    href="/terminos"
                    target="_blank"
                    className="font-bold text-[var(--color-secondary)] underline hover:text-[var(--color-primary)]"
                  >
                    Bases y Condiciones de Uso y Política de Privacidad (v1.0)
                  </Link>{" "}
                  de DondeCompro.
                </span>
              </label>
            )}

            {error && (
              <div className="bg-red-50 border border-red-200 text-red-700 text-xs px-3 py-2 rounded-lg">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={loading || (mode === "register" && !acceptTerms)}
              className="w-full py-2.5 rounded-xl text-sm font-bold bg-[var(--color-primary)] hover:bg-[var(--color-primary-hover)] text-white shadow-sm transition-colors cursor-pointer disabled:opacity-50"
            >
              {loading
                ? "Procesando..."
                : mode === "login"
                  ? "Entrar con correo"
                  : mode === "forgot"
                    ? "Enviar código de recuperación"
                    : mode === "reset"
                      ? "Guardar nueva contraseña"
                      : "Crear cuenta y enviar código"}
            </button>
            {(mode === "forgot" || mode === "reset") && (
              <button
                type="button"
                onClick={() => {
                  setError(null);
                  setMode("login");
                }}
                className="w-full text-center text-xs text-slate-500 hover:text-slate-800 cursor-pointer"
              >
                Volver a iniciar sesión
              </button>
            )}
          </form>
        )}

        {/* Accesos rápidos de prueba en Neuquén */}
        <div className="pt-3 border-t border-slate-100 space-y-1.5">
          <p className="text-[10px] font-bold uppercase text-slate-400 text-center">
            Accesos Demo Rápidos (Neuquén CP 8300)
          </p>
          <button
            type="button"
            onClick={() => quickLogin("cliente@dondecompro.app", "Cliente1234!", "/")}
            className="w-full py-1.5 rounded-lg text-xs font-bold bg-emerald-100 hover:bg-emerald-200 text-emerald-900 cursor-pointer"
          >
            Usuario Cliente (cliente@dondecompro.app / Cliente1234!)
          </button>
          <button
            type="button"
            onClick={() => quickLogin("vecino.nqn@dondecompro.app", "Neuquen1234!", "/")}
            className="w-full py-1.5 rounded-lg text-xs font-semibold bg-emerald-50 hover:bg-emerald-100 text-emerald-800 cursor-pointer"
          >
            Demo Consumidor (vecino.nqn@dondecompro.app)
          </button>
          <button
            type="button"
            onClick={() => quickLogin("pruebacomercio@dondecompro.app", "123456", "/comercio")}
            className="w-full py-1.5 rounded-lg text-xs font-bold bg-orange-100 hover:bg-orange-200 text-[var(--color-primary)] cursor-pointer"
          >
            PruebaComercio (pruebacomercio@dondecompro.app / 123456)
          </button>
          <button
            type="button"
            onClick={() => quickLogin("comercio.nqn@dondecompro.app", "Neuquen1234!", "/comercio")}
            className="w-full py-1.5 rounded-lg text-xs font-semibold bg-orange-50 hover:bg-orange-100 text-[var(--color-primary)] cursor-pointer"
          >
            Demo Comercio (comercio.nqn@dondecompro.app)
          </button>
          <button
            type="button"
            onClick={() => quickLogin("dbadmin@dondecompro.app", "DbAdmin1234!", "/admin")}
            className="w-full py-1.5 rounded-lg text-xs font-semibold bg-blue-50 hover:bg-blue-100 text-[#072083] cursor-pointer"
          >
            Demo DBAdmin (dbadmin@dondecompro.app / DbAdmin1234!)
          </button>
          <button
            type="button"
            onClick={() => quickLogin("admin@dondecompro.app", "Admin1234!", "/admin")}
            className="w-full py-1.5 rounded-lg text-xs font-semibold bg-slate-100 hover:bg-slate-200 text-[var(--color-secondary)] inline-flex items-center justify-center gap-1 cursor-pointer"
          >
            <ShieldCheck className="w-3.5 h-3.5" />
            Demo Admin Global (admin@dondecompro.app)
          </button>
        </div>
      </div>
    </div>
  );
}
