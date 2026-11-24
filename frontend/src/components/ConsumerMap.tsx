"use client";

import { useEffect, useRef } from "react";
import L from "leaflet";
import type { ConsumerMerchantMatch } from "@/lib/types";

interface ConsumerMapProps {
  centerLat: number;
  centerLon: number;
  radiusMeters: number;
  merchants: ConsumerMerchantMatch[];
  selectedMerchantId: string | null;
  onSelectMerchant: (merchantId: string) => void;
  onMoveUserLocation?: (lat: number, lon: number) => void;
}

export default function ConsumerMap({
  centerLat,
  centerLon,
  radiusMeters,
  merchants,
  selectedMerchantId,
  onSelectMerchant,
  onMoveUserLocation,
}: ConsumerMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerGroupRef = useRef<L.LayerGroup | null>(null);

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
      {
        attribution: ignAttribution,
        minZoom: 3,
        maxZoom: 18,
      }
    );

    const argenmapGris = L.tileLayer(
      "https://wms.ign.gob.ar/geoserver/gwc/service/tms/1.0.0/mapabase_gris@EPSG%3A3857@png/{z}/{x}/{-y}.png",
      {
        attribution: ignAttribution,
        minZoom: 3,
        maxZoom: 18,
      }
    );

    const argenmapTopo = L.tileLayer(
      "https://wms.ign.gob.ar/geoserver/gwc/service/tms/1.0.0/mapabase_topo@EPSG%3A3857@png/{z}/{x}/{-y}.png",
      {
        attribution: ignAttribution,
        minZoom: 3,
        maxZoom: 18,
      }
    );

    const argenmapHibrido = L.tileLayer(
      "https://wms.ign.gob.ar/geoserver/gwc/service/tms/1.0.0/mapabase_hibrido@EPSG%3A3857@png/{z}/{x}/{-y}.png",
      {
        attribution: ignAttribution,
        minZoom: 3,
        maxZoom: 18,
      }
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

    mapRef.current = map;
    layerGroupRef.current = L.layerGroup().addTo(map);

    return () => {
      map.remove();
      mapRef.current = null;
      layerGroupRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    const group = layerGroupRef.current;
    if (!map || !group) return;

    group.clearLayers();

    // Radio de búsqueda en Azul Vegeta (#072083)
    L.circle([centerLat, centerLon], {
      radius: radiusMeters,
      color: "#072083",
      weight: 1.5,
      fillColor: "#072083",
      fillOpacity: 0.06,
      dashArray: "6 6",
    }).addTo(group);

    // Marcador de ubicación exacta del consumidor (arrastrable para ajustar la puerta)
    const userIcon = L.divIcon({
      className: "",
      html: `<div class="dc-user-marker" title="Tu ubicación exacta (arrastrá para ajustar)"></div>`,
      iconSize: [18, 18],
      iconAnchor: [9, 9],
    });
    const userMarker = L.marker([centerLat, centerLon], {
      icon: userIcon,
      zIndexOffset: 500,
      draggable: Boolean(onMoveUserLocation),
    })
      .bindPopup(
        "<strong>Tu ubicación exacta</strong><br/><span style='font-size:11px;color:#64748B'>Podés arrastrar este punto para ajustarla</span>"
      )
      .addTo(group);

    if (onMoveUserLocation) {
      userMarker.on("dragend", () => {
        const pos = userMarker.getLatLng();
        onMoveUserLocation(pos.lat, pos.lng);
      });
    }

    // Marcadores Naranjas (Naranja Goku #F85B1A) con número de coincidencias
    const boundsPoints: L.LatLngExpression[] = [[centerLat, centerLon]];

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

      const distLabel =
        m.distance_meters < 1000 ? `${m.distance_meters} m` : `${m.distance_km} km`;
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

    const selected = merchants.find((m) => m.merchant_id === selectedMerchantId);
    if (selected) {
      map.flyTo([selected.latitude, selected.longitude], Math.max(map.getZoom(), 15), {
        duration: 0.45,
      });
    } else if (boundsPoints.length > 1) {
      map.fitBounds(L.latLngBounds(boundsPoints), { padding: [50, 50], maxZoom: 15 });
    } else {
      map.setView([centerLat, centerLon], 14);
    }
  }, [
    centerLat,
    centerLon,
    radiusMeters,
    merchants,
    selectedMerchantId,
    onSelectMerchant,
    onMoveUserLocation,
  ]);

  return (
    <div
      ref={containerRef}
      className="w-full h-full min-h-[420px] rounded-2xl overflow-hidden border border-slate-200 shadow-sm z-0"
    />
  );
}
