"""Tests de integración end-to-end de la Etapa 1 contra el backend Docker + PostGIS."""

from uuid import uuid4

import httpx
import pytest

BASE_URL = "http://localhost:8000/api/v1"


@pytest.mark.asyncio
async def test_etapa1_full_geospatial_catalog_flow():
    suffix = str(uuid4())[:8]

    async with httpx.AsyncClient(base_url=BASE_URL, timeout=15.0) as client:
        # 1. Login Administrador Global
        r_admin = await client.post(
            "/auth/login",
            json={"email": "admin@dondecompro.app", "password": "Admin1234!"},
        )
        assert r_admin.status_code == 200, r_admin.text
        admin_headers = {"Authorization": f"Bearer {r_admin.json()['access_token']}"}

        # 2. Listar categorías, productos maestros y servicios maestros (tablas separadas)
        cats = (await client.get("/catalog/categories")).json()
        prods = (await client.get("/catalog/products")).json()
        svcs = (await client.get("/catalog/services")).json()

        assert len(cats) >= 2
        assert len(prods) >= 3
        assert len(svcs) >= 2

        prod_by_name = {p["name"]: p for p in prods}
        svc_by_name = {s["name"]: s for s in svcs}

        cemento_id = prod_by_name["Cemento Portland 50kg"]["id"]
        cal_id = prod_by_name["Cal Hidratada 25kg"]["id"]
        pintura_id = prod_by_name["Pintura Látex Interior 20L Blanco"]["id"]
        elec_id = svc_by_name["Reparación Eléctrica Domiciliaria"]["id"]
        aire_id = svc_by_name["Instalación de Aire Acondicionado Split"]["id"]

        # 3. Registrar usuario comercio y autenticar
        merchant_email = f"dueno_{suffix}@comercios.app"
        r_reg = await client.post(
            "/auth/register",
            json={
                "email": merchant_email,
                "password": "Password123!",
                "full_name": "Carlos Ferretero",
                "phone": "+5491155550000",
                "role": "MERCHANT",
            },
        )
        assert r_reg.status_code == 201, r_reg.text

        r_login = await client.post(
            "/auth/login",
            json={"email": merchant_email, "password": "Password123!"},
        )
        assert r_login.status_code == 200
        m_token = r_login.json()["access_token"]
        m_auth = {"Authorization": f"Bearer {m_token}"}

        # Punto de referencia del consumidor: Obelisco CABA (-34.603722, -58.381592)
        # Comercio A (~250m): Modo POS_FULL, muestra precios, tiene Cemento + Cal + Aire
        r_m1 = await client.post(
            "/merchants",
            headers=m_auth,
            json={
                "business_name": f"Corralón Centro {suffix}",
                "address_text": "Av. Corrientes 1200",
                "city": "CABA",
                "province": "Buenos Aires",
                "latitude": -34.6038,
                "longitude": -58.3842,
                "whatsapp_number": "+5491144441111",
                "operating_mode": "POS_FULL",
                "show_prices": True,
                "hours": [
                    {"day_of_week": 0, "open_time": "08:30:00", "close_time": "13:00:00"},
                    {"day_of_week": 0, "open_time": "16:00:00", "close_time": "20:00:00"},
                ],
            },
        )
        assert r_m1.status_code == 201, r_m1.text
        m1 = r_m1.json()
        m1_headers = {**m_auth, "X-Merchant-ID": m1["id"]}

        # Comercio B (~1.3km): Modo DIRECTORY, OCULTA precios (consulta por WhatsApp),
        # tiene Cemento + Cal + Pintura + Electricista (3 coincidencias en nuestra búsqueda!)
        r_m2 = await client.post(
            "/merchants",
            headers=m_auth,
            json={
                "business_name": f"Ferretería Integral {suffix}",
                "address_text": "Av. Callao 450",
                "city": "CABA",
                "province": "Buenos Aires",
                "latitude": -34.6042,
                "longitude": -58.3935,
                "whatsapp_number": "+5491144442222",
                "operating_mode": "DIRECTORY",
                "show_prices": False,
            },
        )
        assert r_m2.status_code == 201, r_m2.text
        m2 = r_m2.json()
        m2_headers = {**m_auth, "X-Merchant-ID": m2["id"]}

        # 4. Selección masiva sin recargar datos (master_products y master_services)
        r_sel1 = await client.post(
            "/merchant/catalog/products/bulk-select",
            headers=m1_headers,
            json={
                "items": [
                    {"master_product_id": cemento_id, "sale_price": "12500.00", "stock_qty": "40"},
                    {"master_product_id": cal_id, "sale_price": "7800.00", "stock_qty": "25"},
                ]
            },
        )
        assert r_sel1.status_code == 200, r_sel1.text
        assert len(r_sel1.json()) == 2

        r_sel1_svc = await client.post(
            "/merchant/catalog/services/bulk-select",
            headers=m1_headers,
            json={
                "items": [
                    {
                        "master_service_id": aire_id,
                        "price": "85000.00",
                        "price_type": "FROM",
                        "offers_home_service": True,
                    }
                ]
            },
        )
        assert r_sel1_svc.status_code == 200, r_sel1_svc.text

        r_sel2 = await client.post(
            "/merchant/catalog/products/bulk-select",
            headers=m2_headers,
            json={
                "items": [
                    {"master_product_id": cemento_id, "sale_price": "12100.00"},
                    {"master_product_id": cal_id, "sale_price": "7600.00"},
                    {"master_product_id": pintura_id, "sale_price": "62000.00"},
                ]
            },
        )
        assert r_sel2.status_code == 200, r_sel2.text
        # En modo DIRECTORY, track_stock debe ser False automáticamente
        assert all(it["track_stock"] is False for it in r_sel2.json())

        r_sel2_svc = await client.post(
            "/merchant/catalog/services/bulk-select",
            headers=m2_headers,
            json={
                "items": [
                    {
                        "master_service_id": elec_id,
                        "price_type": "QUOTE_ONLY",
                        "offers_home_service": True,
                    }
                ]
            },
        )
        assert r_sel2_svc.status_code == 200, r_sel2_svc.text

        # 5. Búsqueda Consumidor con 3 ítems mixtos (productos + servicio), orden por coincidencias
        r_search_matches = await client.post(
            "/consumer/search",
            json={
                "latitude": -34.603722,
                "longitude": -58.381592,
                "radius_meters": 5000,
                "queries": ["cemento", "cal", "electricista"],
                "sort_by": "matches",
            },
        )
        assert r_search_matches.status_code == 200, r_search_matches.text
        body_m = r_search_matches.json()
        test_results = [x for x in body_m["results"] if x["merchant_id"] in {m1["id"], m2["id"]}]
        assert len(test_results) == 2

        # Ferretería Integral (m2) debe aparecer primero porque coincide con 3/3 ítems
        first, second = test_results[0], test_results[1]
        assert first["merchant_id"] == m2["id"]
        assert first["matched_count"] == 3
        assert first["marker_color"] == "orange"
        assert first["marker_badge_count"] == 3
        assert first["show_prices"] is False
        assert all(
            it["visible_price"] is None and it["price_on_request"] for it in first["matched_items"]
        )
        assert "wa.me/5491144442222" in first["whatsapp_inquiry_url"]

        # Corralón Centro (m1) coincide con 2/3 ítems y SÍ muestra precios
        assert second["merchant_id"] == m1["id"]
        assert second["matched_count"] == 2
        assert second["show_prices"] is True
        assert all(
            it["visible_price"] is not None and not it["price_on_request"]
            for it in second["matched_items"]
        )

        # 6. Misma búsqueda ordenada por cercanía: Corralón Centro (~240m) primero
        r_search_dist = await client.post(
            "/consumer/search",
            json={
                "latitude": -34.603722,
                "longitude": -58.381592,
                "radius_meters": 5000,
                "queries": ["cemento", "cal", "electricista"],
                "sort_by": "distance",
            },
        )
        assert r_search_dist.status_code == 200
        dist_results = [
            x for x in r_search_dist.json()["results"] if x["merchant_id"] in {m1["id"], m2["id"]}
        ]
        assert dist_results[0]["merchant_id"] == m1["id"]
        assert dist_results[0]["distance_meters"] < dist_results[1]["distance_meters"]

        # 7. Validar límite estricto de hasta 5 productos/servicios
        r_over_limit = await client.post(
            "/consumer/search",
            json={
                "latitude": -34.603722,
                "longitude": -58.381592,
                "queries": ["uno", "dos", "tres", "cuatro", "cinco", "seis"],
            },
        )
        assert r_over_limit.status_code == 422

        # 8. Flujo de sugerencia por comercio y aprobación del Administrador Global
        prod_cat_id = next(c["id"] for c in cats if c["scope"] == "PRODUCT")
        r_sug = await client.post(
            "/catalog/products/suggest",
            headers=m1_headers,
            json={
                "category_id": prod_cat_id,
                "name": f"Arena Fina Bolsa 30kg {suffix}",
                "synonyms": ["arena fina", "bolsa arena"],
            },
        )
        assert r_sug.status_code == 201, r_sug.text
        suggested_id = r_sug.json()["id"]
        assert r_sug.json()["status"] == "PENDING_REVIEW"

        r_approve = await client.post(
            f"/catalog/admin/products/{suggested_id}/approve",
            headers=admin_headers,
        )
        assert r_approve.status_code == 200, r_approve.text
        assert r_approve.json()["status"] == "ACTIVE"

        # 9. Ficha pública de comercio
        r_pub = await client.get(f"/merchants/{m1['id']}/public")
        assert r_pub.status_code == 200, r_pub.text
        pub_data = r_pub.json()
        assert len(pub_data["products"]) == 2
        assert len(pub_data["services"]) == 1
