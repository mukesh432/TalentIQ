import logging
import smtplib
from email.message import EmailMessage

from backend.config import get_settings

logger = logging.getLogger(__name__)


class EmailService:
    """Handles SMTP email delivery for password reset workflows."""

    def send_password_reset_email(self, to_email: str, reset_token: str) -> bool:
        settings = get_settings()
        if not settings.SMTP_ENABLED:
            logger.info("SMTP disabled; password reset token generated for %s.", to_email)
            return False

        msg = EmailMessage()
        msg["Subject"] = f"{settings.APP_NAME} - Password Reset Request"
        msg["From"] = settings.SMTP_FROM_EMAIL
        msg["To"] = to_email
        msg.set_content(
            "Hello,\n\n"
            "You requested a password reset for your AI Interview Preparation Platform account.\n\n"
            f"Use this reset token in the Reset Password form:\n{reset_token}\n\n"
            f"This token expires in {settings.RESET_TOKEN_EXPIRE_MINUTES} minutes.\n"
            "If you did not request this, you can safely ignore this email.\n"
        )

        try:
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as server:
                if settings.SMTP_USE_TLS:
                    server.starttls()
                if settings.SMTP_USER and settings.SMTP_PASSWORD:
                    server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                server.send_message(msg)
            return True
        except Exception as exc:
            logger.error("Failed to send password reset email to %s: %s", to_email, exc)
            return False


email_service = EmailService()
