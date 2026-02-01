from __future__ import annotations

import os
import smtplib
from email.message import EmailMessage


def smtp_missing() -> list[str]:
    required = ["SMTP_HOST", "SMTP_PORT", "SMTP_USERNAME", "SMTP_PASSWORD", "SMTP_FROM"]
    return [k for k in required if not os.getenv(k)]


def send_email(to_email: str, subject: str, body: str):
    missing = smtp_missing()
    if missing:
        raise RuntimeError("SMTP not configured. Missing: " + ", ".join(missing))

    host = os.getenv("SMTP_HOST")
    port = int(os.getenv("SMTP_PORT", "587"))
    user = os.getenv("SMTP_USERNAME")
    pw = os.getenv("SMTP_PASSWORD")
    from_addr = os.getenv("SMTP_FROM")
    use_tls = os.getenv("SMTP_TLS", "1") == "1"

    msg = EmailMessage()
    msg["From"] = from_addr
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)

    with smtplib.SMTP(host, port, timeout=20) as s:
        if use_tls:
            s.starttls()
        s.login(user, pw)
        s.send_message(msg)
