"""Password reset through single-use, expiring links."""

import hashlib
import logging
import os
import secrets
import time

from server.db import db
from server.services import mailer
from server.services.auth import AuthError, hash_password, validate_password

logger = logging.getLogger(__name__)

RESET_TTL_SECONDS = 30 * 60
RESEND_COOLDOWN_SECONDS = 60


def _hash_token(token: str) -> str:
    # Only the hash is stored, so a leaked database cannot be used to reset passwords.
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def request_message() -> str:
    """Reply to every reset request; it must not reveal whether the account exists."""
    minutes = RESET_TTL_SECONDS // 60

    if mailer.is_configured():
        return (
            "If an account exists for that email, a reset link is on its way. "
            "Can't find it? Check your spam folder. "
            f"The link expires in {minutes} minutes."
        )

    return (
        "Email is not set up on this server. If an account exists for that email, "
        "its reset link has been printed in the backend terminal. "
        f"It expires in {minutes} minutes."
    )


def send_reset_link(email: str) -> None:
    """Create and deliver a reset link. Does nothing if there is no such account."""
    user = db.prepare(
        "SELECT id, email FROM users WHERE email = ?"
    ).get(email.strip().lower())

    if not user:
        return

    now = int(time.time())
    token = secrets.token_urlsafe(32)
    token_hash = _hash_token(token)

    with db.transaction():
        db.prepare(
            "DELETE FROM password_resets WHERE used_at IS NULL AND expires_at <= ?"
        ).run(now)

        recent = db.prepare("""
            SELECT 1 FROM password_resets
            WHERE user_id = ? AND used_at IS NULL AND created_at > ?
        """).get(user["id"], now - RESEND_COOLDOWN_SECONDS)

        if recent:
            return

        db.prepare("""
            INSERT INTO password_resets (token_hash, user_id, created_at, expires_at)
            VALUES (?, ?, ?, ?)
        """).run(token_hash, user["id"], now, now + RESET_TTL_SECONDS)

    # Taken from configuration, never from the request's Host header, which a caller controls.
    vercel = os.getenv("VERCEL_PROJECT_PRODUCTION_URL")
    base_url = (
        os.getenv("FRONTEND_URL")
        or (f"https://{vercel}" if vercel else "http://localhost:5173")
    ).rstrip("/")
    link = f"{base_url}/reset-password?token={token}"

    if not mailer.is_configured():
        print(f"[password reset] SMTP_HOST is not set. Reset link: {link}", flush=True)
        return

    try:
        mailer.send_email(
            user["email"],
            "Reset your Twiggy Genie password",
            "Use this link to choose a new password:\n\n"
            f"{link}\n\n"
            f"It expires in {RESET_TTL_SECONDS // 60} minutes and works once. "
            "If you didn't ask for this, you can ignore this email.\n",
            _email_html(link),
        )
    except Exception:
        logger.exception("Could not send password reset email")
        # Drop the undelivered token so the user can retry straight away.
        db.prepare(
            "DELETE FROM password_resets WHERE token_hash = ?"
        ).run(token_hash)


def _email_html(link: str) -> str:
    """The reset email with a button. Email apps need the styles inline."""
    return f"""\
<div style="background:#f8f8f8;padding:32px 16px;font-family:Arial,sans-serif;color:#1c1c1c">
  <div style="max-width:480px;margin:0 auto;padding:32px;background:#ffffff;border-radius:12px">
    <p style="margin:0 0 24px;font-size:20px;font-weight:bold;color:#c92a3a">Twiggy Genie</p>
    <h1 style="margin:0 0 12px;font-size:22px">Reset your password</h1>
    <p style="margin:0 0 24px;line-height:1.5">Use this button to choose a new password.</p>
    <p style="margin:0 0 24px">
      <a href="{link}" style="display:inline-block;padding:13px 26px;border-radius:8px;background:#c92a3a;color:#ffffff;font-weight:bold;text-decoration:none">Choose a new password</a>
    </p>
    <p style="margin:0 0 12px;line-height:1.5;color:#656565">The link works once and expires in {RESET_TTL_SECONDS // 60} minutes. If you didn't ask for this, you can ignore this email.</p>
    <p style="margin:0;font-size:13px;line-height:1.5;color:#656565;word-break:break-all">Button not working? Open {link}</p>
  </div>
</div>
"""


def reset_password(token, password) -> None:
    validate_password(password)

    invalid_link = AuthError(
        "This reset link is invalid or has expired. Please request a new one."
    )

    if not isinstance(token, str) or not token:
        raise invalid_link

    token_hash = _hash_token(token)
    find_reset = db.prepare("""
        SELECT user_id FROM password_resets
        WHERE token_hash = ? AND used_at IS NULL AND expires_at > ?
    """)

    if not find_reset.get(token_hash, int(time.time())):
        raise invalid_link

    # Hashing is slow on purpose, so do it before taking the database lock.
    password_hash = hash_password(password)

    with db.transaction():
        now = int(time.time())
        reset = find_reset.get(token_hash, now)

        if not reset:
            raise invalid_link

        user_id = reset["user_id"]

        db.prepare(
            "UPDATE users SET password_hash = ? WHERE id = ?"
        ).run(password_hash, user_id)

        # The used row stays: verify_token rejects sessions issued before used_at.
        db.prepare(
            "UPDATE password_resets SET used_at = ? WHERE token_hash = ?"
        ).run(now, token_hash)

        db.prepare(
            "DELETE FROM password_resets WHERE user_id = ? AND token_hash != ?"
        ).run(user_id, token_hash)
