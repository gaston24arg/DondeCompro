---
description: Revisa el estado del código, seguridad y prepara un commit limpio
---

Ejecuta los siguientes pasos en orden:
1. Revisa `git status` y `git diff` para listar los archivos modificados.
2. Verifica que no haya claves API, tokens (Mercado Pago, JWT, Fernet), contraseñas ni archivos `.env` expuestos sin ignorar en `.gitignore`.
3. Ejecuta las verificaciones configuradas en el proyecto y reporta el resultado:
   - Backend: `.\backend\.venv\Scripts\ruff.exe check .` (dentro de `backend/`) y pruebas con `pytest` si están presentes.
   - Frontend: `.\node_modules\.bin\tsc.cmd --noEmit` (dentro de `frontend/`).
4. Sugiere un mensaje de commit siguiendo Conventional Commits (`feat:`, `fix:`, `refactor:`, `chore:`) y pregúntame si procedes con el commit.
