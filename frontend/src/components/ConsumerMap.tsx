"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import L from "leaflet";
import { Car, Crosshair, Footprints, Loader2, Navigation, Radio } from "lucide-react";
import { apiFetch } from "@/lib/api";
import type { ConsumerMerchantMatch } from "@/lib/types";

export interface LiveGpsPosition {
  lat: number;
  lon: number;
  accuracy: number;
}

type TravelMode = "walking" | "driving";

interface StreetRouteData {
  mode: TravelMode;
  source: "OSRM_DE" | "OSRM_PUBLIC" | "FALLBACK_DIRECT";
  distance_meters: number;
  duration_seconds: number;
  coordinates: [number, number][];
}

interface ConsumerMapProps {
  centerLat: number;
  centerLon: number;
  radiusMeters: number;
  merchants: ConsumerMerchantMatch[];
  selectedMerchantId: string | null;
  onSelectMerchant: (merchantId: string) => void;
  onMoveUserLocation?: (lat: number, lon: number) => void;
  livePosition?: LiveGpsPosition | null;
  isTrackingLive?: boolean;
  onToggleLiveTracking?: () => void;
}

/** Distancia Haversine en metros entre dos coordenadas WGS84 */
function haversineMeters(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const R = 6371000;
  const toRad = (deg: number) => (deg * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLon = toRad(lon2 - lon1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2;
  return Math.round(2 * R * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a)));
}

export default function ConsumerMap({
  centerLat,
  centerLon,
  radiusMeters,
  merchants,
  selectedMerchantId,
  onSelectMerchant,
  onMoveUserLocation,
  livePosition = null,
  isTrackingLive = false,
  onToggleLiveTracking,
}: ConsumerMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const merchantsLayerRef = useRef<L.LayerGroup | null>(null);
  const routeLayerRef = useRef<L.LayerGroup | null>(null);
  const userMarkerRef = useRef<L.Marker | null>(null);
  const accuracyCircleRef = useRef<L.Circle | null>(null);

  const [followCamera, setFollowCamera] = useState(true);
  const [travelMode, setTravelMode] = useState<TravelMode>("walking");
  const [routeData, setRouteData] = useState<StreetRouteData | null>(null);
  const [routeLoading, setRouteLoading] = useState(false);

  // Evita recalcular la ruta en cada metro; solo recalcula al moverse >= 25 m o cambiar destino/modo
  const lastRoutedKeyRef = useRef<{
    merchantId: string;
    mode: TravelMode;
    lat: number;
    lon: number;
  } | null>(null);

  const effectiveLat = livePosition ? livePosition.lat : centerLat;
  const effectiveLon = livePosition ? livePosition.lon : centerLon;

  const selectedMerchant = useMemo(
    () => merchants.find((m) => m.merchant_id === selectedMerchantId) ?? null,
    [merchants, selectedMerchantId]
  );

  // Distancia directa en tiempo real para detectar llegada (<= 40 m)
  const directDistToSelected = useMemo(() => {
    if (!selectedMerchant) return null;
    return haversineMeters(
      effectiveLat,
      effectiveLon,
      selectedMerchant.latitude,
      selectedMerchant.longitude
    );
  }, [selectedMerchant, effectiveLat, effectiveLon]);

  // 1. Inicializar mapa Leaflet una sola vez
  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = L.map(containerRef.current, {
      center: [centerLat, centerLon],
      zoom: 14,
      zoomControl: true,
    });

    const ignAttribution =
      '<a href="https://www.ign.gob.ar/AreaServicios/Argenmap/IntroduccionV2" target="_blank">Instituto Geográfico Nacional (Argenmap)</a> + <a href="https://www.openstreetmap.org/copyright" target="_blank">OpenStreetMap</a>';

    const argenmapBase = L.tileLayer(
      "https://wms.ign.gob.ar/geoserver/gwc/service/tms/1.0.0/capabaseargenmap@EPSG%3A3857@png/{z}/{x}/{-y}.png",
      { attribution: ignAttribution, minZoom: 3, maxZoom: 18 }
    );
    const argenmapGris = L.tileLayer(
      "https://wms.ign.gob.ar/geoserver/gwc/service/tms/1.0.0/mapabase_gris@EPSG%3A3857@png/{z}/{x}/{-y}.png",
      { attribution: ignAttribution, minZoom: 3, maxZoom: 18 }
    );
    const argenmapTopo = L.tileLayer(
      "https://wms.ign.gob.ar/geoserver/gwc/service/tms/1.0.0/mapabase_topo@EPSG%3A3857@png/{z}/{x}/{-y}.png",
      { attribution: ignAttribution, minZoom: 3, maxZoom: 18 }
    );
    const argenmapHibrido = L.tileLayer(
      "https://wms.ign.gob.ar/geoserver/gwc/service/tms/1.0.0/mapabase_hibrido@EPSG%3A3857@png/{z}/{x}/{-y}.png",
      { attribution: ignAttribution, minZoom: 3, maxZoom: 18 }
    );
    const osmLayer = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19,
    });

    argenmapBase.addTo(map);

    L.control
      .layers(
        {
          "Argenmap (IGN)": argenmapBase,
          "Argenmap Gris (IGN)": argenmapGris,
          "Argenmap Topográfico (IGN)": argenmapTopo,
          "Argenmap Híbrido (IGN)": argenmapHibrido,
          OpenStreetMap: osmLayer,
        },
        undefined,
        { position: "topright" }
      )
      .addTo(map);

    map.on("dragstart", () => {
      setFollowCamera(false);
    });

    mapRef.current = map;
    merchantsLayerRef.current = L.layerGroup().addTo(map);
    routeLayerRef.current = L.layerGroup().addTo(map);

    return () => {
      map.remove();
      mapRef.current = null;
      merchantsLayerRef.current = null;
      routeLayerRef.current = null;
      userMarkerRef.current = null;
      accuracyCircleRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // 2. Capa de comercios y radio de búsqueda
  useEffect(() => {
    const map = mapRef.current;
    const group = merchantsLayerRef.current;
    if (!map || !group) return;

    group.clearLayers();

    // Radio de búsqueda en Azul Vegeta (#072083)
    L.circle([centerLat, centerLon], {
      radius: radiusMeters,
      color: "#072083",
      weight: 1.5,
      fillColor: "#072083",
      fillOpacity: 0.05,
      dashArray: "6 6",
    }).addTo(group);

    const boundsPoints: L.LatLngExpression[] = [[effectiveLat, effectiveLon]];

    merchants.forEach((m) => {
      const isSelected = m.merchant_id === selectedMerchantId;
      const icon = L.divIcon({
        className: "",
        html: `<div class="dc-orange-marker ${isSelected ? "is-selected" : ""}">${m.marker_badge_count}</div>`,
        iconSize: [38, 38],
        iconAnchor: [19, 19],
      });

      const marker = L.marker([m.latitude, m.longitude], {
        icon,
        zIndexOffset: isSelected ? 1000 : 200,
      });

      const distM = livePosition
        ? haversineMeters(livePosition.lat, livePosition.lon, m.latitude, m.longitude)
        : m.distance_meters;
      const distLabel = distM < 1000 ? `${distM} m` : `${(distM / 1000).toFixed(2)} km`;

      marker.bindPopup(
        `<div style="min-width:170px;font-family:Inter,sans-serif;">
          <div style="font-weight:700;color:#0F172A;font-size:14px;">${m.business_name}</div>
          <div style="color:#64748B;font-size:12px;margin-top:2px;">${m.address_text}</div>
          <div style="margin-top:6px;display:flex;gap:8px;align-items:center;font-size:12px;">
            <span style="background:#F85B1A;color:#fff;padding:2px 8px;border-radius:999px;font-weight:700;">
              ${m.matched_count}/${m.total_queries} coincidencias
            </span>
            <span style="color:#072083;font-weight:600;">${distLabel}</span>
          </div>
        </div>`
      );

      marker.on("click", () => {
        onSelectMerchant(m.merchant_id);
      });

      marker.addTo(group);
      boundsPoints.push([m.latitude, m.longitude]);
    });

    if (!selectedMerchant && !isTrackingLive) {
      if (boundsPoints.length > 1) {
        map.fitBounds(L.latLngBounds(boundsPoints), { padding: [50, 50], maxZoom: 15 });
      } else {
        map.setView([centerLat, centerLon], 14);
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [centerLat, centerLon, radiusMeters, merchants, selectedMerchantId, onSelectMerchant]);

  // 3. Solicitar ruta real por calles (respetando sentidos de circulación en modo auto)
  useEffect(() => {
    if (!selectedMerchant) {
      setRouteData(null);
      lastRoutedKeyRef.current = null;
      return;
    }

    const prev = lastRoutedKeyRef.current;
    const sameMerchantAndMode =
      prev !== null &&
      prev.merchantId === selectedMerchant.merchant_id &&
      prev.mode === travelMode;
    const movedSinceRoute = prev
      ? haversineMeters(prev.lat, prev.lon, effectiveLat, effectiveLon)
      : Number.POSITIVE_INFINITY;

    if (sameMerchantAndMode && movedSinceRoute < 25) {
      return;
    }

    let cancelled = false;
    const timer = setTimeout(async () => {
      setRouteLoading(true);
      try {
        const res = await apiFetch<StreetRouteData>("/geo/route", {
          method: "POST",
          auth: false,
          merchantId: null,
          body: JSON.stringify({
            origin_lat: effectiveLat,
            origin_lon: effectiveLon,
            dest_lat: selectedMerchant.latitude,
            dest_lon: selectedMerchant.longitude,
            mode: travelMode,
          }),
        });
        if (!cancelled) {
          setRouteData(res);
          lastRoutedKeyRef.current = {
            merchantId: selectedMerchant.merchant_id,
            mode: travelMode,
            lat: effectiveLat,
            lon: effectiveLon,
          };
          // Encuadrar la ruta completa al seleccionar el local o cambiar el modo de viaje
          const map = mapRef.current;
          if (map && !sameMerchantAndMode && res.coordinates.length >= 2) {
            map.fitBounds(L.latLngBounds(res.coordinates), {
              paddingTopLeft: [50, 90],
              paddingBottomRight: [50, 70],
              maxZoom: 17,
            });
          }
        }
      } catch {
        if (!cancelled) {
          setRouteData(null);
        }
      } finally {
        if (!cancelled) setRouteLoading(false);
      }
    }, sameMerchantAndMode ? 500 : 0);

    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [selectedMerchant, travelMode, effectiveLat, effectiveLon]);

  // 4. Dibujar la ruta real por calles en su propia capa
  useEffect(() => {
    const group = routeLayerRef.current;
    if (!group) return;
    group.clearLayers();

    if (!routeData || routeData.coordinates.length < 2) return;

    const isDriving = routeData.mode === "driving";

    // Halo blanco exterior para máximo contraste sobre Argenmap y OSM
    L.polyline(routeData.coordinates, {
      color: "#FFFFFF",
      weight: 8,
      opacity: 0.9,
      lineJoin: "round",
      lineCap: "round",
    }).addTo(group);

    // Línea principal: sólida Azul Vegeta para Auto (respeta sentido de calles), punteada Naranja para Caminando
    L.polyline(routeData.coordinates, {
      color: isDriving ? "#072083" : "#F85B1A",
      weight: 4.5,
      opacity: 0.95,
      dashArray: isDriving ? undefined : "8 8",
      lineJoin: "round",
      lineCap: "round",
    }).addTo(group);
  }, [routeData]);

  // 5. Capa del usuario en tiempo real (se mueve suavemente sin redibujar el resto del mapa)
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    const icon = L.divIcon({
      className: "",
      html: isTrackingLive
        ? `<div class="dc-user-marker-live" title="Tu ubicación GPS en tiempo real"></div>`
        : `<div class="dc-user-marker" title="Tu ubicación exacta (arrastrá para ajustar)"></div>`,
      iconSize: isTrackingLive ? [20, 20] : [18, 18],
      iconAnchor: isTrackingLive ? [10, 10] : [9, 9],
    });

    if (!userMarkerRef.current) {
      const marker = L.marker([effectiveLat, effectiveLon], {
        icon,
        zIndexOffset: 1200,
        draggable: !isTrackingLive && Boolean(onMoveUserLocation),
      })
        .bindPopup(
          isTrackingLive
            ? "<strong>Tu ubicación en tiempo real</strong><br/><span style='font-size:11px;color:#2563EB'>El punto se actualiza mientras te movés</span>"
            : "<strong>Tu ubicación exacta</strong><br/><span style='font-size:11px;color:#64748B'>Podés arrastrar este punto para ajustarla</span>"
        )
        .addTo(map);

      if (onMoveUserLocation) {
        marker.on("dragend", () => {
          const pos = marker.getLatLng();
          onMoveUserLocation(pos.lat, pos.lng);
        });
      }
      userMarkerRef.current = marker;
    } else {
      const marker = userMarkerRef.current;
      marker.setLatLng([effectiveLat, effectiveLon]);
      marker.setIcon(icon);
      if (marker.dragging) {
        if (!isTrackingLive && onMoveUserLocation) {
          marker.dragging.enable();
        } else {
          marker.dragging.disable();
        }
      }
      marker.setPopupContent(
        isTrackingLive
          ? "<strong>Tu ubicación en tiempo real</strong><br/><span style='font-size:11px;color:#2563EB'>El punto se actualiza mientras te movés</span>"
          : "<strong>Tu ubicación exacta</strong><br/><span style='font-size:11px;color:#64748B'>Podés arrastrar este punto para ajustarla</span>"
      );
    }

    if (isTrackingLive && livePosition) {
      const accRadius = Math.max(8, Math.min(livePosition.accuracy, 120));
      if (!accuracyCircleRef.current) {
        accuracyCircleRef.current = L.circle([livePosition.lat, livePosition.lon], {
          radius: accRadius,
          color: "#2563eb",
          weight: 1,
          fillColor: "#3b82f6",
          fillOpacity: 0.14,
          interactive: false,
        }).addTo(map);
      } else {
        accuracyCircleRef.current.setLatLng([livePosition.lat, livePosition.lon]);
        accuracyCircleRef.current.setRadius(accRadius);
      }

      if (followCamera) {
        map.panTo([livePosition.lat, livePosition.lon], { animate: true, duration: 0.5 });
      }
    } else if (accuracyCircleRef.current) {
      accuracyCircleRef.current.remove();
      accuracyCircleRef.current = null;
    }
  }, [effectiveLat, effectiveLon, isTrackingLive, livePosition, followCamera, onMoveUserLocation]);

  const handleRecenter = () => {
    const map = mapRef.current;
    if (!map) return;
    setFollowCamera(true);
    map.flyTo([effectiveLat, effectiveLon], Math.max(map.getZoom(), 16), { duration: 0.45 });
  };

  const displayMeters = routeData?.distance_meters ?? directDistToSelected ?? 0;
  const displayMinutes = routeData
    ? Math.max(1, Math.round(routeData.duration_seconds / 60))
    : Math.max(1, Math.round(displayMeters / (travelMode === "driving" ? 450 : 80)));

  return (
    <div className="relative w-full h-full min-h-[420px] rounded-2xl overflow-hidden border border-slate-200 shadow-sm">
      <div ref={containerRef} className="w-full h-full min-h-[420px] z-0" />

      {/* Panel superior de ruta sugerida por calles (Caminando / En auto) */}
      {selectedMerchant && (
        <div className="absolute top-3 left-12 right-14 z-[450] pointer-events-none flex justify-center">
          <div className="pointer-events-auto bg-[#072083]/95 backdrop-blur-xs text-white px-3 py-2 rounded-xl shadow-lg border border-white/15 flex flex-wrap items-center justify-between gap-2 text-xs max-w-full">
            <div className="flex items-center gap-2 min-w-0">
              {routeLoading ? (
                <Loader2 className="w-4 h-4 text-[#F5B700] animate-spin shrink-0" />
              ) : (
                <Navigation className="w-4 h-4 text-[#F5B700] shrink-0" />
              )}
              <div className="truncate">
                <span className="font-bold">{selectedMerchant.business_name}</span>
                <span className="mx-1.5 text-blue-300">·</span>
                {directDistToSelected !== null && directDistToSelected <= 40 ? (
                  <span className="font-extrabold text-emerald-300">¡Llegaste al local!</span>
                ) : (
                  <span className="font-semibold text-[#F5B700]">
                    {displayMeters < 1000
                      ? `${displayMeters} m`
                      : `${(displayMeters / 1000).toFixed(2)} km`}{" "}
                    · ~{displayMinutes} min {travelMode === "driving" ? "en auto" : "a pie"}
                  </span>
                )}
              </div>
            </div>

            {/* Selector Caminando / En auto */}
            <div className="flex items-center gap-1 bg-white/10 p-0.5 rounded-lg">
              <button
                type="button"
                onClick={() => setTravelMode("walking")}
                className={`inline-flex items-center gap-1 px-2 py-1 rounded-md text-[11px] font-bold transition-colors cursor-pointer ${
                  travelMode === "walking"
                    ? "bg-[#F85B1A] text-white shadow-xs"
                    : "text-blue-100 hover:bg-white/10"
                }`}
                title="Recorrido a pie por calles y veredas"
              >
                <Footprints className="w-3.5 h-3.5" />
                Caminando
              </button>
              <button
                type="button"
                onClick={() => setTravelMode("driving")}
                className={`inline-flex items-center gap-1 px-2 py-1 rounded-md text-[11px] font-bold transition-colors cursor-pointer ${
                  travelMode === "driving"
                    ? "bg-[#F5B700] text-slate-900 shadow-xs"
                    : "text-blue-100 hover:bg-white/10"
                }`}
                title="Recorrido en auto respetando sentidos de circulación"
              >
                <Car className="w-3.5 h-3.5" />
                Auto
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Controles flotantes de GPS en tiempo real (esquina inferior derecha) */}
      <div className="absolute bottom-4 right-3 z-[450] flex flex-col items-end gap-2">
        {isTrackingLive && (
          <button
            type="button"
            onClick={handleRecenter}
            title="Centrar en mi ubicación en tiempo real"
            className={`inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-xs font-bold shadow-md border transition-colors cursor-pointer ${
              followCamera
                ? "bg-blue-600 text-white border-blue-500"
                : "bg-white text-slate-700 border-slate-200 hover:bg-slate-50"
            }`}
          >
            <Crosshair className="w-3.5 h-3.5" />
            {followCamera ? "Siguiendo" : "Centrar en mí"}
          </button>
        )}

        {onToggleLiveTracking && (
          <button
            type="button"
            onClick={() => {
              if (!isTrackingLive) setFollowCamera(true);
              onToggleLiveTracking();
            }}
            className={`inline-flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-bold shadow-lg border transition-all cursor-pointer ${
              isTrackingLive
                ? "bg-emerald-600 hover:bg-emerald-700 text-white border-emerald-500"
                : "bg-white hover:bg-slate-50 text-[#072083] border-slate-200"
            }`}
          >
            <Radio className={`w-4 h-4 ${isTrackingLive ? "animate-pulse" : ""}`} />
            {isTrackingLive ? "GPS en vivo activo" : "Ver mi ubicación en vivo"}
          </button>
        )}
      </div>
    </div>
  );
}
