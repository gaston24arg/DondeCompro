"use client";

import { useEffect, useRef } from "react";
import { apiFetch } from "@/lib/api";

export interface TaxonomyRefNode {
  id: string;
  slug: string;
  name: string;
}

export interface GlobalBarcodeProduct {
  id: string;
  barcode: string | null;
  canonical_name: string;
  brand: string | null;
  presentation: string | null;
  unit_type?: string;
  image_url: string | null;
  source: string;
  is_verified: boolean;
  rubro: TaxonomyRefNode | null;
  category: TaxonomyRefNode | null;
  subcategory: TaxonomyRefNode | null;
}

export interface MerchantBarcodeProduct {
  merchant_product_id: string;
  master_product_id: string;
  name: string;
  brand: string | null;
  ean_barcode: string | null;
  internal_sku: string | null;
  sale_price: string | null;
  cost_price: string | null;
  currency: string;
  stock_qty: string;
  min_stock_alert: string;
  track_stock: boolean;
  is_available: boolean;
  image_url: string | null;
}

export interface BarcodeLookupResponse {
  barcode: string;
  barcode_valid: boolean;
  barcode_format: string;
  validation_error: string | null;
  found: boolean;
  found_in_merchant: boolean;
  found_in_global: boolean;
  merchant_product: MerchantBarcodeProduct | null;
  global_product: GlobalBarcodeProduct | null;
}

/** Normaliza un código de barras escaneado o tipeado; si queda vacío retorna null. */
export function normalizeBarcodeInput(raw: string | null | undefined): string | null {
  if (!raw) return null;
  const cleaned = raw.trim().replace(/\s+/g, "");
  return cleaned ? cleaned.toUpperCase() : null;
}

/** Reproduce un beep breve y agradable con Web Audio API (sin archivos externos). */
export function playScanBeep(kind: "ok" | "warn" | "error" = "ok"): void {
  if (typeof window === "undefined") return;
  try {
    const AudioCtx =
      window.AudioContext ||
      (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!AudioCtx) return;
    const ctx = new AudioCtx();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = "sine";
    osc.frequency.value = kind === "ok" ? 1280 : kind === "warn" ? 680 : 340;
    gain.gain.setValueAtTime(0.08, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.11);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + 0.12);
    osc.onended = () => {
      void ctx.close();
    };
  } catch {
    // Silencioso si el navegador bloquea audio antes de interacción
  }
}

/** Consulta un código primero en el inventario del comercio y luego en el Catálogo Maestro Global. */
export async function lookupBarcode(
  rawBarcode: string,
  merchantId: string | null
): Promise<BarcodeLookupResponse> {
  const cleaned = normalizeBarcodeInput(rawBarcode);
  if (!cleaned) {
    return {
      barcode: "",
      barcode_valid: false,
      barcode_format: "INVALID",
      validation_error: "Código de barras vacío.",
      found: false,
      found_in_merchant: false,
      found_in_global: false,
      merchant_product: null,
      global_product: null,
    };
  }
  return apiFetch<BarcodeLookupResponse>(`/catalog/barcode/${encodeURIComponent(cleaned)}`, {
    merchantId,
  });
}

interface UseBarcodeScannerOptions {
  /** Activa o pausa la escucha del lector USB HID. */
  enabled: boolean;
  /** Callback ejecutado cuando se detecta una ráfaga rápida terminada en Enter. */
  onScan: (barcode: string) => void;
  /** Longitud mínima del código (default: 6). */
  minLength?: number;
  /** Intervalo máximo entre teclas en ms para distinguir lector USB de escritura humana (default: 55ms). */
  maxIntervalMs?: number;
  /** Ventana anti-rebote en ms para evitar doble escaneo del mismo código (default: 1200ms). */
  debounceMs?: number;
}

/**
 * Hook reutilizable para lectores de código de barras USB (modo teclado/HID).
 * Detecta ráfagas rápidas de caracteres terminadas en Enter sin interferir
 * cuando el usuario escribe normalmente en campos de texto o notas.
 */
export function useBarcodeScanner({
  enabled,
  onScan,
  minLength = 6,
  maxIntervalMs = 55,
  debounceMs = 1200,
}: UseBarcodeScannerOptions): void {
  const onScanRef = useRef(onScan);
  onScanRef.current = onScan;

  const bufferRef = useRef("");
  const lastKeyTimeRef = useRef(0);
  const lastCodeRef = useRef<{ code: string; at: number }>({ code: "", at: 0 });

  useEffect(() => {
    if (!enabled) return;

    const handleKeyDown = (e: KeyboardEvent) => {
      // Ignorar combinaciones con modificadores (Ctrl/Alt/Meta)
      if (e.ctrlKey || e.altKey || e.metaKey) return;

      const target = e.target as HTMLElement | null;
      const isTextArea = target?.tagName === "TEXTAREA";
      if (isTextArea) return;

      const now = performance.now();
      const delta = now - lastKeyTimeRef.current;

      if (e.key === "Enter") {
        const code = bufferRef.current.trim();
        bufferRef.current = "";
        lastKeyTimeRef.current = 0;

        if (code.length >= minLength && delta <= maxIntervalMs * 2) {
          // Evitar que el Enter de una ráfaga USB envíe formularios no deseados
          e.preventDefault();
          const last = lastCodeRef.current;
          if (last.code === code && now - last.at < debounceMs) {
            return;
          }
          lastCodeRef.current = { code, at: now };
          onScanRef.current(code.toUpperCase());
        }
        return;
      }

      if (e.key.length === 1 && /^[0-9A-Za-z\-_]$/.test(e.key)) {
        if (delta > maxIntervalMs) {
          bufferRef.current = e.key;
        } else {
          bufferRef.current += e.key;
        }
        lastKeyTimeRef.current = now;
      } else {
        bufferRef.current = "";
        lastKeyTimeRef.current = 0;
      }
    };

    window.addEventListener("keydown", handleKeyDown, true);
    return () => window.removeEventListener("keydown", handleKeyDown, true);
  }, [enabled, minLength, maxIntervalMs, debounceMs]);
}
