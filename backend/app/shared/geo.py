from geoalchemy2.elements import WKTElement


def make_geography_point(latitude: float, longitude: float) -> WKTElement:
    """Construye un punto WGS84 (SRID 4326) en orden (longitude, latitude) para PostGIS."""
    if not (-90.0 <= latitude <= 90.0):
        raise ValueError("La latitud debe estar entre -90 y 90.")
    if not (-180.0 <= longitude <= 180.0):
        raise ValueError("La longitud debe estar entre -180 y 180.")
    return WKTElement(f"POINT({longitude} {latitude})", srid=4326)
