"""
Centralized email utility for rendering and sending branded HTML emails.

All emails in the system use the base_email.html template with consistent
branding (MosAIQ LQA design). Each email type provides its specific content
via context variables.
"""

import logging

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string

logger = logging.getLogger(__name__)

DEFAULT_SUPPORT_EMAIL = "support@mosaiq-lqa.com"


def get_support_email():
    return getattr(settings, "SUPPORT_EMAIL", DEFAULT_SUPPORT_EMAIL)


def render_email_html(context):
    """
    Render the branded HTML email template.

    Args:
        context: dict with keys:
            - subject (str): Email subject line
            - user_name (str): Recipient's display name
            - intro_text (str): Paragraph below greeting
            - info_title (str, optional): Title for the info card
            - info_rows (list of tuples, optional): [(label, value), ...]
            - cta_url (str, optional): Button link URL
            - cta_text (str, optional): Button label
            - cta_subtext (str, optional): Text below the button
            - note_text (str, optional): Text inside the bottom note card
            - note_link_url (str, optional): Link in note card
            - note_link_text (str, optional): Link text in note card
            - support_email (str, optional): Footer support email
    Returns:
        str: Rendered HTML string
    """
    context.setdefault("support_email", get_support_email())
    return render_to_string("emails/base_email.html", context)


def render_plain_text(context):
    """
    Build a plain-text fallback from the same context dict.
    """
    lines = [f"Hello {context.get('user_name', '')},", ""]
    lines.append(context.get("intro_text", ""))
    lines.append("")

    if context.get("info_rows"):
        if context.get("info_title"):
            lines.append(context["info_title"])
        for label, value in context["info_rows"]:
            lines.append(f"  {label}: {value}")
        lines.append("")

    if context.get("cta_url"):
        if context.get("cta_text"):
            lines.append(context["cta_text"])
        lines.append(context["cta_url"])
        lines.append("")
        if context.get("cta_subtext"):
            lines.append(context["cta_subtext"])
            lines.append("")

    if context.get("note_text"):
        lines.append(context["note_text"])
        if context.get("note_link_url"):
            lines.append(f"{context.get('note_link_text', 'Link')}: {context['note_link_url']}")
        lines.append("")

    support = context.get("support_email", get_support_email())
    lines.append("This is an automated notification from MosAIQ LQA.")
    lines.append(f"For assistance, contact {support}")
    return "\n".join(lines)


def send_branded_email(subject, context, recipient_list, fail_silently=True):
    """
    Send a branded HTML email with plain-text fallback.

    Args:
        subject (str): Email subject
        context (dict): Template context (see render_email_html)
        recipient_list (list[str]): Recipient email addresses
        fail_silently (bool): Whether to suppress send errors

    Returns:
        int: Number of emails sent (0 or 1)
    """
    context["subject"] = subject
    html_message = render_email_html(context)
    plain_message = render_plain_text(context)

    return send_mail(
        subject=subject,
        message=plain_message,
        from_email=getattr(settings, "DEFAULT_FROM_EMAIL", "noreply@mosaiq.com"),
        recipient_list=recipient_list,
        html_message=html_message,
        fail_silently=fail_silently,
    )
