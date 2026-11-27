"use client";

import { useState } from "react";
import { Barcode, Camera, Loader2, Search, X } from "lucide-react";
import BarcodeCameraModal from "@/components/BarcodeCameraModal";
import { normalizeBarcodeInput } from "@/hooks/useBarcodeScanner";

interface BarcodeScannerInputProps {
  value: string;
  onChange: (value: string) => void;
  onResolve: (barcode: string) => void | Promise<void>;
  loading?: boolean;
  placeholder?: string;
  label?: string;
  helperText?: string;
}

/**
 * Campo reutilizable de código de barras con soporte para:
 * - Lector USB / escritura manual + Enter
 * - Botón táctil de Cámara (abre BarcodeCameraModal)
 * - Valor vacío permitido (los formularios deben mapear "" -> null)
 */
export default function BarcodeScannerInput({
  value,
  onChange,
  onResolve,
  loading = false,
  placeholder = "Escaneá con USB/Cámara o dejá vacío si no tiene",
  label = "Código de Barras (opcional)",
  helperText,
}: BarcodeScannerInputProps) {
  const [cameraOpen, setCameraOpen] = useState(false);

  const triggerResolve = (raw: string) => {
    const clean = normalizeBarcodeInput(raw);
    if (!clean) return;
    onChange(clean);
    void onResolve(clean);
  };

  return (
    <div className="space-y-1">
      {label && (
        <label className="block text-[11px] font-bold text-slate-600 dark:text-slate-300">
          {label}
        </label>
      )}
      <div className="flex items-center gap-1.5">
        <div className="relative flex-1">
          <Barcode className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="text"
            value={value}
            onChange={(e) => onChange(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && value.trim()) {
                e.preventDefault();
                triggerResolve(value);
              }
            }}
            placeholder={placeholder}
            className="w-full pl-9 pr-8 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs font-mono text-slate-900 dark:text-slate-100 focus:outline-none focus:border-[#072083]"
          />
          {value && (
            <button
              type="button"
              onClick={() => onChange("")}
              title="Limpiar código"
              className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          )}
        </div>

        <button
          type="button"
          onClick={() => triggerResolve(value)}
          disabled={loading || !value.trim()}
          title="Buscar código en tu local y Catálogo Maestro"
          className="px-3 py-2 rounded-xl text-xs font-bold bg-[#072083] hover:bg-[#04134D] text-white disabled:opacity-40 cursor-pointer inline-flex items-center gap-1 shrink-0"
        >
          {loading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Search className="w-3.5 h-3.5" />}
          <span className="hidden sm:inline">Buscar</span>
        </button>

        <button
          type="button"
          onClick={() => setCameraOpen(true)}
          title="Escanear con cámara del celular o webcam"
          className="px-3 py-2 rounded-xl text-xs font-extrabold bg-[#F85B1A] hover:bg-[#D9480F] text-white cursor-pointer inline-flex items-center gap-1 shrink-0"
        >
          <Camera className="w-4 h-4" />
          <span className="hidden sm:inline">Cámara</span>
        </button>
      </div>
      {helperText && <p className="text-[10px] text-slate-500">{helperText}</p>}

      <BarcodeCameraModal
        open={cameraOpen}
        onClose={() => setCameraOpen(false)}
        onDetected={(code) => triggerResolve(code)}
      />
    </div>
  );
}
