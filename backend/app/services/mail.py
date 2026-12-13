"""Transactional email through Resend's HTTP API."""

import json
import logging
import urllib.error
import urllib.request
from html import escape

from app.core.auth import RESET_MINUTES
from app.core.config import get_settings

logger = logging.getLogger(__name__)
API = "https://api.resend.com/emails"


class NotSent(Exception):
    pass


def ready() -> bool:
    """Without a key, development prints the email instead."""
    settings = get_settings()
    return bool(settings.resend_api_key) or not settings.production


def send(to: str, subject: str, text: str, html: str) -> None:
    settings = get_settings()
    if not settings.resend_api_key:
        logger.warning("No RESEND_API_KEY, so this email wasn't sent.\nTo: %s\n%s", to, text)
        return
    body = {"from": settings.email_from, "to": [to], "subject": subject, "text": text, "html": html}
    request = urllib.request.Request(
        API,
        data=json.dumps(body).encode(),
        headers={
            "Authorization": f"Bearer {settings.resend_api_key}",
            "Content-Type": "application/json",
            "User-Agent": "kalmo/1.0",  # Resend refuses requests without one
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=10):
            pass
    except urllib.error.HTTPError as e:
        # Resend says what to fix, e.g. that the sender's domain isn't verified.
        logger.error(
            "Resend refused an email (%s): %s", e.code, e.read()[:500].decode("utf8", "replace")
        )
        raise NotSent from e
    except OSError as e:
        logger.error("Could not reach Resend: %s", e)
        raise NotSent from e


_HTML = """\
<div style="background:#f4f4f5;padding:32px 16px;font-family:-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif">
  <div style="max-width:440px;margin:0 auto;background:#ffffff;border-radius:12px;padding:32px;color:#18181b;font-size:16px;line-height:1.5">
    <p style="margin:0 0 24px;font-size:18px;font-weight:600">Kalmo</p>
    <p style="margin:0 0 24px">Choose a new password for your account. The link works once, for {minutes} minutes.</p>
    <p style="margin:0 0 24px"><a href="{link}" style="display:inline-block;background:#4f46e5;color:#ffffff;text-decoration:none;font-weight:500;padding:12px 20px;border-radius:8px">Choose a new password</a></p>
    <p style="margin:0;color:#52525b;font-size:14px">If you didn't ask for this, ignore this email. Your password stays the same.</p>
  </div>
</div>
"""


def send_password_reset(to: str, token: str) -> None:
    # After the #, the secret never reaches server logs or other sites.
    link = f"{get_settings().app_url.rstrip('/')}/reset-password#{token}"
    text = (
        f"Choose a new password for your Kalmo account:\n\n{link}\n\n"
        f"The link works once, for {RESET_MINUTES} minutes. If you didn't ask for this, ignore "
        "this email. Your password stays the same.\n"
    )
    send(
        to,
        "Reset your Kalmo password",
        text,
        _HTML.format(link=escape(link, quote=True), minutes=RESET_MINUTES),
    )
