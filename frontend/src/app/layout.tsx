import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";
import Navbar from "@/components/Navbar";
import { ToastProvider } from "@/components/ToastProvider";

export const metadata: Metadata = {
  title: "DondeCompro — Buscador Local y Stock-Ventas para Comercios",
  description:
    "Encontrá hasta 5 productos y servicios en comercios cercanos sobre el mapa, o administrá tu stock, ventas POS, presupuestos y cobros con Mercado Pago.",
  manifest: "/manifest.json",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="es">
      <body className="min-h-screen flex flex-col bg-[var(--color-bg-main)] text-[var(--color-text-main)] antialiased">
        <ToastProvider>
          <Navbar />
          <main className="flex-1 flex flex-col">{children}</main>
          <footer className="border-t border-slate-200 bg-white/80 py-3 px-4 text-center text-[11px] text-[var(--color-text-muted)]">
            <span>DondeCompro · Plataforma tecnológica de búsqueda local y gestión comercial · </span>
            <Link
              href="/terminos"
              className="font-bold text-[var(--color-secondary)] hover:text-[var(--color-primary)] underline"
            >
              Bases y Condiciones de Uso y Privacidad
            </Link>
          </footer>
        </ToastProvider>
      </body>
    </html>
  );
}
