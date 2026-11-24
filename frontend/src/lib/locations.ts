export interface SavedLocation {
  latitude: number;
  longitude: number;
  label: string;
  streetAddress?: string;
  postalCode?: string;
  source: "gps" | "address" | "pin";
}

export interface AddressCandidate {
  latitude: number;
  longitude: number;
  label: string;
  streetAddress: string;
  postalCode?: string;
}

export const DEFAULT_NEUQUEN_LOCATION: SavedLocation = {
  latitude: -38.9516,
  longitude: -68.0591,
  label: "Neuquén Capital (CP 8300)",
  postalCode: "8300",
  source: "address",
};

interface CpLocalityMeta {
  city: string;
  province: string;
  lat: number;
  lon: number;
}

const KNOWN_CP_META: Record<string, CpLocalityMeta> = {
  "8300": { city: "Neuquén", province: "Neuquén", lat: -38.9516, lon: -68.0591 },
  "8309": { city: "Centenario", province: "Neuquén", lat: -38.8294, lon: -68.1319 },
  "8316": { city: "Plottier", province: "Neuquén", lat: -38.9667, lon: -68.2333 },
  "8324": { city: "Cipolletti", province: "Río Negro", lat: -38.9339, lon: -67.9903 },
  "8332": { city: "General Roca", province: "Río Negro", lat: -39.0333, lon: -67.5833 },
  "8322": { city: "Cutral Co", province: "Neuquén", lat: -38.9344, lon: -69.2306 },
  "8318": { city: "Plaza Huincul", province: "Neuquén", lat: -38.9325, lon: -69.1883 },
  "8340": { city: "Zapala", province: "Neuquén", lat: -38.9029, lon: -70.065 },
  "8370": { city: "San Martín de los Andes", province: "Neuquén", lat: -40.1579, lon: -71.3534 },
  "8407": { city: "Villa La Angostura", province: "Neuquén", lat: -40.7617, lon: -71.6463 },
  "8400": { city: "San Carlos de Bariloche", province: "Río Negro", lat: -41.1335, lon: -71.3103 },
};

const STORAGE_KEY = "dc_user_location";

export function loadSavedLocation(): SavedLocation | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as SavedLocation;
    if (typeof parsed.latitude === "number" && typeof parsed.longitude === "number") {
      return parsed;
    }
    return null;
  } catch {
    return null;
  }
}

export function saveUserLocation(loc: SavedLocation): void {
  if (typeof window === "undefined") return;
  localStorage.setItem(STORAGE_KEY, JSON.stringify(loc));
}

interface GeorefDir {
  nomenclatura: string;
  calle?: { nombre?: string };
  altura?: { valor?: number | null };
  localidad_censal?: { nombre?: string };
  provincia?: { nombre?: string };
  ubicacion?: { lat?: number | null; lon?: number | null };
}

/**
 * Geocodifica una dirección exacta (calle y altura + CP o localidad) en Argentina.
 * Prioriza la API oficial Georef Argentina (IGN) por su precisión por altura catastral,
 * y usa OpenStreetMap Nominatim como respaldo.
 */
export async function geocodeExactAddress(
  streetAndNumber: string,
  postalCodeOrCity: string
): Promise<AddressCandidate[]> {
  const street = streetAndNumber.trim();
  const cpRaw = postalCodeOrCity.trim();
  const cpDigits = cpRaw.replace(/\D/g, "").slice(0, 4);
  const cpMeta = cpDigits.length === 4 ? KNOWN_CP_META[cpDigits] : undefined;

  if (!street || street.length < 4) {
    throw new Error(
      "Ingresá calle y altura (mín. 4 caracteres, ej: Av. Argentina 480) para ubicar tu dirección."
    );
  }

  // 0. Capa principal del servidor: Caché PostgreSQL (30 días) -> Georef -> Nominatim -> Google (con tope diario)
  try {
    const apiBase = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";
    const backendRes = await fetch(`${apiBase}/geo/geocode`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        street_address: street,
        postal_code_or_city: cpRaw || "8300",
      }),
    });
    if (backendRes.ok) {
      const data = (await backendRes.json()) as {
        candidates?: {
          latitude: number;
          longitude: number;
          label: string;
          street_address: string;
          postal_code?: string | null;
        }[];
      };
      if (data.candidates && data.candidates.length > 0) {
        return data.candidates.map((c) => ({
          latitude: c.latitude,
          longitude: c.longitude,
          label: c.label,
          streetAddress: c.street_address,
          postalCode: c.postal_code || undefined,
        }));
      }
    }
  } catch {
    // Si el backend no responde, cae al flujo directo del navegador
  }

  const candidates: AddressCandidate[] = [];
  const seenLabels = new Set<string>();

  // 1. Intento principal: Georef Argentina (altura catastral exacta)
  try {
    const params = new URLSearchParams({
      direccion: street,
      max: "6",
    });
    if (cpMeta) {
      params.set("provincia", cpMeta.province);
      params.set("localidad", cpMeta.city);
    } else if (cpRaw && !/^\d+$/.test(cpRaw)) {
      params.set("localidad", cpRaw);
    }

    const georefRes = await fetch(
      `https://apis.datos.gob.ar/georef/api/direcciones?${params.toString()}`,
      { headers: { Accept: "application/json" } }
    );
    if (georefRes.ok) {
      const data = (await georefRes.json()) as { direcciones?: GeorefDir[] };
      for (const d of data.direcciones || []) {
        const lat = d.ubicacion?.lat;
        const lon = d.ubicacion?.lon;
        if (typeof lat !== "number" || typeof lon !== "number") continue;

        const streetPart = [d.calle?.nombre, d.altura?.valor].filter(Boolean).join(" ").trim();
        const cityPart = d.localidad_censal?.nombre || cpMeta?.city || "";
        const cleanLabel = [streetPart || d.nomenclatura, cityPart, cpDigits ? `CP ${cpDigits}` : ""]
          .filter(Boolean)
          .join(", ");

        const dedupKey = cleanLabel.toLowerCase();
        if (seenLabels.has(dedupKey)) continue;
        seenLabels.add(dedupKey);

        candidates.push({
          latitude: lat,
          longitude: lon,
          label: cleanLabel,
          streetAddress: streetPart || street,
          postalCode: cpDigits || undefined,
        });
      }
    }
  } catch {
    // Continuar con Nominatim si Georef no responde
  }

  if (candidates.length > 0) {
    return candidates;
  }

  // 2. Respaldo: OpenStreetMap Nominatim estructurado
  try {
    const nomParams = new URLSearchParams({
      street,
      country: "Argentina",
      format: "json",
      addressdetails: "1",
      limit: "5",
    });
    if (cpMeta) {
      nomParams.set("city", cpMeta.city);
      nomParams.set("state", cpMeta.province);
    } else if (cpDigits.length === 4) {
      nomParams.set("postalcode", cpDigits);
    } else if (cpRaw) {
      nomParams.set("city", cpRaw);
    }

    const nomRes = await fetch(
      `https://nominatim.openstreetmap.org/search?${nomParams.toString()}`,
      { headers: { Accept: "application/json" } }
    );
    if (nomRes.ok) {
      const rows = (await nomRes.json()) as {
        lat: string;
        lon: string;
        display_name: string;
      }[];
      for (const r of rows) {
        const shortLabel = r.display_name.split(",").slice(0, 3).join(", ");
        if (seenLabels.has(shortLabel.toLowerCase())) continue;
        seenLabels.add(shortLabel.toLowerCase());
        candidates.push({
          latitude: parseFloat(r.lat),
          longitude: parseFloat(r.lon),
          label: cpDigits ? `${shortLabel} (CP ${cpDigits})` : shortLabel,
          streetAddress: street,
          postalCode: cpDigits || undefined,
        });
      }
    }
  } catch {
    // Error manejado abajo
  }

  if (candidates.length === 0) {
    throw new Error(
      `No pudimos ubicar "${street}" (${cpRaw || "Argentina"}). Verificá el nombre de la calle y la altura, o arrastrá el pin azul en el mapa.`
    );
  }

  return candidates;
}

/**
 * Geocodificación inversa para mostrar calle y altura aproximada al usar GPS o mover el pin.
 */
export async function reverseGeocodeCoords(lat: number, lon: number): Promise<string> {
  try {
    const res = await fetch(
      `https://nominatim.openstreetmap.org/reverse?lat=${lat}&lon=${lon}&format=json&addressdetails=1`,
      { headers: { Accept: "application/json" } }
    );
    if (!res.ok) return `${lat.toFixed(5)}, ${lon.toFixed(5)}`;
    const data = (await res.json()) as {
      address?: {
        road?: string;
        house_number?: string;
        city?: string;
        town?: string;
        postcode?: string;
      };
    };
    const addr = data.address;
    if (!addr) return `${lat.toFixed(5)}, ${lon.toFixed(5)}`;
    const street = [addr.road, addr.house_number].filter(Boolean).join(" ").trim();
    const city = addr.city || addr.town || "";
    const cp = addr.postcode ? `CP ${addr.postcode}` : "";
    return [street, city, cp].filter(Boolean).join(", ") || `${lat.toFixed(5)}, ${lon.toFixed(5)}`;
  } catch {
    return `${lat.toFixed(5)}, ${lon.toFixed(5)}`;
  }
}
