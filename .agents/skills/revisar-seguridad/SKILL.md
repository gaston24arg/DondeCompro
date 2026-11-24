---
name: revisar-seguridad
description: Audita endpoints, consultas SQL, manejo de sesiones y variables de entorno en busca de vulnerabilidades comunes.
---

# Skill: Auditoría Rápida de Seguridad
Cuando se active esta habilidad:
1. Revisa consultas a base de datos (SQLAlchemy 2.0 / PostGIS / `text()`) para asegurar que usen parámetros preparados y evitar inyección SQL.
2. Verifica validación de entradas en endpoints FastAPI (esquemas Pydantic v2) y formularios Next.js, así como el control de autenticación (JWT, OAuth, códigos de verificación), autorización por roles (`ADMIN`, `OWNER`, `SUPERVISOR`, `VENDEDOR`, `CONSUMER`) y aislamiento multi-tenant por `merchant_id`.
3. Comprueba que CORS, cabeceras, cifrado de credenciales (Fernet para tokens de Mercado Pago), manejo PCI-safe de tarjetas y secretos estén correctamente configurados mediante variables de entorno (`.env`).
4. Entrega un listado breve con los hallazgos ordenados por severidad (**Alta**, **Media**, **Baja**) y cómo corregirlos.
