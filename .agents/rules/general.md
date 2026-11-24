---
trigger: always_on
description: Estándares generales de desarrollo, arquitectura y comportamiento del agente
---

# Reglas Generales del Proyecto (DondeCompro)
- Responde siempre en español y redacta los comentarios del código en español.
- Mantén tipado estricto y buenas prácticas según el stack del repositorio:
  - **Backend (`backend/`)**: Python 3.12 con type hints completos, FastAPI, SQLAlchemy 2.0 async, Pydantic v2 y validación con `ruff check .` sin errores.
  - **Frontend (`frontend/`)**: Next.js 15 con TypeScript estricto (`tsc --noEmit` sin errores), Tailwind CSS v4 y componentes limpios.
- Antes de aplicar cambios destructivos o modificar esquemas de base de datos (PostgreSQL + PostGIS), genera un plan claro y verifica que exista respaldo o script de migración en **Alembic** (`backend/alembic/versions/`).
- Nunca incluyas credenciales, tokens (ej. Mercado Pago Access Token, JWT secret, Fernet key) ni contraseñas hardcodeadas; usa variables de entorno (`.env`), cifra secretos sensibles en base de datos y verifica que `.env` esté en `.gitignore`. Nunca almacenes datos completos de tarjetas (PAN/CVV), solo referencias PCI-safe.
- Si creas o modificas interfaces web, prioriza diseño moderno, limpio, responsivo y de alto contraste, respetando la paleta del proyecto (`#F85B1A`, `#072083`, `#F5B700`, `#F8FAFC`).
