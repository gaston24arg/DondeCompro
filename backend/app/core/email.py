import logging
import smtplib
from email.message import EmailMessage

from app.core.config import settings

logger = logging.getLogger(__name__)


def send_verification_code_email(to_email: str, full_name: str, code: str) -> None:
    """Envía el código de 6 dígitos por SMTP si está configurado; si no, lo registra en consola."""
    subject = f"DondeCompro — Tu código de verificación es {code}"
    body = (
        f"Hola {full_name},\n\n"
        f"Tu código de verificación para activar tu cuenta en DondeCompro es:\n\n"
        f"    {code}\n\n"
        f"Este código vence en 15 minutos.\n\n"
        f"Equipo DondeCompro"
    )

    if not settings.SMTP_HOST:
        logger.warning(
            "[DEV EMAIL] Código de verificación para %s (%s): %s",
            to_email,
            full_name,
            code,
        )
        return

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.SMTP_FROM_EMAIL
    msg["To"] = to_email
    msg.set_content(body)

    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as server:
        server.starttls()
        if settings.SMTP_USER and settings.SMTP_PASSWORD:
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        server.send_message(msg)
