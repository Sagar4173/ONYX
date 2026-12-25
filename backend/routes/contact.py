"""Public contact form intake.

The form is deliberately email-only: each submission is delivered straight to
the support inbox, so it keeps working when the database is degraded and the
host stores no untrusted user content. Abuse is bounded by a honeypot field,
strict size limits, and per-IP rate limits.
"""

import html
import logging
import re
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, EmailStr, StringConstraints, field_validator

from config import settings
from services.notifications.service import email_service
from services.notifications.templates import get_base_template
from utils.log_sanitization import sanitize_log_value
from utils.rate_limit import limiter

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Contact"])

TOPICS = {
    "general": "General question",
    "security": "Security report",
    "billing": "Billing",
    "bug": "Bug report",
    "other": "Something else",
}

# Control characters would allow header/body injection once the value is
# interpolated into the notification email.
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

THANKS_MESSAGE = "Thanks — your message is on its way. We will reply to the address you provided."


class ContactMessage(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)]
    email: EmailStr
    topic: Literal["general", "security", "billing", "bug", "other"] = "general"
    message: Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)]
    # Honeypot: hidden from real users, so any value means an automated submit.
    company: Annotated[str, StringConstraints(max_length=200)] = ""

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        value = " ".join(_CONTROL_CHARS.sub(" ", value).split())
        if len(value) < 2:
            raise ValueError("Please enter your name.")
        return value

    @field_validator("message")
    @classmethod
    def _clean_message(cls, value: str) -> str:
        value = _CONTROL_CHARS.sub("", value).strip()
        if len(value) < 20:
            raise ValueError("Please describe your request in at least 20 characters.")
        return value


def _render_html(payload: ContactMessage, topic_label: str) -> str:
    safe_name = html.escape(payload.name)
    safe_email = html.escape(str(payload.email))
    safe_message = html.escape(payload.message).replace("\n", "<br>")

    return get_base_template(
        title=f"Contact — {topic_label}",
        header_label="Contact form",
        header_subtitle=f"{topic_label} from {safe_name}",
        content=f"""
        <h2 style="margin: 0 0 12px; font-family: Georgia, 'Iowan Old Style', 'Times New Roman', serif; font-size: 25px; line-height: 1.25; font-weight: 400; letter-spacing: -0.01em; color: #f4f1ea;">
            New message from the contact form
        </h2>
        <p style="margin: 0 0 18px; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; font-size: 14px; line-height: 1.65; color: #b1ada2;">
            Reply to this email to answer the sender directly. Their address is set as the Reply-To header.
        </p>
        <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin: 22px 0;">
            <tr>
                <td style="padding: 18px 20px; background-color: #111314; border: 1px solid #232426; border-radius: 10px;">
                    <p style="margin: 0 0 4px; font-family: 'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace; font-size: 9px; letter-spacing: 0.16em; text-transform: uppercase; color: #8b877c;">
                        From
                    </p>
                    <p style="margin: 0 0 14px; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; font-size: 14px; color: #e9e7e1;">
                        {safe_name} &lt;{safe_email}&gt;
                    </p>
                    <p style="margin: 0 0 4px; font-family: 'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace; font-size: 9px; letter-spacing: 0.16em; text-transform: uppercase; color: #8b877c;">
                        Topic
                    </p>
                    <p style="margin: 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; font-size: 14px; color: #e9e7e1;">
                        {html.escape(topic_label)}
                    </p>
                </td>
            </tr>
        </table>
        <div style="padding: 18px 20px; background-color: #111314; border: 1px solid #232426; border-radius: 10px; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; font-size: 14px; line-height: 1.7; color: #d6d2c8;">
            {safe_message}
        </div>
        """,
        footer_text="Sent from the ONYX contact form.",
    )


@router.post("/contact", status_code=status.HTTP_202_ACCEPTED)
@limiter.limit("5/hour")
@limiter.limit("20/day")
async def submit_contact_message(request: Request, payload: ContactMessage):
    if payload.company:
        # Pretend success so automated submitters do not adapt.
        logger.info("Contact form honeypot triggered; discarding submission")
        return {"message": THANKS_MESSAGE}

    inbox = (settings.contact_inbox or settings.email_from or "").strip()
    if not inbox:
        logger.error("Contact form unavailable: set CONTACT_INBOX or EMAIL_FROM")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The contact form is temporarily unavailable. Please try again later.",
        )

    topic_label = TOPICS[payload.topic]
    text_body = (
        "New contact form message\n\n"
        f"Name: {payload.name}\n"
        f"Email: {payload.email}\n"
        f"Topic: {topic_label}\n\n"
        f"{payload.message}\n"
    )

    sent = await email_service.send_email(
        to_email=inbox,
        subject=f"[ONYX Contact] {topic_label} — {payload.name}",
        html_body=_render_html(payload, topic_label),
        text_body=text_body,
        reply_to=str(payload.email),
    )
    if not sent:
        logger.error("Contact form delivery failed for topic=%s", sanitize_log_value(payload.topic))
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="We could not send your message. Please try again in a few minutes.",
        )

    return {"message": THANKS_MESSAGE}
