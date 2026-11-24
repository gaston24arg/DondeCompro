"use client";

import { useEffect, useRef } from "react";
import L from "leaflet";
import type { AdminMerchantSummary } from "@/lib/types";

interface AdminMerchantsMapProps {
  merchants: AdminMerchantSummary[];
}

export default function AdminMerchantsMap({ merchants }: AdminMerchantsMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const groupRef = useRef<L.LayerGroup | null>(null);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    // Centrado por defecto en Neuquén Capital (CP 8300)
    const map = L.map(containerRef.current, {
      center: [-38.9516, -68.0591],
      zoom: 13,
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
          OpenStreetMap: osmLayer,
        },
        undefined,
        { position: "topright" }
      )
      .addTo(map);

    mapRef.current = map;
    groupRef.current = L.layerGroup().addTo(map);

    return () => {
      map.remove();
      mapRef.current = null;
      groupRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    const group = groupRef.current;
    if (!map || !group) return;

    group.clearLayers();
    const bounds: L.LatLngExpression[] = [];

    merchants.forEach((m) => {
      if (typeof m.latitude !== "number" || typeof m.longitude !== "number") return;

      // Habilitado a color = Activo + Membresía paga (EnFuncionamiento) + Aprobado
      const isEnabledColor =
        m.activo && m.en_funcionamiento && m.approval_status === "APPROVED";

      const initial = (m.business_name || "C").trim().charAt(0).toUpperCase();
      const icon = L.divIcon({
        className: "",
        html: `<div class="${
          isEnabledColor ? "dc-admin-marker-enabled" : "dc-admin-marker-unpaid"
        }">${initial}</div>`,
        iconSize: isEnabledColor ? [34, 34] : [32, 32],
        iconAnchor: isEnabledColor ? [17, 17] : [16, 16],
      });

      const statusBadge = isEnabledColor
        ? `<span style="background:#F85B1A;color:#fff;padding:2px 8px;border-radius:999px;font-weight:700;font-size:11px;">Habilitado (Membresía al día)</span>`
        : !m.en_funcionamiento
          ? `<span style="background:#64748B;color:#fff;padding:2px 8px;border-radius:999px;font-weight:700;font-size:11px;">Sin membresía paga</span>`
          : `<span style="background:#94A3B8;color:#fff;padding:2px 8px;border-radius:999px;font-weight:700;font-size:11px;">${m.approval_status} / ${m.activo ? "Activo" : "Baja"}</span>`;

      const popupHtml = `
        <div style="min-width:200px;font-family:Inter,sans-serif;">
          <div style="font-weight:800;color:#0F172A;font-size:14px;">${m.business_name}</div>
          <div style="color:#64748B;font-size:12px;margin-top:2px;">${m.address_text}, ${m.city}</div>
          <div style="color:#475569;font-size:11px;margin-top:4px;">Dueño: ${m.owner_name || "—"} (${m.owner_email || "—"})</div>
          <div style="margin-top:8px;">${statusBadge}</div>
          <div style="margin-top:6px;font-size:11px;color:#334155;">
            Activo: <strong>${m.activo ? "Sí" : "No"}</strong> · EnFuncionamiento: <strong>${m.en_funcionamiento ? "Sí" : "No"}</strong>
          </div>
        </div>
      `;

      L.marker([m.latitude, m.longitude], {
        icon,
        zIndexOffset: isEnabledColor ? 500 : 100,
      })
        .bindPopup(popupHtml)
        .addTo(group);

      bounds.push([m.latitude, m.longitude]);
    });

    if (bounds.length > 0) {
      map.fitBounds(L.latLngBounds(bounds), { padding: [50, 50], maxZoom: 15 });
    }
  }, [merchants]);

  return (
    <div
      ref={containerRef}
      className="w-full h-[540px] rounded-2xl overflow-hidden border border-slate-200 shadow-sm z-0"
    />
  );
}
