from email.message import EmailMessage
import smtplib
import ssl
from uuid import uuid4

from backend.config import Settings


def send_account_email(
    settings: Settings, recipient: str, subject: str, token: str, minutes: int
) -> None:
    message = EmailMessage()
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(f"Code: {token}\nExpires in {minutes} minutes. Use this code once.")

    if settings.mail_mode == "local":
        message["From"] = "local-test@example.invalid"
        settings.mail_outbox.mkdir(mode=0o700, parents=True, exist_ok=True)
        with (settings.mail_outbox / f"{uuid4().hex}.eml").open("x", encoding="utf-8") as outbox:
            outbox.write(message.as_string())
        return

    if not settings.smtp_host or not settings.smtp_from:
        raise ValueError("SMTP host and sender are required.")

    message["From"] = settings.smtp_from
    tls = ssl.create_default_context()
    if settings.smtp_use_ssl:
        connection = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=10, context=tls)
    else:
        connection = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10)
    with connection as smtp:
        if not settings.smtp_use_ssl:
            smtp.starttls(context=tls)
        if settings.smtp_user:
            smtp.login(settings.smtp_user, settings.smtp_password.get_secret_value())
        smtp.send_message(message)
