# DondeCompro (SaaS Multi-Inquilino)

Plataforma SaaS multi-inquilino que combina un **Directorio Geolocalizado para Consumidores** (búsqueda de hasta 5 productos/servicios simultáneos con mapa e indicador de coincidencias) con un **Portal de Comercios** operable en **Modo Directorio Simple** o **Modo Stock-Ventas (POS)** integrado con **Mercado Pago** (QR, POSNET/Point y Transferencia).

## Stack Principal
- **Backend**: Python 3.12 + FastAPI + SQLAlchemy 2.0 (async) + GeoAlchemy2 + Alembic
- **Base de Datos**: PostgreSQL 16 + PostGIS + `pg_trgm` + `unaccent`
- **Cache / Colas**: Redis 7 + ARQ
- **Frontend (Etapa 1+)**: Next.js (App Router) + TypeScript + Tailwind + Leaflet/OSM

## Arranque Rápido (Docker)

1. Copiar variables de entorno:
   ```powershell
   Copy-Item .env.example .env
   ```
2. Levantar servicios (PostgreSQL + PostGIS, Redis y Backend FastAPI):
   ```powershell
   docker compose up --build
   ```
3. Cargar datos iniciales (planes SaaS, Admin Global, categorías y catálogo maestro de ejemplo):
   ```powershell
   docker compose exec backend python -m app.db.seed
   ```
4. Abrir documentación interactiva OpenAPI:
   - Swagger UI: http://localhost:8000/docs
   - Healthcheck (incluye estado PostGIS): http://localhost:8000/health

## Estructura del Proyecto
- `backend/app/core/`: Configuración, base de datos async, JWT/Argon2, cifrado Fernet y dependencias RBAC + Multi-tenant.
- `backend/app/modules/`: Monolito modular por dominio (`auth`, `catalog`, `merchants`, `inventory`, `quotes`, `sales`, `payments_mp`, `consumer_search`, `reviews`, `subscriptions`).
- `backend/alembic/`: Migraciones versionadas de PostgreSQL + PostGIS.
- `infra/postgres/`: Scripts de inicialización de extensiones.
- `frontend/`: Espacio reservado para el Portal Consumidor, Portal Comercio y Panel Admin Global.
