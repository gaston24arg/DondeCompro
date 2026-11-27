"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Home, LogOut, MapPin, ShieldCheck, Store, User as UserIcon } from "lucide-react";
import { apiFetch, clearSession, getToken } from "@/lib/api";
import { resolveMediaUrl } from "@/lib/receipt";
import type { UserProfile } from "@/lib/types";

export default function Navbar() {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [brandLogo, setBrandLogo] = useState<string | null>(null);
  const [brandName, setBrandName] = useState<string>("DondeCompro");

  useEffect(() => {
    const loadBranding = async () => {
      try {
        const b = await apiFetch<{
          company_name: string;
          logo_url: string | null;
          favicon_url: string | null;
        }>("/system/branding", { auth: false, merchantId: null });
        if (b.company_name) setBrandName(b.company_name);
        const resolved = resolveMediaUrl(b.logo_url);
        setBrandLogo(resolved);
        // Actualizar favicon dinámico en la miniatura del navegador
        const fav = resolveMediaUrl(b.favicon_url || b.logo_url);
        if (fav && typeof document !== "undefined") {
          let link = document.querySelector("link[rel~='icon']") as HTMLLinkElement | null;
          if (!link) {
            link = document.createElement("link");
            link.rel = "icon";
            document.head.appendChild(link);
          }
          link.href = fav;
        }
      } catch {
        // Mantener logo por defecto
      }
    };
    void loadBranding();
    window.addEventListener("dc-branding-change", loadBranding);
    return () => window.removeEventListener("dc-branding-change", loadBranding);
  }, []);

  useEffect(() => {
    const loadUser = async () => {
      if (!getToken()) {
        setUser(null);
        return;
      }
      try {
        const profile = await apiFetch<UserProfile>("/auth/me", { merchantId: null });
        setUser(profile);
      } catch {
        setUser(null);
      }
    };

    loadUser();
    window.addEventListener("dc-auth-change", loadUser);
    return () => window.removeEventListener("dc-auth-change", loadUser);
  }, []);

  const handleLogout = () => {
    clearSession();
    setUser(null);
    router.push("/");
  };

  const navLinkClass = (href: string) => {
    const active = pathname === href || (href !== "/" && pathname.startsWith(href));
    return `flex items-center gap-1.5 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
      active
        ? "bg-[var(--color-primary)] text-white shadow-sm"
        : "text-blue-100 hover:bg-white/10 hover:text-white"
    }`;
  };

  return (
    <header className="sticky top-0 z-50 bg-[var(--color-secondary)] text-white shadow-md border-b border-white/10">
      <div className="max-w-7xl mx-auto px-4 h-16 flex items-center justify-between gap-4">
        <Link href="/" className="flex items-center gap-2.5 group">
          {brandLogo ? (
            <img
              src={brandLogo}
              alt={brandName}
              className="w-9 h-9 rounded-xl object-contain bg-white p-1 shadow-md"
            />
          ) : (
            <div className="w-9 h-9 rounded-xl bg-[var(--color-primary)] flex items-center justify-center shadow-md group-hover:bg-[var(--color-primary-hover)] transition-colors">
              <MapPin className="w-5 h-5 text-white" strokeWidth={2.5} />
            </div>
          )}
          <div className="leading-tight">
            <span className="font-extrabold text-lg tracking-tight block">
              {brandName === "DondeCompro" ? (
                <>
                  Donde<span className="text-[var(--color-accent)]">Compro</span>
                </>
              ) : (
                brandName
              )}
            </span>
            <span className="text-[11px] text-blue-200 block -mt-0.5">
              Buscador Local &amp; Stock-Ventas
            </span>
          </div>
        </Link>

        <nav className="flex items-center gap-1.5">
          <Link href="/inicio" className={navLinkClass("/inicio")}>
            <Home className="w-4 h-4" />
            <span className="hidden sm:inline">Inicio</span>
          </Link>
          <Link href="/" className={navLinkClass("/")}>
            <MapPin className="w-4 h-4" />
            <span className="hidden sm:inline">{user ? "Buscador" : "Consumidor"}</span>
          </Link>
          {(!user || user.global_role === "MERCHANT" || user.global_role === "GLOBAL_ADMIN") && (
            <Link href="/comercio" className={navLinkClass("/comercio")}>
              <Store className="w-4 h-4" />
              <span className="hidden sm:inline">Comercio</span>
            </Link>
          )}
          {(user?.global_role === "GLOBAL_ADMIN" || user?.global_role === "DB_ADMIN") && (
            <Link href="/admin" className={navLinkClass("/admin")}>
              <ShieldCheck className="w-4 h-4" />
              <span className="hidden sm:inline">
                {user.global_role === "DB_ADMIN" ? "DBAdmin" : "Admin"}
              </span>
            </Link>
          )}
        </nav>

        <div className="flex items-center gap-2">
          {user ? (
            <div className="flex items-center gap-2 bg-[var(--color-secondary-dark)] px-3 py-1.5 rounded-lg border border-white/10">
              <UserIcon className="w-4 h-4 text-[var(--color-accent)]" />
              <div className="hidden md:block leading-tight">
                <p className="text-xs font-semibold text-white">{user.full_name}</p>
                <p className="text-[10px] text-blue-200">
                  {user.global_role === "GLOBAL_ADMIN"
                    ? "Admin Global"
                    : user.global_role === "MERCHANT"
                      ? "Comercio"
                      : "Consumidor"}
                </p>
              </div>
              <button
                onClick={handleLogout}
                title="Cerrar sesión"
                className="p-1 text-blue-200 hover:text-white transition-colors cursor-pointer"
              >
                <LogOut className="w-4 h-4" />
              </button>
            </div>
          ) : (
            <Link
              href="/login"
              className="px-4 py-2 rounded-lg text-sm font-semibold bg-[var(--color-primary)] hover:bg-[var(--color-primary-hover)] text-white transition-colors shadow-sm"
            >
              Ingresar
            </Link>
          )}
        </div>
      </div>
    </header>
  );
}
