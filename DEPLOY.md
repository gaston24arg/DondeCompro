# Guía de Despliegue en Producción — DondeCompro

Esta guía resume los pasos para publicar **DondeCompro** en un servidor VPS (Ubuntu 22.04/24.04 con Docker y Docker Compose).

## 1. Requisitos del servidor
- VPS con al menos **2 vCPU / 4 GB RAM / 40 GB SSD**.
- Docker Engine + Docker Compose v2 instalados.
- Dominio apuntando (registro `A`) a la IP pública del servidor.

## 2. Configurar variables de entorno seguras
1. Copiá la plantilla:
   ```bash
   cp .env.prod.example .env.prod
   ```
2. Generá las claves criptográficas obligatorias:
   ```bash
   python3 -c "import secrets; print(secrets.token_urlsafe(48))"
   python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```
3. Completá `.env.prod` con:
   - `POSTGRES_PASSWORD`, `JWT_SECRET_KEY`, `MP_TOKEN_ENCRYPTION_KEY`, `MP_WEBHOOK_SECRET`.
   - `CORS_ORIGINS` y `NEXT_PUBLIC_API_URL` con tu dominio HTTPS real.
   - Credenciales SMTP para envío real de códigos de 6 dígitos por correo.
   - *(Opcional)* `GOOGLE_MAPS_API_KEY` si más adelante activás Google Maps Platform.

> El backend valida al arranque en `ENVIRONMENT=production` que `DEBUG=false` y que ninguna clave de seguridad esté vacía o con valores de desarrollo.

## 3. Ajustar Nginx y emitir certificado HTTPS (Let's Encrypt)
1. Editá `infra/nginx/dondecompro.conf` reemplazando `tu-dominio.com` por tu dominio real.
2. Emití el certificado SSL con Certbot:
   ```bash
   sudo apt install -y certbot
   sudo certbot certonly --standalone -d tu-dominio.com -d www.tu-dominio.com
   ```
3. Activá el bloque HTTPS (puerto 443) y la redirección `301` en `infra/nginx/dondecompro.conf`.

## 4. Levantar la plataforma en producción
```bash
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build
```
El contenedor `backend` ejecuta automáticamente `alembic upgrade head` al iniciar y arranca con 2 workers + la tarea automática cada 6 horas de vencimiento de membresías.

## 5. Respaldo diario de PostgreSQL (recomendado)
Agregar en `crontab -e`:
```cron
0 3 * * * docker exec dc_prod_postgres pg_dump -U dondecompro_prod dondecompro_prod | gzip > /backups/dondecompro_$(date +\%F).sql.gz
```
