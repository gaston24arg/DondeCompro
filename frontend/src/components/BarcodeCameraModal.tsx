"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { AlertTriangle, Camera, Keyboard, Loader2, RefreshCw, X } from "lucide-react";
import { normalizeBarcodeInput, playScanBeep } from "@/hooks/useBarcodeScanner";

interface BarcodeCameraModalProps {
  open: boolean;
  onClose: () => void;
  onDetected: (barcode: string) => void;
  title?: string;
}

interface NativeBarcodeDetector {
  detect: (source: HTMLVideoElement) => Promise<Array<{ rawValue?: string }>>;
}

type NativeBarcodeDetectorCtor = new (opts?: { formats?: string[] }) => NativeBarcodeDetector;

/**
 * Visor de cámara multiplataforma para códigos de barras (EAN-13, EAN-8, UPC-A y Code 128).
 * - Usa `BarcodeDetector` nativo cuando existe (Chrome/Edge/Android).
 * - Fallback automático a `@zxing/browser` para Safari/iOS y Firefox.
 * - Garantiza la detención de todos los MediaStreamTrack al cerrar, alternar cámara o desmontar.
 */
export default function BarcodeCameraModal({
  open,
  onClose,
  onDetected,
  title = "Escanear Código de Barras",
}: BarcodeCameraModalProps) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const rafRef = useRef<number | null>(null);
  const zxingStopRef = useRef<(() => void) | null>(null);
  const detectedOnceRef = useRef(false);

  const [cameras, setCameras] = useState<MediaDeviceInfo[]>([]);
  const [selectedDeviceId, setSelectedDeviceId] = useState<string>("");
  const [facingMode, setFacingMode] = useState<"environment" | "user">("environment");
  const [loading, setLoading] = useState(false);
  const [engineLabel, setEngineLabel] = useState<string>("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [manualCode, setManualCode] = useState("");

  const stopCameraResources = useCallback(() => {
    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    if (zxingStopRef.current) {
      try {
        zxingStopRef.current();
      } catch {
        // Ignorar errores al liberar decoder
      }
      zxingStopRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => {
        try {
          track.stop();
        } catch {
          // Ignorar
        }
      });
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
  }, []);

  const handleSuccessCode = useCallback(
    (raw: string) => {
      if (detectedOnceRef.current) return;
      const clean = normalizeBarcodeInput(raw);
      if (!clean || clean.length < 4) return;
      detectedOnceRef.current = true;
      playScanBeep("ok");
      stopCameraResources();
      onDetected(clean);
      onClose();
    },
    [onClose, onDetected, stopCameraResources]
  );

  useEffect(() => {
    if (!open) {
      stopCameraResources();
      detectedOnceRef.current = false;
      return;
    }

    let cancelled = false;
    detectedOnceRef.current = false;
    setErrorMsg(null);
    setLoading(true);

    const startScanner = async () => {
      if (typeof window === "undefined") return;

      if (!window.isSecureContext && window.location.hostname !== "localhost") {
        setLoading(false);
        setErrorMsg(
          "La cámara requiere conexión segura (HTTPS). Podés ingresar el código manualmente abajo."
        );
        return;
      }

      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        setLoading(false);
        setErrorMsg(
          "Tu navegador no permite acceso a la cámara. Ingresá el código de barras manualmente."
        );
        return;
      }

      const NativeDetector = (
        window as unknown as { BarcodeDetector?: NativeBarcodeDetectorCtor }
      ).BarcodeDetector;

      try {
        const constraints: MediaStreamConstraints = {
          audio: false,
          video: selectedDeviceId
            ? { deviceId: { exact: selectedDeviceId }, width: { ideal: 1280 } }
            : { facingMode: { ideal: facingMode }, width: { ideal: 1280 } },
        };

        const stream = await navigator.mediaDevices.getUserMedia(constraints);
        if (cancelled) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }
        streamRef.current = stream;

        // Listar cámaras disponibles una vez otorgado el permiso
        try {
          const devices = await navigator.mediaDevices.enumerateDevices();
          const videoDevices = devices.filter((d) => d.kind === "videoinput");
          if (!cancelled) setCameras(videoDevices);
        } catch {
          // Opcional
        }

        const videoEl = videoRef.current;
        if (!videoEl) return;
        videoEl.srcObject = stream;
        await videoEl.play();
        if (cancelled) return;
        setLoading(false);

        if (NativeDetector) {
          setEngineLabel("BarcodeDetector nativo");
          const detector = new NativeDetector({
            formats: ["ean_13", "ean_8", "upc_a", "code_128"],
          });

          const loop = async () => {
            if (cancelled || detectedOnceRef.current || !videoRef.current) return;
            try {
              if (videoRef.current.readyState >= 2) {
                const hits = await detector.detect(videoRef.current);
                if (hits.length > 0 && hits[0].rawValue) {
                  handleSuccessCode(hits[0].rawValue);
                  return;
                }
              }
            } catch {
              // Ignorar frame aislado
            }
            rafRef.current = requestAnimationFrame(() => {
              void loop();
            });
          };
          rafRef.current = requestAnimationFrame(() => {
            void loop();
          });
        } else {
          // Fallback multiplataforma (Safari/iOS, Firefox) con @zxing/browser
          setEngineLabel("ZXing compatible iOS/Android");
          const [{ BrowserMultiFormatReader }, { BarcodeFormat, DecodeHintType }] =
            await Promise.all([import("@zxing/browser"), import("@zxing/library")]);
          if (cancelled || !videoRef.current) return;

          const hints = new Map();
          hints.set(DecodeHintType.POSSIBLE_FORMATS, [
            BarcodeFormat.EAN_13,
            BarcodeFormat.EAN_8,
            BarcodeFormat.UPC_A,
            BarcodeFormat.CODE_128,
          ]);
          const reader = new BrowserMultiFormatReader(hints, { delayBetweenScanAttempts: 180 });
          const controls = await reader.decodeFromStream(stream, videoRef.current, (result) => {
            if (result && !cancelled) {
              handleSuccessCode(result.getText());
            }
          });
          zxingStopRef.current = () => controls.stop();
        }
      } catch (err) {
        if (cancelled) return;
        setLoading(false);
        const name = err instanceof DOMException ? err.name : "";
        if (name === "NotAllowedError" || name === "PermissionDeniedError") {
          setErrorMsg(
            "Permiso de cámara denegado. Habilitalo en el navegador o escribí el código abajo."
          );
        } else if (name === "NotFoundError" || name === "DevicesNotFoundError") {
          setErrorMsg("No se detectó ninguna cámara en este dispositivo.");
        } else if (name === "NotReadableError") {
          setErrorMsg("La cámara está ocupada por otra aplicación. Cerrala e intentá de nuevo.");
        } else {
          setErrorMsg(
            err instanceof Error
              ? err.message
              : "No se pudo iniciar la cámara. Ingresá el código a mano."
          );
        }
      }
    };

    void startScanner();

    return () => {
      cancelled = true;
      stopCameraResources();
    };
  }, [open, selectedDeviceId, facingMode, handleSuccessCode, stopCameraResources]);

  const handleSwitchCamera = () => {
    stopCameraResources();
    if (cameras.length > 1) {
      const idx = cameras.findIndex((c) => c.deviceId === selectedDeviceId);
      const next = cameras[(idx + 1) % cameras.length];
      setSelectedDeviceId(next.deviceId);
    } else {
      setSelectedDeviceId("");
      setFacingMode((prev) => (prev === "environment" ? "user" : "environment"));
    }
  };

  const handleManualSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const clean = normalizeBarcodeInput(manualCode);
    if (!clean) return;
    handleSuccessCode(clean);
  };

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-[70] bg-slate-950/80 backdrop-blur-xs flex items-center justify-center p-3 sm:p-4">
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl shadow-2xl max-w-lg w-full overflow-hidden flex flex-col">
        {/* Header */}
        <div className="px-4 py-3.5 bg-[#072083] text-white flex items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-xl bg-[#F85B1A] flex items-center justify-center">
              <Camera className="w-4 h-4 text-white" />
            </div>
            <div>
              <h3 className="text-sm font-extrabold leading-tight">{title}</h3>
              <p className="text-[11px] text-blue-200">
                EAN-13 · EAN-8 · UPC-A · Code 128
                {engineLabel ? ` · ${engineLabel}` : ""}
              </p>
            </div>
          </div>
          <div className="flex items-center gap-1">
            {!errorMsg && (
              <button
                type="button"
                onClick={handleSwitchCamera}
                title="Alternar cámara"
                className="p-2 rounded-xl hover:bg-white/15 text-blue-100 cursor-pointer"
              >
                <RefreshCw className="w-4 h-4" />
              </button>
            )}
            <button
              type="button"
              onClick={() => {
                stopCameraResources();
                onClose();
              }}
              aria-label="Cerrar cámara"
              className="p-2 rounded-xl hover:bg-white/15 text-blue-100 cursor-pointer"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        {/* Visor de video */}
        <div className="relative bg-black aspect-[4/3] w-full flex items-center justify-center overflow-hidden">
          {!errorMsg ? (
            <>
              <video
                ref={videoRef}
                playsInline
                muted
                className="w-full h-full object-cover"
              />
              {/* Marco guía de enfoque */}
              <div className="absolute inset-0 pointer-events-none flex items-center justify-center">
                <div className="w-[78%] h-[42%] rounded-2xl border-2 border-[#F85B1A] shadow-[0_0_0_9999px_rgba(2,6,23,0.45)] relative">
                  <div className="absolute left-3 right-3 top-1/2 h-0.5 bg-[#F5B700] animate-pulse" />
                </div>
              </div>
              {loading && (
                <div className="absolute inset-0 bg-slate-950/75 flex flex-col items-center justify-center gap-2 text-white text-xs font-bold">
                  <Loader2 className="w-6 h-6 animate-spin text-[#F85B1A]" />
                  Iniciando cámara...
                </div>
              )}
            </>
          ) : (
            <div className="p-6 text-center space-y-2.5 text-slate-200 max-w-sm">
              <AlertTriangle className="w-9 h-9 text-[#F5B700] mx-auto" />
              <p className="text-xs font-semibold leading-relaxed">{errorMsg}</p>
            </div>
          )}
        </div>

        {/* Ingreso manual rápido al pie */}
        <form
          onSubmit={handleManualSubmit}
          className="p-4 bg-[#F8FAFC] dark:bg-slate-950 border-t border-slate-200 dark:border-slate-800 space-y-2"
        >
          <label className="text-[11px] font-bold text-slate-600 dark:text-slate-400 flex items-center gap-1.5">
            <Keyboard className="w-3.5 h-3.5 text-[#072083] dark:text-blue-400" />
            ¿Preferís escribir o pegar el código manualmente?
          </label>
          <div className="flex gap-2">
            <input
              type="text"
              value={manualCode}
              onChange={(e) => setManualCode(e.target.value)}
              placeholder="Ej. 7790387014136"
              className="flex-1 px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs font-mono"
            />
            <button
              type="submit"
              disabled={!manualCode.trim()}
              className="px-4 py-2 rounded-xl text-xs font-extrabold bg-[#F85B1A] hover:bg-[#D9480F] text-white disabled:opacity-40 cursor-pointer"
            >
              Usar código
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
