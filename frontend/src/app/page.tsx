"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  Clock,
  Heart,
  LocateFixed,
  MapPin,
  MessageCircle,
  Navigation,
  Plus,
  Search,
  Star,
  Store,
  X,
} from "lucide-react";
import { apiFetch, formatARS, getToken } from "@/lib/api";
import { resolveMediaUrl } from "@/lib/receipt";
import LandingHome from "@/components/LandingHome";
import SearchFeedbackModal, { type PendingSearchSession } from "@/components/SearchFeedbackModal";
import { useToast } from "@/components/ToastProvider";
import {
  DEFAULT_NEUQUEN_LOCATION,
  geocodeExactAddress,
  loadSavedLocation,
  reverseGeocodeCoords,
  saveUserLocation,
  type AddressCandidate,
  type SavedLocation,
} from "@/lib/locations";
import type {
  ConsumerMerchantMatch,
  ConsumerSearchResponse,
  MerchantReviewsResponse,
} from "@/lib/types";

import type { LiveGpsPosition } from "@/components/ConsumerMap";

const ConsumerMap = dynamic(() => import("@/components/ConsumerMap"), {
  ssr: false,
  loading: () => (
    <div className="w-full h-full min-h-[420px] rounded-2xl bg-slate-200 animate-pulse flex items-center justify-center text-slate-500 text-sm">
      Cargando mapa interactivo...
    </div>
  ),
});

/** Distancia Haversine en metros entre dos coordenadas WGS84 */
function calcMetersBetween(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const R = 6371000;
  const toRad = (deg: number) => (deg * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLon = toRad(lon2 - lon1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2;
  return Math.round(2 * R * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a)));
}

const QUICK_SUGGESTIONS = ["cemento", "cal", "pintura", "electricista", "aire acondicionado"];

export default function ConsumerHomePage() {
  const { toastSuccess, toastError, toastInfo } = useToast();
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [authChecked, setAuthChecked] = useState(false);

  const [inputValue, setInputValue] = useState("");
  const [queries, setQueries] = useState<string[]>([]);
  const [suggestions, setSuggestions] = useState<
    { label: string; belongs_to: string; kind: "PRODUCT" | "SERVICE" | "RUBRO" | "BRAND"; display: string }[]
  >([]);
  const [showSuggestions, setShowSuggestions] = useState(false);
  const [activeSuggestionIdx, setActiveSuggestionIdx] = useState(-1);
  const [latitude, setLatitude] = useState(DEFAULT_NEUQUEN_LOCATION.latitude);
  const [longitude, setLongitude] = useState(DEFAULT_NEUQUEN_LOCATION.longitude);
  const [locationLabel, setLocationLabel] = useState(DEFAULT_NEUQUEN_LOCATION.label);
  const [radiusMeters, setRadiusMeters] = useState(5000);
  const [scope, setScope] = useState<"ALL" | "PRODUCT" | "SERVICE" | "RENTAL">("ALL");
  const [sortBy, setSortBy] = useState<"matches" | "distance" | "rating">("matches");
  const [onlyOpen, setOnlyOpen] = useState(false);
  const [onlyWithPrice, setOnlyWithPrice] = useState(false);
  const [minRating4, setMinRating4] = useState(false);
  const [onlyFavorites, setOnlyFavorites] = useState(false);
  const [favoriteIds, setFavoriteIds] = useState<string[]>(() => {
    if (typeof window === "undefined") return [];
    try {
      return JSON.parse(localStorage.getItem("dc_favorite_merchants") || "[]") as string[];
    } catch {
      return [];
    }
  });
  const [recentHistory, setRecentHistory] = useState<string[][]>(() => {
    if (typeof window === "undefined") return [];
    try {
      return JSON.parse(localStorage.getItem("dc_search_history") || "[]") as string[][];
    } catch {
      return [];
    }
  });

  const toggleFavorite = (merchantId: string, bizName: string) => {
    setFavoriteIds((prev) => {
      const exists = prev.includes(merchantId);
      const next = exists ? prev.filter((id) => id !== merchantId) : [...prev, merchantId];
      if (typeof window !== "undefined") {
        localStorage.setItem("dc_favorite_merchants", JSON.stringify(next));
      }
      toastInfo(exists ? `"${bizName}" quitado de favoritos.` : `"${bizName}" guardado en favoritos.`);
      return next;
    });
  };

  // Modal de solicitud de ubicación exacta (GPS o Calle y Altura + CP)
  const [showLocationModal, setShowLocationModal] = useState(false);
  const [streetInput, setStreetInput] = useState("");
  const [cpInput, setCpInput] = useState("8300");
  const [addressCandidates, setAddressCandidates] = useState<AddressCandidate[]>([]);
  const [locLoading, setLocLoading] = useState(false);
  const [locError, setLocError] = useState<string | null>(null);

  const [results, setResults] = useState<ConsumerMerchantMatch[]>([]);
  const [pendingFeedback, setPendingFeedback] = useState<PendingSearchSession | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedMerchantId, setSelectedMerchantId] = useState<string | null>(null);
  const mapContainerRef = useRef<HTMLDivElement | null>(null);

  // Seguimiento GPS en tiempo real (watchPosition)
  const [isTrackingLive, setIsTrackingLive] = useState(false);
  const [livePosition, setLivePosition] = useState<LiveGpsPosition | null>(null);
  const watchIdRef = useRef<number | null>(null);
  const lastSearchCenterRef = useRef<{ lat: number; lon: number }>({
    lat: DEFAULT_NEUQUEN_LOCATION.latitude,
    lon: DEFAULT_NEUQUEN_LOCATION.longitude,
  });

  // Modal de reseñas
  const [reviewMerchant, setReviewMerchant] = useState<ConsumerMerchantMatch | null>(null);
  const [reviewsData, setReviewsData] = useState<MerchantReviewsResponse | null>(null);
  const [newRating, setNewRating] = useState(5);
  const [newComment, setNewComment] = useState("");
  const [newReviewToken, setNewReviewToken] = useState("");
  const [reviewMsg, setReviewMsg] = useState<string | null>(null);

  const runSearch = useCallback(
    async (
      customQueries?: string[],
      customSort?: "matches" | "distance" | "rating",
      customRadius?: number,
      customScope?: "ALL" | "PRODUCT" | "SERVICE" | "RENTAL",
      customOnlyOpen?: boolean,
      customCoords?: { lat: number; lon: number }
    ) => {
      const qList = customQueries ?? queries;
      if (qList.length === 0) {
        setResults([]);
        return;
      }
      setLoading(true);
      setError(null);
      try {
        const res = await apiFetch<ConsumerSearchResponse>("/consumer/search", {
          method: "POST",
          auth: true,
          merchantId: null,
          body: JSON.stringify({
            latitude: customCoords?.lat ?? latitude,
            longitude: customCoords?.lon ?? longitude,
            radius_meters: customRadius ?? radiusMeters,
            queries: qList,
            scope: customScope ?? scope,
            sort_by: customSort ?? sortBy,
            only_open: customOnlyOpen ?? onlyOpen,
          }),
        });
        setResults(res.results);
        if (typeof window !== "undefined" && qList.length > 0) {
          setRecentHistory((prev) => {
            const key = qList.join("|").toLowerCase();
            const filtered = prev.filter((h) => h.join("|").toLowerCase() !== key);
            const next = [qList, ...filtered].slice(0, 4);
            localStorage.setItem("dc_search_history", JSON.stringify(next));
            return next;
          });
          const pendingSession: PendingSearchSession = {
            terms: qList,
            scope: customScope ?? scope,
            merchants: res.results.slice(0, 8).map((r) => ({
              id: r.merchant_id,
              name: r.business_name,
            })),
            latitude: customCoords?.lat ?? latitude,
            longitude: customCoords?.lon ?? longitude,
            timestamp: Date.now(),
          };
          localStorage.setItem("dc_pending_search_feedback", JSON.stringify(pendingSession));
        }
      } catch (err) {
        const msg = err instanceof Error ? err.message : "Error al buscar comercios.";
        setError(msg);
        toastError(msg);
      } finally {
        setLoading(false);
      }
    },
    [queries, latitude, longitude, radiusMeters, scope, sortBy, onlyOpen]
  );

  const applyLocation = useCallback(
    (loc: SavedLocation) => {
      setLatitude(loc.latitude);
      setLongitude(loc.longitude);
      setLocationLabel(loc.label);
      saveUserLocation(loc);
      setShowLocationModal(false);
      setLocError(null);
      toastSuccess(`Ubicación actualizada: ${loc.label}`);
      runSearch(undefined, undefined, undefined, undefined, undefined, {
        lat: loc.latitude,
        lon: loc.longitude,
      });
    },
    [runSearch, toastSuccess]
  );

  useEffect(() => {
    const loggedIn = Boolean(getToken());
    setIsAuthenticated(loggedIn);
    setAuthChecked(true);
    if (!loggedIn) return;

    // Al volver a ingresar, preguntar si encontró lo que buscaba en su sesión anterior
    try {
      const rawPending = localStorage.getItem("dc_pending_search_feedback");
      if (rawPending) {
        const parsed = JSON.parse(rawPending) as PendingSearchSession;
        if (parsed.terms && parsed.terms.length > 0) {
          setPendingFeedback(parsed);
        }
      }
    } catch {
      // Ignorar datos corruptos en localStorage
    }

    const onVisibilityReturn = () => {
      if (document.visibilityState === "visible") {
        try {
          const raw = localStorage.getItem("dc_pending_search_feedback");
          if (raw) {
            const parsed = JSON.parse(raw) as PendingSearchSession;
            if (Date.now() - parsed.timestamp > 20_000) {
              setPendingFeedback(parsed);
            }
          }
        } catch {
          // noop
        }
      }
    };
    document.addEventListener("visibilitychange", onVisibilityReturn);

    const saved = loadSavedLocation();
    if (saved) {
      setLatitude(saved.latitude);
      setLongitude(saved.longitude);
      setLocationLabel(saved.label);
      runSearch(undefined, undefined, undefined, undefined, undefined, {
        lat: saved.latitude,
        lon: saved.longitude,
      });
    } else {
      // Al ingresar por primera vez, pedir acceso a ubicación GPS o ingresar calle y altura
      setShowLocationModal(true);
      runSearch(undefined, undefined, undefined, undefined, undefined, {
        lat: DEFAULT_NEUQUEN_LOCATION.latitude,
        lon: DEFAULT_NEUQUEN_LOCATION.longitude,
      });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const addQueryTerm = (termRaw?: string) => {
    const term = (termRaw ?? inputValue).trim();
    if (!term) return;
    setSuggestions([]);
    setShowSuggestions(false);
    setActiveSuggestionIdx(-1);
    if (queries.length >= 5) {
      const msg = "Podés consultar hasta 5 productos o servicios simultáneamente.";
      setError(msg);
      toastInfo(msg);
      return;
    }
    if (queries.some((q) => q.toLowerCase() === term.toLowerCase())) {
      setInputValue("");
      return;
    }
    const next = [...queries, term];
    setQueries(next);
    setInputValue("");
    setError(null);
    runSearch(next);
  };

  const removeQueryTerm = (term: string) => {
    const next = queries.filter((q) => q !== term);
    setQueries(next);
    runSearch(next);
  };

  useEffect(() => {
    if (!isAuthenticated) return;
    const trimmed = inputValue.trim();
    if (trimmed.length < 1) {
      setSuggestions([]);
      setShowSuggestions(false);
      return;
    }
    const timer = setTimeout(async () => {
      try {
        const res = await apiFetch<{
          query: string;
          suggestions: {
            label: string;
            belongs_to: string;
            kind: "PRODUCT" | "SERVICE" | "RUBRO" | "BRAND";
            display: string;
          }[];
        }>(`/consumer/suggest?q=${encodeURIComponent(trimmed)}&scope=${scope}&limit=8`, {
          merchantId: null,
        });
        setSuggestions(res.suggestions);
        setShowSuggestions(res.suggestions.length > 0);
        setActiveSuggestionIdx(-1);
      } catch {
        setSuggestions([]);
        setShowSuggestions(false);
      }
    }, 160);
    return () => clearTimeout(timer);
  }, [inputValue, scope, isAuthenticated]);

  const stopLiveTracking = useCallback(() => {
    if (watchIdRef.current !== null && typeof navigator !== "undefined" && navigator.geolocation) {
      navigator.geolocation.clearWatch(watchIdRef.current);
      watchIdRef.current = null;
    }
    setIsTrackingLive(false);
    setLivePosition(null);
  }, []);

  const startLiveTracking = useCallback(() => {
    if (typeof navigator === "undefined" || !navigator.geolocation) {
      toastError("Tu navegador no soporta seguimiento GPS en tiempo real.");
      return;
    }
    if (watchIdRef.current !== null) {
      navigator.geolocation.clearWatch(watchIdRef.current);
    }

    let firstFix = true;
    setIsTrackingLive(true);

    watchIdRef.current = navigator.geolocation.watchPosition(
      async (pos) => {
        const lat = pos.coords.latitude;
        const lon = pos.coords.longitude;
        const accuracy = pos.coords.accuracy || 15;
        setLivePosition({ lat, lon, accuracy });

        const movedFromSearch = calcMetersBetween(
          lastSearchCenterRef.current.lat,
          lastSearchCenterRef.current.lon,
          lat,
          lon
        );

        // En el primer fix o si el usuario caminó/viajó > 250 m, actualizamos el centro y la búsqueda
        if (firstFix || movedFromSearch >= 250) {
          firstFix = false;
          lastSearchCenterRef.current = { lat, lon };
          setLatitude(lat);
          setLongitude(lon);
          runSearch(undefined, undefined, undefined, undefined, undefined, { lat, lon });
          const readable = await reverseGeocodeCoords(lat, lon);
          const lbl = `${readable} (GPS en vivo)`;
          setLocationLabel(lbl);
          saveUserLocation({ latitude: lat, longitude: lon, label: lbl, source: "gps" });
        }
      },
      (geoErr) => {
        stopLiveTracking();
        if (geoErr.code === geoErr.PERMISSION_DENIED) {
          toastError("Permiso de ubicación denegado. Habilitá el GPS en tu navegador para verte en tiempo real.");
        } else {
          toastError("No se pudo obtener señal GPS en este momento.");
        }
      },
      {
        enableHighAccuracy: true,
        maximumAge: 2000,
        timeout: 15000,
      }
    );
    toastInfo("Seguimiento GPS en tiempo real activado. Tu punto se moverá mientras te desplazás.");
  }, [runSearch, stopLiveTracking, toastError, toastInfo]);

  const toggleLiveTracking = useCallback(() => {
    if (isTrackingLive) {
      stopLiveTracking();
      toastInfo("Seguimiento GPS en tiempo real pausado.");
    } else {
      startLiveTracking();
    }
  }, [isTrackingLive, startLiveTracking, stopLiveTracking, toastInfo]);

  // Limpiar watchPosition al desmontar la página
  useEffect(() => {
    return () => {
      if (watchIdRef.current !== null && typeof navigator !== "undefined" && navigator.geolocation) {
        navigator.geolocation.clearWatch(watchIdRef.current);
      }
    };
  }, []);

  const handleUseGPS = () => {
    if (!navigator.geolocation) {
      setLocError("Tu navegador no soporta geolocalización. Ingresá calle y altura.");
      return;
    }
    setLocLoading(true);
    setLocError(null);
    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        const lat = pos.coords.latitude;
        const lon = pos.coords.longitude;
        lastSearchCenterRef.current = { lat, lon };
        const readable = await reverseGeocodeCoords(lat, lon);
        setLocLoading(false);
        applyLocation({
          latitude: lat,
          longitude: lon,
          label: `${readable} (GPS en vivo)`,
          source: "gps",
        });
        // Activar automáticamente el seguimiento continuo para que el punto se mueva al caminar
        startLiveTracking();
      },
      () => {
        setLocLoading(false);
        setLocError(
          "No se otorgó permiso de GPS. Ingresá tu calle y altura exacta (ej. Av. Argentina 480, CP 8300)."
        );
      },
      { enableHighAccuracy: true, timeout: 10000 }
    );
  };

  const handleSubmitAddress = async (e: React.FormEvent) => {
    e.preventDefault();
    setLocLoading(true);
    setLocError(null);
    setAddressCandidates([]);
    try {
      const candidates = await geocodeExactAddress(streetInput, cpInput);
      if (candidates.length === 1) {
        const c = candidates[0];
        applyLocation({
          latitude: c.latitude,
          longitude: c.longitude,
          label: c.label,
          streetAddress: c.streetAddress,
          postalCode: c.postalCode,
          source: "address",
        });
      } else {
        setAddressCandidates(candidates);
      }
    } catch (err) {
      setLocError(err instanceof Error ? err.message : "No se pudo ubicar la dirección.");
    } finally {
      setLocLoading(false);
    }
  };

  const handleMoveUserPin = useCallback(
    async (newLat: number, newLon: number) => {
      const readable = await reverseGeocodeCoords(newLat, newLon);
      applyLocation({
        latitude: newLat,
        longitude: newLon,
        label: readable,
        source: "pin",
      });
    },
    [applyLocation]
  );

  const openReviewsModal = async (merchant: ConsumerMerchantMatch) => {
    setReviewMerchant(merchant);
    setReviewsData(null);
    setReviewMsg(null);
    try {
      const data = await apiFetch<MerchantReviewsResponse>(
        `/merchants/${merchant.merchant_id}/reviews`,
        { auth: false, merchantId: null }
      );
      setReviewsData(data);
    } catch {
      setReviewsData(null);
    }
  };

  const submitReview = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!reviewMerchant) return;
    if (!getToken()) {
      setReviewMsg("Iniciá sesión para publicar una reseña.");
      return;
    }
    setReviewMsg(null);
    try {
      await apiFetch("/reviews", {
        method: "POST",
        merchantId: null,
        body: JSON.stringify({
          merchant_id: reviewMerchant.merchant_id,
          rating: newRating,
          comment: newComment || null,
          review_token: newReviewToken.trim() || null,
        }),
      });
      setNewComment("");
      setNewReviewToken("");
      setReviewMsg("¡Gracias! Tu reseña fue publicada.");
      await openReviewsModal(reviewMerchant);
      runSearch();
    } catch (err) {
      setReviewMsg(err instanceof Error ? err.message : "No se pudo guardar la reseña.");
    }
  };

  if (!authChecked) {
    return (
      <div className="flex-1 flex items-center justify-center p-6 text-sm text-[var(--color-text-muted)]">
        Verificando sesión...
      </div>
    );
  }

  if (!isAuthenticated) {
    return <LandingHome />;
  }

  return (
    <div className="flex-1 flex flex-col">
      {/* Banner Buscador Multi-Ítem */}
      <section className="bg-[var(--color-secondary-dark)] text-white py-6 px-4 border-b border-white/10">
        <div className="max-w-7xl mx-auto space-y-4">
          <div className="flex flex-col md:flex-row md:items-end justify-between gap-2">
            <div>
              <h1 className="text-2xl md:text-3xl font-extrabold tracking-tight">
                ¿Qué necesitás comprar hoy?
              </h1>
              <p className="text-sm text-blue-200 mt-1">
                Ingresá hasta <strong className="text-[var(--color-accent)]">5 productos o servicios</strong> y te mostramos en el mapa qué comercios cercanos los tienen.
              </p>
            </div>
            <button
              type="button"
              onClick={() => {
                setLocError(null);
                setShowLocationModal(true);
              }}
              className="self-start md:self-auto inline-flex items-center gap-1.5 text-xs font-semibold bg-white/10 hover:bg-white/20 px-3 py-2 rounded-lg transition-colors cursor-pointer border border-white/15"
            >
              <LocateFixed className="w-4 h-4 text-[var(--color-accent)]" />
              <span>{locationLabel}</span>
              <span className="text-[var(--color-accent)] underline ml-1">Cambiar</span>
            </button>
          </div>

          {/* Input de búsqueda + Botón agregar + Sugerencias en vivo */}
          <div className="relative">
            <div className="bg-white rounded-2xl p-2 shadow-lg flex flex-col sm:flex-row gap-2">
              <div className="flex-1 flex items-center gap-2 px-3">
                <Search className="w-5 h-5 text-[var(--color-text-muted)] shrink-0" />
                <input
                  type="text"
                  value={inputValue}
                  onFocus={() => {
                    if (suggestions.length > 0) setShowSuggestions(true);
                  }}
                  onBlur={() => {
                    setTimeout(() => setShowSuggestions(false), 180);
                  }}
                  onChange={(e) => setInputValue(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "ArrowDown" && suggestions.length > 0) {
                      e.preventDefault();
                      setShowSuggestions(true);
                      setActiveSuggestionIdx((prev) =>
                        prev < suggestions.length - 1 ? prev + 1 : 0
                      );
                      return;
                    }
                    if (e.key === "ArrowUp" && suggestions.length > 0) {
                      e.preventDefault();
                      setActiveSuggestionIdx((prev) =>
                        prev > 0 ? prev - 1 : suggestions.length - 1
                      );
                      return;
                    }
                    if (e.key === "Escape") {
                      setShowSuggestions(false);
                      return;
                    }
                    if (e.key === "Enter") {
                      e.preventDefault();
                      if (
                        showSuggestions &&
                        activeSuggestionIdx >= 0 &&
                        suggestions[activeSuggestionIdx]
                      ) {
                        addQueryTerm(suggestions[activeSuggestionIdx].label);
                      } else {
                        addQueryTerm();
                      }
                    }
                  }}
                  placeholder={
                    queries.length >= 5
                      ? "Alcanzaste el máximo de 5 productos/servicios"
                      : "Ej: chocolate, gasista, kiosco, arcor... (escribí para ver sugerencias)"
                  }
                  disabled={queries.length >= 5}
                  className="w-full py-2 text-sm text-[var(--color-text-main)] placeholder:text-slate-400 focus:outline-none disabled:bg-transparent"
                />
              </div>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => addQueryTerm()}
                  disabled={queries.length >= 5 || !inputValue.trim()}
                  className="inline-flex items-center justify-center gap-1.5 px-4 py-2.5 rounded-xl text-sm font-semibold bg-slate-100 hover:bg-slate-200 text-[var(--color-secondary)] disabled:opacity-40 cursor-pointer"
                >
                  <Plus className="w-4 h-4" />
                  Agregar ({queries.length}/5)
                </button>
                <button
                  type="button"
                  onClick={() => runSearch()}
                  disabled={loading || queries.length === 0}
                  className="inline-flex items-center justify-center gap-2 px-6 py-2.5 rounded-xl text-sm font-bold bg-[var(--color-primary)] hover:bg-[var(--color-primary-hover)] text-white shadow-md transition-colors disabled:opacity-50 cursor-pointer"
                >
                  <Search className="w-4 h-4" />
                  {loading ? "Buscando..." : "Buscar"}
                </button>
              </div>
            </div>

            {showSuggestions && suggestions.length > 0 && (
              <div className="absolute left-0 right-0 mt-1.5 bg-white border border-slate-200 rounded-2xl shadow-2xl overflow-hidden z-40">
                <ul className="divide-y divide-slate-100 max-h-72 overflow-y-auto">
                  {suggestions.map((sug, idx) => {
                    const badgeColor =
                      sug.kind === "SERVICE"
                        ? "bg-[#072083]/10 text-[#072083]"
                        : sug.kind === "RUBRO"
                          ? "bg-[#F5B700]/25 text-amber-950"
                          : sug.kind === "BRAND"
                            ? "bg-emerald-100 text-emerald-800"
                            : "bg-[#F85B1A]/15 text-[#F85B1A]";
                    return (
                      <li key={`${sug.kind}-${sug.label}`}>
                        <button
                          type="button"
                          onMouseDown={(e) => {
                            e.preventDefault();
                            addQueryTerm(sug.label);
                          }}
                          className={`w-full px-4 py-2.5 text-left flex items-center justify-between gap-3 text-sm transition-colors cursor-pointer ${
                            idx === activeSuggestionIdx ? "bg-orange-50" : "hover:bg-slate-50"
                          }`}
                        >
                          <span className="font-bold text-slate-900 truncate">
                            {sug.label}{" "}
                            <span className="font-normal text-slate-400">-</span>{" "}
                            <span className="font-semibold text-slate-600">{sug.belongs_to}</span>
                          </span>
                          <span
                            className={`px-2 py-0.5 rounded-full text-[10px] font-extrabold uppercase shrink-0 ${badgeColor}`}
                          >
                            {sug.belongs_to}
                          </span>
                        </button>
                      </li>
                    );
                  })}
                </ul>
              </div>
            )}
          </div>

          {/* Chips activos + Sugerencias rápidas + Filtros */}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2">
              {queries.map((q) => (
                <span
                  key={q}
                  className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-bold bg-[var(--color-primary)] text-white shadow-sm"
                >
                  {q}
                  <button
                    type="button"
                    onClick={() => removeQueryTerm(q)}
                    className="hover:bg-black/20 rounded-full p-0.5 cursor-pointer"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                </span>
              ))}
              {queries.length < 5 && (
                <div className="flex flex-wrap items-center gap-1.5 text-xs text-blue-200">
                  <span>Sugeridos:</span>
                  {QUICK_SUGGESTIONS.filter(
                    (s) => !queries.some((q) => q.toLowerCase() === s.toLowerCase())
                  ).map((s) => (
                    <button
                      key={s}
                      type="button"
                      onClick={() => addQueryTerm(s)}
                      className="px-2.5 py-1 rounded-full bg-white/10 hover:bg-white/20 text-white transition-colors cursor-pointer"
                    >
                      + {s}
                    </button>
                  ))}
                </div>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2 text-xs">
              <select
                value={radiusMeters}
                onChange={(e) => {
                  const val = Number(e.target.value);
                  setRadiusMeters(val);
                  runSearch(undefined, undefined, val);
                }}
                className="bg-white/10 text-white border border-white/20 rounded-lg px-2.5 py-1.5 focus:outline-none"
              >
                <option value={1000} className="text-slate-900">Radio: 1 km</option>
                <option value={3000} className="text-slate-900">Radio: 3 km</option>
                <option value={5000} className="text-slate-900">Radio: 5 km</option>
                <option value={10000} className="text-slate-900">Radio: 10 km</option>
                <option value={25000} className="text-slate-900">Radio: 25 km</option>
              </select>

              <div className="inline-flex rounded-lg bg-white/10 border border-white/20 p-0.5">
                {(
                  [
                    { id: "ALL", label: "Todo" },
                    { id: "PRODUCT", label: "Artículos" },
                    { id: "SERVICE", label: "Servicios" },
                    { id: "RENTAL", label: "Alquiler" },
                  ] as const
                ).map((opt) => (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => {
                      setScope(opt.id);
                      runSearch(undefined, undefined, undefined, opt.id);
                    }}
                    className={`px-2.5 py-1 rounded-md font-bold transition-colors cursor-pointer ${
                      scope === opt.id
                        ? "bg-[var(--color-primary)] text-white"
                        : "text-blue-100 hover:bg-white/10"
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>

              <label className="inline-flex items-center gap-1.5 bg-white/10 border border-white/20 rounded-lg px-2.5 py-1.5 cursor-pointer">
                <input
                  type="checkbox"
                  checked={onlyOpen}
                  onChange={(e) => {
                    setOnlyOpen(e.target.checked);
                    runSearch(undefined, undefined, undefined, undefined, e.target.checked);
                  }}
                  className="accent-[var(--color-primary)]"
                />
                <span>Solo abiertos</span>
              </label>
            </div>
          </div>

          {error && (
            <div className="bg-red-500/20 border border-red-400/40 text-red-100 text-xs px-3 py-2 rounded-lg">
              {error}
            </div>
          )}
        </div>
      </section>

      {/* Split View: Mapa (izquierda) + Listado de Comercios Ordenable (derecha) */}
      {(() => {
        const visibleResults = results.filter((m) => {
          if (onlyWithPrice && !m.show_prices) return false;
          if (minRating4 && parseFloat(m.rating_avg || "0") < 4) return false;
          if (onlyFavorites && !favoriteIds.includes(m.merchant_id)) return false;
          return true;
        });
        const hasQuickFilters = onlyWithPrice || minRating4 || onlyFavorites;

        // Calcular total estimado del combo para comercios con >= 2 ítems con precio visible
        const comboTotals = new Map<string, number>();
        let cheapestFullComboId: string | null = null;
        let cheapestFullComboVal = Number.POSITIVE_INFINITY;
        for (const m of visibleResults) {
          if (!m.show_prices) continue;
          const priced = m.matched_items.filter(
            (it) => !it.price_on_request && it.visible_price !== null
          );
          if (priced.length >= 2) {
            const sum = priced.reduce((acc, it) => acc + parseFloat(it.visible_price || "0"), 0);
            if (sum > 0) {
              comboTotals.set(m.merchant_id, sum);
              if (m.matched_count === m.total_queries && sum < cheapestFullComboVal) {
                cheapestFullComboVal = sum;
                cheapestFullComboId = m.merchant_id;
              }
            }
          }
        }

        return (
          <section className="flex-1 max-w-7xl w-full mx-auto px-4 py-5 grid grid-cols-1 lg:grid-cols-12 gap-5">
            {/* Mapa Interactivo */}
            <div
              ref={mapContainerRef}
              className="lg:col-span-7 h-[460px] lg:h-[calc(100vh-270px)] lg:sticky lg:top-20"
            >
              <ConsumerMap
                centerLat={latitude}
                centerLon={longitude}
                radiusMeters={radiusMeters}
                merchants={visibleResults}
                selectedMerchantId={selectedMerchantId}
                onSelectMerchant={setSelectedMerchantId}
                onMoveUserLocation={handleMoveUserPin}
                livePosition={livePosition}
                isTrackingLive={isTrackingLive}
                onToggleLiveTracking={toggleLiveTracking}
              />
            </div>

            {/* Listado Lateral de Locales Coincidentes */}
            <div className="lg:col-span-5 flex flex-col gap-3">
              <div className="bg-[var(--color-surface)] rounded-xl p-3 border border-slate-200 shadow-xs space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="text-sm font-bold text-[var(--color-text-main)]">
                    {visibleResults.length}{" "}
                    {visibleResults.length === 1 ? "comercio encontrado" : "comercios encontrados"}
                  </div>
                  <div className="flex items-center gap-1 text-xs">
                    {(
                      [
                        { id: "matches", label: "Coincidencias" },
                        { id: "distance", label: "Cercanía" },
                        { id: "rating", label: "Reseñas" },
                      ] as const
                    ).map((opt) => (
                      <button
                        key={opt.id}
                        type="button"
                        onClick={() => {
                          setSortBy(opt.id);
                          runSearch(undefined, opt.id);
                        }}
                        className={`px-2.5 py-1.5 rounded-lg font-semibold transition-colors cursor-pointer ${
                          sortBy === opt.id
                            ? "bg-[var(--color-secondary)] text-white"
                            : "bg-slate-100 text-[var(--color-text-muted)] hover:bg-slate-200"
                        }`}
                      >
                        {opt.label}
                      </button>
                    ))}
                  </div>
                </div>

                {/* Filtros rápidos sobre los resultados */}
                <div className="flex flex-wrap items-center gap-1.5 pt-2 border-t border-slate-100 text-[11px]">
                  <button
                    type="button"
                    onClick={() => setOnlyWithPrice((v) => !v)}
                    className={`px-2.5 py-1 rounded-full font-bold border transition-colors cursor-pointer ${
                      onlyWithPrice
                        ? "bg-[var(--color-primary)] text-white border-[var(--color-primary)]"
                        : "bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100"
                    }`}
                  >
                    Solo con precio visible
                  </button>
                  <button
                    type="button"
                    onClick={() => setMinRating4((v) => !v)}
                    className={`px-2.5 py-1 rounded-full font-bold border transition-colors cursor-pointer ${
                      minRating4
                        ? "bg-[var(--color-accent)] text-slate-900 border-[var(--color-accent)]"
                        : "bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100"
                    }`}
                  >
                    ★ 4+ reseñas
                  </button>
                  <button
                    type="button"
                    onClick={() => setOnlyFavorites((v) => !v)}
                    className={`px-2.5 py-1 rounded-full font-bold border transition-colors cursor-pointer ${
                      onlyFavorites
                        ? "bg-rose-600 text-white border-rose-600"
                        : "bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100"
                    }`}
                  >
                    ♥ Favoritos ({favoriteIds.length})
                  </button>
                  {hasQuickFilters && (
                    <button
                      type="button"
                      onClick={() => {
                        setOnlyWithPrice(false);
                        setMinRating4(false);
                        setOnlyFavorites(false);
                      }}
                      className="px-2 py-1 rounded-full font-semibold text-red-600 hover:bg-red-50 cursor-pointer ml-auto"
                    >
                      Limpiar filtros
                    </button>
                  )}
                </div>

                {/* Historial de búsquedas recientes */}
                {recentHistory.length > 1 && (
                  <div className="flex flex-wrap items-center gap-1.5 pt-1.5 border-t border-slate-100 text-[10px] text-slate-500">
                    <span className="font-bold">Recientes:</span>
                    {recentHistory.slice(0, 3).map((hist, idx) => (
                      <button
                        key={idx}
                        type="button"
                        onClick={() => {
                          setQueries(hist);
                          void runSearch(hist);
                        }}
                        className="px-2 py-0.5 rounded-md bg-slate-100 hover:bg-slate-200 text-slate-700 font-semibold cursor-pointer"
                      >
                        {hist.join(" + ")}
                      </button>
                    ))}
                  </div>
                )}
              </div>

              {loading && visibleResults.length === 0 ? (
                <div className="space-y-3">
                  {[1, 2, 3].map((sk) => (
                    <div
                      key={sk}
                      className="bg-[var(--color-surface)] rounded-2xl p-4 border border-slate-200 animate-pulse space-y-3"
                    >
                      <div className="h-4 bg-slate-200 rounded w-2/3" />
                      <div className="h-3 bg-slate-100 rounded w-1/2" />
                      <div className="h-8 bg-slate-100 rounded-xl w-full" />
                    </div>
                  ))}
                </div>
              ) : visibleResults.length === 0 && !loading ? (
                <div className="bg-[var(--color-surface)] rounded-2xl p-8 border border-slate-200 text-center space-y-2">
                  <Store className="w-10 h-10 text-slate-300 mx-auto" />
                  <p className="font-semibold text-[var(--color-text-main)]">
                    {queries.length === 0
                      ? "Ingresá el artículo, servicio o alquiler que estás buscando."
                      : "No encontramos comercios con esos filtros en este radio."}
                  </p>
                  <p className="text-xs text-[var(--color-text-muted)]">
                    {queries.length === 0 ? (
                      "Escribí en el buscador superior y presioná Enter o elegí una sugerencia rápida."
                    ) : (
                      <>
                        Probá quitar filtros, ampliar el radio o cargar un local desde el{" "}
                        <Link
                          href="/comercio"
                          className="text-[var(--color-primary)] font-semibold underline"
                        >
                          Portal Comercio
                        </Link>
                        .
                      </>
                    )}
                  </p>
                </div>
              ) : (
                <div className="space-y-3">
                  {visibleResults.map((m) => {
                const isSelected = m.merchant_id === selectedMerchantId;
                const liveDistM = livePosition
                  ? calcMetersBetween(livePosition.lat, livePosition.lon, m.latitude, m.longitude)
                  : m.distance_meters;
                const distLabel =
                  liveDistM < 1000 ? `${liveDistM} m` : `${(liveDistM / 1000).toFixed(2)} km`;

                return (
                  <article
                    key={m.merchant_id}
                    onClick={() => setSelectedMerchantId(m.merchant_id)}
                    className={`bg-[var(--color-surface)] rounded-2xl p-4 border-2 transition-all cursor-pointer shadow-xs hover:shadow-md ${
                      isSelected
                        ? "border-[var(--color-primary)] ring-2 ring-[var(--color-primary)]/20"
                        : "border-slate-200"
                    }`}
                  >
                    {m.storefront_image_url && (
                      <div className="mb-3 -mt-1 -mx-1 overflow-hidden rounded-xl border border-slate-200">
                        <img
                          src={resolveMediaUrl(m.storefront_image_url) || ""}
                          alt={`Fachada de ${m.business_name}`}
                          className="w-full h-32 object-cover"
                        />
                      </div>
                    )}
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <h2 className="font-bold text-base text-[var(--color-text-main)] truncate">
                            {m.business_name}
                          </h2>
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              toggleFavorite(m.merchant_id, m.business_name);
                            }}
                            title={
                              favoriteIds.includes(m.merchant_id)
                                ? "Quitar de favoritos"
                                : "Guardar en favoritos"
                            }
                            className="p-1 rounded-full hover:bg-rose-50 cursor-pointer"
                          >
                            <Heart
                              className={`w-4 h-4 ${
                                favoriteIds.includes(m.merchant_id)
                                  ? "fill-rose-500 text-rose-500"
                                  : "text-slate-400"
                              }`}
                            />
                          </button>
                          <span
                            className={`text-[11px] font-bold px-2 py-0.5 rounded-full ${
                              m.is_open_now
                                ? "bg-emerald-100 text-emerald-700"
                                : "bg-slate-100 text-slate-500"
                            }`}
                          >
                            {m.is_open_now ? "Abierto ahora" : "Cerrado"}
                          </span>
                        </div>
                        <p className="text-xs text-[var(--color-text-muted)] flex items-center gap-1 mt-1">
                          <MapPin className="w-3.5 h-3.5 text-[var(--color-primary)] shrink-0" />
                          <span className="truncate">{m.address_text}, {m.city}</span>
                          <span className="font-bold text-[var(--color-secondary)] ml-1 shrink-0">
                            · {distLabel}
                          </span>
                        </p>
                      </div>

                      {/* Badge Naranja Goku con número de coincidencias */}
                      <div
                        className="shrink-0 flex flex-col items-center justify-center px-3 py-1.5 rounded-xl bg-[var(--color-primary)] text-white shadow-sm"
                        title="Cantidad de productos/servicios que coinciden"
                      >
                        <span className="text-lg font-extrabold leading-none">
                          {m.matched_count}
                        </span>
                        <span className="text-[10px] font-medium opacity-90">
                          de {m.total_queries}
                        </span>
                      </div>
                    </div>

                    {/* Rating + Horarios hoy */}
                    <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 text-xs">
                      <div className="flex items-center gap-1">
                        <Star
                          className="w-4 h-4 fill-[var(--color-accent)] text-[var(--color-accent)]"
                        />
                        <span className="font-bold text-[var(--color-text-main)]">
                          {Number(m.rating_avg).toFixed(1)}
                        </span>
                        <span className="text-[var(--color-text-muted)]">
                          ({m.review_count} {m.review_count === 1 ? "reseña" : "reseñas"})
                        </span>
                      </div>
                      <div className="flex items-center gap-1 text-[var(--color-text-muted)]">
                        <Clock className="w-3.5 h-3.5" />
                        {m.today_hours.length > 0
                          ? m.today_hours.map((s) => `${s.open}-${s.close}`).join(" / ")
                          : "Sin horario cargado hoy"}
                      </div>
                    </div>

                    {/* Ítems coincidentes */}
                    <div className="mt-3 pt-3 border-t border-slate-100 space-y-1.5">
                      {m.matched_items.map((item) => (
                        <div
                          key={`${m.merchant_id}-${item.merchant_item_id}`}
                          className="flex items-center justify-between gap-2 text-xs bg-slate-50 px-2.5 py-1.5 rounded-lg"
                        >
                          <div className="min-w-0">
                            <span className="inline-block text-[10px] font-bold uppercase px-1.5 py-0.5 rounded bg-[var(--color-secondary)]/10 text-[var(--color-secondary)] mr-1.5">
                              {item.item_kind === "PRODUCT" ? "Prod" : "Serv"}
                            </span>
                            <span className="font-medium text-[var(--color-text-main)]">
                              {item.name}
                            </span>
                          </div>
                          <span className="font-bold shrink-0">
                            {item.price_on_request ? (
                              <span className="text-emerald-700">Consultar WhatsApp</span>
                            ) : (
                              <span className="text-[var(--color-secondary)]">
                                {item.price_type === "FROM" ? "Desde " : ""}
                                {formatARS(item.visible_price)}
                              </span>
                            )}
                          </span>
                        </div>
                      ))}
                    </div>

                    {/* Total estimado del Combo cuando hay >= 2 precios visibles */}
                    {comboTotals.has(m.merchant_id) && (
                      <div
                        className={`mt-2.5 px-3 py-2 rounded-xl text-xs flex items-center justify-between gap-2 ${
                          cheapestFullComboId === m.merchant_id
                            ? "bg-emerald-50 border border-emerald-300 text-emerald-900"
                            : "bg-blue-50/70 border border-blue-200 text-[var(--color-secondary)]"
                        }`}
                      >
                        <span className="font-bold">
                          {cheapestFullComboId === m.merchant_id
                            ? "★ Mejor precio del combo"
                            : "Total estimado del combo"}
                        </span>
                        <span className="font-extrabold text-sm">
                          {formatARS(comboTotals.get(m.merchant_id))}
                        </span>
                      </div>
                    )}

                    {/* Acciones */}
                    <div className="mt-3 flex flex-wrap items-center gap-2">
                      <a
                        href={m.whatsapp_inquiry_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        onClick={(e) => e.stopPropagation()}
                        className="flex-1 inline-flex items-center justify-center gap-1.5 py-2 px-3 rounded-xl text-xs font-bold bg-emerald-600 hover:bg-emerald-700 text-white transition-colors"
                      >
                        <MessageCircle className="w-4 h-4" />
                        {m.show_prices ? "WhatsApp" : "Consultar WhatsApp"}
                      </a>
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          setSelectedMerchantId(m.merchant_id);
                          toastInfo(`Marcando camino a "${m.business_name}" en el mapa.`);
                          mapContainerRef.current?.scrollIntoView({
                            behavior: "smooth",
                            block: "nearest",
                          });
                        }}
                        title="Marcar camino en el mapa de DondeCompro"
                        className={`inline-flex items-center justify-center gap-1.5 py-2 px-3 rounded-xl text-xs font-bold transition-colors cursor-pointer ${
                          isSelected
                            ? "bg-[var(--color-secondary)] text-white shadow-xs"
                            : "bg-blue-50 hover:bg-blue-100 text-[var(--color-secondary)]"
                        }`}
                      >
                        <Navigation className="w-3.5 h-3.5" />
                        {isSelected ? "Ruta en mapa" : "Cómo llegar"}
                      </button>
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          openReviewsModal(m);
                        }}
                        className="inline-flex items-center justify-center gap-1.5 py-2 px-3 rounded-xl text-xs font-bold bg-slate-100 hover:bg-slate-200 text-[var(--color-secondary)] transition-colors cursor-pointer"
                      >
                        <Star className="w-3.5 h-3.5 text-[var(--color-accent)] fill-[var(--color-accent)]" />
                        Reseñas
                      </button>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </div>
      </section>
        );
      })()}

      {/* Modal Inicial de Ubicación Exacta: GPS o Calle y Altura + CP */}
      {showLocationModal && (
        <div className="fixed inset-0 z-[100] bg-slate-950/65 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-[var(--color-surface)] rounded-2xl max-w-md w-full p-6 shadow-2xl border border-slate-200 space-y-5">
            <div className="flex items-start justify-between gap-2">
              <div className="flex items-center gap-3">
                <div className="w-11 h-11 rounded-2xl bg-[var(--color-primary)] text-white flex items-center justify-center shadow-md shrink-0">
                  <MapPin className="w-6 h-6" />
                </div>
                <div>
                  <h2 className="text-lg font-extrabold text-[var(--color-secondary)] leading-tight">
                    Indicá tu ubicación exacta
                  </h2>
                  <p className="text-xs text-[var(--color-text-muted)] mt-0.5">
                    Usá tu GPS o ingresá <strong>calle y altura</strong> para calcular exactamente
                    qué local tenés más cerca.
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setShowLocationModal(false)}
                className="p-1 rounded-lg hover:bg-slate-100 text-slate-400 hover:text-slate-700 cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {/* Opción 1: GPS de alta precisión */}
            <button
              type="button"
              disabled={locLoading}
              onClick={handleUseGPS}
              className="w-full flex items-center justify-center gap-2 py-3 px-4 rounded-xl text-sm font-bold bg-[var(--color-primary)] hover:bg-[var(--color-primary-hover)] text-white shadow-md transition-colors cursor-pointer disabled:opacity-50"
            >
              <LocateFixed className="w-5 h-5" />
              {locLoading ? "Obteniendo ubicación..." : "Permitir acceso a mi ubicación (GPS)"}
            </button>

            <div className="relative flex items-center">
              <div className="flex-grow border-t border-slate-200" />
              <span className="px-3 text-[11px] font-semibold uppercase text-slate-400">
                o ingresá calle, altura y CP
              </span>
              <div className="flex-grow border-t border-slate-200" />
            </div>

            {/* Opción 2: Calle y Altura + Código Postal */}
            <form onSubmit={handleSubmitAddress} className="space-y-3">
              <div className="grid grid-cols-12 gap-2">
                <div className="col-span-8">
                  <label className="block text-[11px] font-bold text-slate-600 mb-1">
                    Calle y altura
                  </label>
                  <input
                    type="text"
                    required
                    value={streetInput}
                    onChange={(e) => setStreetInput(e.target.value)}
                    placeholder="Ej: Av. Argentina 480"
                    className="w-full rounded-xl border border-slate-300 px-3 py-2.5 text-sm font-medium text-[var(--color-text-main)] focus:outline-none focus:border-[var(--color-secondary)]"
                  />
                </div>
                <div className="col-span-4">
                  <label className="block text-[11px] font-bold text-slate-600 mb-1">
                    CP / Localidad
                  </label>
                  <input
                    type="text"
                    required
                    value={cpInput}
                    onChange={(e) => setCpInput(e.target.value)}
                    placeholder="8300"
                    className="w-full rounded-xl border border-slate-300 px-3 py-2.5 text-sm font-semibold text-[var(--color-text-main)] focus:outline-none focus:border-[var(--color-secondary)]"
                  />
                </div>
              </div>

              <button
                type="submit"
                disabled={locLoading || !streetInput.trim()}
                className="w-full py-2.5 rounded-xl text-sm font-bold bg-[var(--color-secondary)] hover:bg-[var(--color-secondary-dark)] text-white transition-colors cursor-pointer disabled:opacity-50"
              >
                {locLoading ? "Buscando dirección exacta..." : "Confirmar calle y altura"}
              </button>

              {/* Coincidencias exactas cuando Georef/OSM devuelve más de una */}
              {addressCandidates.length > 0 && (
                <div className="space-y-1.5 pt-1">
                  <p className="text-[11px] font-bold text-[var(--color-secondary)]">
                    Seleccioná tu dirección exacta:
                  </p>
                  {addressCandidates.map((cand, idx) => (
                    <button
                      key={`${cand.latitude}-${cand.longitude}-${idx}`}
                      type="button"
                      onClick={() =>
                        applyLocation({
                          latitude: cand.latitude,
                          longitude: cand.longitude,
                          label: cand.label,
                          streetAddress: cand.streetAddress,
                          postalCode: cand.postalCode,
                          source: "address",
                        })
                      }
                      className="w-full text-left px-3 py-2 rounded-xl border border-slate-200 hover:border-[var(--color-primary)] hover:bg-orange-50/50 text-xs font-medium text-[var(--color-text-main)] flex items-center gap-2 cursor-pointer"
                    >
                      <MapPin className="w-3.5 h-3.5 text-[var(--color-primary)] shrink-0" />
                      <span>{cand.label}</span>
                    </button>
                  ))}
                </div>
              )}

              {/* Ejemplos rápidos en Neuquén Capital CP 8300 */}
              <div className="space-y-1">
                <p className="text-[11px] text-[var(--color-text-muted)]">
                  Ejemplos rápidos en Neuquén Capital (CP 8300):
                </p>
                <div className="flex flex-wrap gap-1.5 text-[11px]">
                  {[
                    "Av. Argentina 480",
                    "Av. Olascoaga 720",
                    "Belgrano 1250",
                    "Alberdi 1150",
                  ].map((example) => (
                    <button
                      key={example}
                      type="button"
                      onClick={async () => {
                        setStreetInput(example);
                        setCpInput("8300");
                        setLocLoading(true);
                        setLocError(null);
                        try {
                          const cands = await geocodeExactAddress(example, "8300");
                          const first = cands[0];
                          applyLocation({
                            latitude: first.latitude,
                            longitude: first.longitude,
                            label: first.label,
                            streetAddress: first.streetAddress,
                            postalCode: "8300",
                            source: "address",
                          });
                        } catch (err) {
                          setLocError(err instanceof Error ? err.message : "Error de geocodificación.");
                        } finally {
                          setLocLoading(false);
                        }
                      }}
                      className="px-2.5 py-1 rounded-full bg-slate-100 hover:bg-blue-50 text-[var(--color-secondary)] font-semibold cursor-pointer"
                    >
                      {example}
                    </button>
                  ))}
                </div>
              </div>
            </form>

            {locError && (
              <div className="bg-red-50 border border-red-200 text-red-700 text-xs px-3 py-2 rounded-lg">
                {locError}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Modal de Reseñas del Comercio */}
      {reviewMerchant && (
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4">
          <div className="bg-[var(--color-surface)] rounded-2xl max-w-lg w-full max-h-[85vh] overflow-y-auto p-6 shadow-2xl space-y-4">
            <div className="flex items-start justify-between gap-2">
              <div>
                <h3 className="text-lg font-extrabold text-[var(--color-text-main)]">
                  Reseñas — {reviewMerchant.business_name}
                </h3>
                <p className="text-xs text-[var(--color-text-muted)]">
                  Calificación promedio: ★ {reviewsData ? Number(reviewsData.rating_avg).toFixed(1) : Number(reviewMerchant.rating_avg).toFixed(1)} ({reviewsData?.review_count ?? reviewMerchant.review_count})
                </p>
              </div>
              <button
                onClick={() => setReviewMerchant(null)}
                className="p-1 rounded-lg hover:bg-slate-100 cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={submitReview} className="bg-slate-50 p-4 rounded-xl border border-slate-200 space-y-3">
              <p className="text-xs font-bold text-[var(--color-secondary)]">
                Dejá tu reseña luego de comprar
              </p>
              <div className="flex items-center gap-1">
                {[1, 2, 3, 4, 5].map((star) => (
                  <button
                    key={star}
                    type="button"
                    onClick={() => setNewRating(star)}
                    className="p-1 cursor-pointer"
                  >
                    <Star
                      className={`w-6 h-6 ${
                        star <= newRating
                          ? "fill-[var(--color-accent)] text-[var(--color-accent)]"
                          : "text-slate-300"
                      }`}
                    />
                  </button>
                ))}
              </div>
              <textarea
                value={newComment}
                onChange={(e) => setNewComment(e.target.value)}
                rows={2}
                placeholder="Contá cómo fue tu experiencia en el local..."
                className="w-full text-sm rounded-lg border border-slate-300 px-3 py-2 focus:outline-none focus:border-[var(--color-primary)]"
              />
              <input
                type="text"
                value={newReviewToken}
                onChange={(e) => setNewReviewToken(e.target.value)}
                placeholder="Código de ticket POS opcional (REV-...) para compra verificada"
                className="w-full text-xs rounded-lg border border-slate-300 px-3 py-2 focus:outline-none focus:border-[var(--color-primary)]"
              />
              {reviewMsg && (
                <p className="text-xs font-medium text-[var(--color-secondary)]">{reviewMsg}</p>
              )}
              <button
                type="submit"
                className="w-full py-2 rounded-xl text-sm font-bold bg-[var(--color-primary)] hover:bg-[var(--color-primary-hover)] text-white cursor-pointer"
              >
                Publicar reseña
              </button>
            </form>

            <div className="space-y-3">
              {reviewsData && reviewsData.reviews.length > 0 ? (
                reviewsData.reviews.map((rev) => (
                  <div key={rev.id} className="border border-slate-200 rounded-xl p-3 space-y-1.5">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-bold text-[var(--color-text-main)]">
                        {rev.consumer_name}
                        {rev.is_verified_purchase && (
                          <span className="ml-2 px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-700 text-[10px]">
                            Compra verificada
                          </span>
                        )}
                      </span>
                      <span className="font-bold text-[var(--color-accent)]">
                        {"★".repeat(rev.rating)}
                      </span>
                    </div>
                    {rev.comment && <p className="text-sm text-slate-700">{rev.comment}</p>}
                    {rev.merchant_reply && (
                      <div className="bg-blue-50 border-l-2 border-[var(--color-secondary)] pl-2.5 py-1 text-xs text-slate-700">
                        <strong>Respuesta del comercio:</strong> {rev.merchant_reply}
                      </div>
                    )}
                  </div>
                ))
              ) : (
                <p className="text-xs text-center text-[var(--color-text-muted)] py-4">
                  Todavía no hay reseñas para este local. ¡Sé el primero en opinar!
                </p>
              )}
            </div>
          </div>
        </div>
      )}

      {pendingFeedback && (
        <SearchFeedbackModal
          session={pendingFeedback}
          onClose={() => {
            localStorage.removeItem("dc_pending_search_feedback");
            setPendingFeedback(null);
          }}
        />
      )}
    </div>
  );
}
