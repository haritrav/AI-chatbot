"""Transactional SMTP email service for verification, password reset, and ticket alerts."""

from email.message import EmailMessage
import html
import smtplib
from urllib.parse import quote

from app.config import ConfigurationError, get_settings


def mask_email(email: str) -> str:
    """Mask local part of an email address for verification-pending display."""
    local, _, domain = email.partition("@")
    if len(local) <= 2:
        masked_local = local[0] + "*" * max(1, len(local) - 1)
    else:
        masked_local = local[0] + "*" * (len(local) - 2) + local[-1]
    return f"{masked_local}@{domain}"


class EmailService:
    """Sends transactional emails via configured SMTP server."""

    def send_email(self, to_email: str, subject: str, text_body: str, html_body: str) -> None:
        settings = get_settings()
        settings.require_smtp_credentials()

        sender = settings.EMAIL_FROM.strip()
        from_header = sender if "<" in sender else f"SupportIQ <{sender}>"

        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = from_header
        msg["To"] = to_email
        reply_to_candidates = [
            addr.strip()
            for addr in settings.SUPPORT_NOTIFICATION_EMAIL.split(",")
            if addr.strip()
        ]
        if reply_to_candidates:
            msg["Reply-To"] = reply_to_candidates[0]
        msg.set_content(text_body)
        msg.add_alternative(html_body, subtype="html")

        try:
            if settings.SMTP_PORT == 465:
                with smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
                    server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
                    server.send_message(msg)
            else:
                with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
                    if settings.SMTP_USE_TLS:
                        server.starttls()
                    server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
                    server.send_message(msg)
        except ConfigurationError:
            raise
        except Exception as exc:
            raise RuntimeError(f"Failed to send email via SMTP: {exc}") from exc

    def send_verification_email(self, to_email: str, full_name: str, token: str) -> None:
        settings = get_settings()
        verify_url = f"{settings.FRONTEND_URL.rstrip('/')}/verify-email?token={quote(token)}"
        safe_name = html.escape(full_name)
        expire_mins = settings.EMAIL_VERIFICATION_EXPIRE_MINUTES
        subject = "Verify your SupportIQ email address"
        text_body = (
            f"Hello {full_name},\n\n"
            f"Thank you for creating a SupportIQ account.\n"
            f"Please verify your email address by visiting the link below (expires in {expire_mins} minutes):\n\n"
            f"{verify_url}\n\n"
            f"If you did not create this account, you can safely ignore this email.\n"
        )
        html_body = f"""
        <div style="font-family:Inter,Arial,sans-serif;max-width:560px;margin:0 auto;padding:24px;background:#f8fafc;border-radius:12px;">
          <div style="background:#ffffff;padding:32px;border-radius:10px;border:1px solid #e2e8f0;">
            <h2 style="color:#0f172a;margin-top:0;">Verify Your Email Address</h2>
            <p style="color:#334155;line-height:1.6;">Hello {safe_name},</p>
            <p style="color:#334155;line-height:1.6;">
              Welcome to <strong>SupportIQ</strong>. Click the button below to verify your email address and activate your account.
              This single-use link expires in <strong>{expire_mins} minutes</strong>.
            </p>
            <p style="margin:28px 0;">
              <a href="{verify_url}" style="background:#0f2744;color:#ffffff;padding:12px 24px;border-radius:8px;text-decoration:none;font-weight:600;display:inline-block;">
                Verify Email Address
              </a>
            </p>
            <p style="color:#64748b;font-size:13px;word-break:break-all;">Or paste this link in your browser:<br>{html.escape(verify_url)}</p>
          </div>
        </div>
        """
        self.send_email(to_email, subject, text_body, html_body)

    def send_password_reset_email(self, to_email: str, full_name: str, token: str) -> None:
        settings = get_settings()
        reset_url = f"{settings.FRONTEND_URL.rstrip('/')}/reset-password?token={quote(token)}"
        safe_name = html.escape(full_name)
        expire_mins = settings.PASSWORD_RESET_EXPIRE_MINUTES
        subject = "Reset your SupportIQ password"
        text_body = (
            f"Hello {full_name},\n\n"
            f"We received a request to reset your SupportIQ password.\n"
            f"Use the single-use link below within {expire_mins} minutes:\n\n"
            f"{reset_url}\n\n"
            f"If you did not request a password reset, you can safely ignore this message.\n"
        )
        html_body = f"""
        <div style="font-family:Inter,Arial,sans-serif;max-width:560px;margin:0 auto;padding:24px;background:#f8fafc;border-radius:12px;">
          <div style="background:#ffffff;padding:32px;border-radius:10px;border:1px solid #e2e8f0;">
            <h2 style="color:#0f172a;margin-top:0;">Password Reset Request</h2>
            <p style="color:#334155;line-height:1.6;">Hello {safe_name},</p>
            <p style="color:#334155;line-height:1.6;">
              Click below to set a new password for your SupportIQ account. This link is valid for one use within <strong>{expire_mins} minutes</strong>.
            </p>
            <p style="margin:28px 0;">
              <a href="{reset_url}" style="background:#0f2744;color:#ffffff;padding:12px 24px;border-radius:8px;text-decoration:none;font-weight:600;display:inline-block;">
                Reset Password
              </a>
            </p>
            <p style="color:#64748b;font-size:13px;word-break:break-all;">Or paste this link:<br>{html.escape(reset_url)}</p>
          </div>
        </div>
        """
        self.send_email(to_email, subject, text_body, html_body)

    def send_ticket_escalation_notification(
        self,
        ticket_number: str,
        customer_email: str,
        issue: str,
        summary: str,
        recipient_emails: list[str] | None = None,
    ) -> None:
        settings = get_settings()
        targets: list[str] = []
        for raw_addr in settings.SUPPORT_NOTIFICATION_EMAIL.split(","):
            cleaned = raw_addr.strip()
            if cleaned and cleaned not in targets:
                targets.append(cleaned)
        for addr in recipient_emails or []:
            cleaned = addr.strip()
            if cleaned and cleaned not in targets:
                targets.append(cleaned)
        if not targets and settings.EMAIL_FROM.strip():
            targets.append(settings.EMAIL_FROM.strip())
        if not targets:
            return
        subject = f"[SupportIQ] Escalated Ticket {ticket_number}: {issue[:60]}"
        text_body = (
            f"Ticket Number: {ticket_number}\n"
            f"Customer: {customer_email}\n"
            f"Issue: {issue}\n\n"
            f"Summary:\n{summary}\n"
        )
        html_body = f"""
        <div style="font-family:Inter,Arial,sans-serif;max-width:560px;margin:0 auto;padding:24px;">
          <h3>New Escalated Support Ticket: {html.escape(ticket_number)}</h3>
          <p><strong>Customer:</strong> {html.escape(customer_email)}</p>
          <p><strong>Issue:</strong> {html.escape(issue)}</p>
          <p><strong>Summary:</strong><br>{html.escape(summary)}</p>
        </div>
        """
        for target in targets:
            self.send_email(target, subject, text_body, html_body)


email_service = EmailService()
