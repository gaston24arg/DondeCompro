"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { MapPin, RefreshCw } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { resolveMediaUrl } from "@/lib/receipt";

interface DcErrorScreenProps {
  code?: string;
  title: string;
  explanation: string;
  details?: string;
  onRetry?: () => void;
}

export default function DcErrorScreen({
  code,
  title,
  explanation,
  details,
  onRetry,
}: DcErrorScreenProps) {
  const [logoUrl, setLogoUrl] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<{ logo_url: string | null }>("/system/branding", { auth: false, merchantId: null })
      .then((b) => setLogoUrl(resolveMediaUrl(b.logo_url)))
      .catch(() => null);
  }, []);

  return (
    <div className="flex-1 flex items-center justify-center p-6 bg-[#F8FAFC]">
      <div className="max-w-lg w-full bg-white border-2 border-[#072083]/15 rounded-3xl p-8 shadow-lg text-center space-y-5">
        {/* Logo o Icono DC centrado */}
        <div className="flex justify-center">
          {logoUrl ? (
            <img
              src={logoUrl}
              alt="Logo DondeCompro"
              className="w-20 h-20 object-contain rounded-2xl border border-slate-200 p-2 bg-white shadow-sm"
            />
          ) : (
            <div className="w-20 h-20 rounded-2xl bg-[#072083] flex flex-col items-center justify-center shadow-md border-4 border-[#F85B1A]/30">
              <MapPin className="w-8 h-8 text-[#F85B1A]" strokeWidth={2.5} />
              <span className="text-[11px] font-black text-white tracking-wider">DC</span>
            </div>
          )}
        </div>

        {code && (
          <span className="inline-block px-3 py-1 rounded-full text-xs font-extrabold bg-[#F5B700]/25 text-[#072083]">
            Error {code}
          </span>
        )}

        <div className="space-y-2">
          <h1 className="text-xl font-extrabold text-[#072083]">{title}</h1>
          <p className="text-sm text-slate-600 leading-relaxed">{explanation}</p>
        </div>

        {details && (
          <div className="rounded-xl bg-red-50 border border-red-200 px-3.5 py-2.5 text-xs text-red-800 text-left font-mono break-words">
            <strong>Detalle técnico:</strong> {details}
          </div>
        )}

        <div className="flex flex-wrap items-center justify-center gap-3 pt-2">
          {onRetry && (
            <button
              type="button"
              onClick={onRetry}
              className="inline-flex items-center gap-1.5 px-5 py-2.5 rounded-xl text-xs font-extrabold bg-[#F85B1A] hover:bg-[#e04c10] text-white cursor-pointer"
            >
              <RefreshCw className="w-4 h-4" />
              Reintentar
            </button>
          )}
          <Link
            href="/"
            className="inline-flex items-center gap-1.5 px-5 py-2.5 rounded-xl text-xs font-extrabold bg-[#072083] hover:bg-[#04134D] text-white"
          >
            Volver al inicio
          </Link>
        </div>
      </div>
    </div>
  );
}
