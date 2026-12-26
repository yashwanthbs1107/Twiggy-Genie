"""Outgoing email over SMTP, configured through SMTP_* environment variables."""

import os
import smtplib
import ssl
from email.message import EmailMessage


def is_configured() -> bool:
    return bool(os.getenv("SMTP_HOST"))


def send_email(to: str, subject: str, body: str, html: str | None = None) -> None:
    host = os.environ["SMTP_HOST"]
    port = int(os.getenv("SMTP_PORT") or 587)
    user = os.getenv("SMTP_USER")
    password = os.getenv("SMTP_PASSWORD") or ""

    message = EmailMessage()
    message["From"] = os.getenv("SMTP_FROM") or user or "no-reply@localhost"
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    if html:
        message.add_alternative(html, subtype="html")

    tls = ssl.create_default_context()

    if port == 465:
        smtp = smtplib.SMTP_SSL(host, port, timeout=15, context=tls)
    else:
        smtp = smtplib.SMTP(host, port, timeout=15)

    with smtp:
        if user:
            # Never send credentials over an unencrypted connection.
            if port != 465:
                smtp.starttls(context=tls)
            smtp.login(user, password)
        smtp.send_message(message)
