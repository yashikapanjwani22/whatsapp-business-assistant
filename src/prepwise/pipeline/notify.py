"""Email through Brevo and WhatsApp click-to-send text (FR-11, FR-20, US-9, US-17).

Prepwise stores no owner contact details (BR-7, D4). So the nightly digest goes to the
product owner (``PREPWISE_ADMIN_EMAIL``), with each business's list and a wa.me link
that opens WhatsApp with the message ready to send to that owner. The demo business is
never notified. Messages contain business codes, item names and numbers only.
"""

from __future__ import annotations

import datetime as dt
import html
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol
from urllib.parse import quote

from pydantic import SecretStr

from prepwise.pipeline.writeback import RecLine

BREVO_SEND = "https://api.brevo.com/v3/smtp/email"


class Mailer(Protocol):
    def send(
        self,
        to: str,
        subject: str,
        text: str,
        html_body: str,
        attachments: Sequence[tuple[str, bytes]] = (),
    ) -> None: ...


class NotifyError(RuntimeError):
    """Sending failed. The message holds the HTTP status only."""


class BrevoMailer:
    def __init__(self, api_key: SecretStr, sender: str, timeout_s: float = 20.0) -> None:
        self._key = api_key
        self._sender = sender
        self._timeout = timeout_s
        self.sent = 0

    def send(
        self,
        to: str,
        subject: str,
        text: str,
        html_body: str,
        attachments: Sequence[tuple[str, bytes]] = (),
    ) -> None:
        """Send one email; ``attachments`` are (file name, bytes) pairs, e.g. PDFs."""
        import base64

        import requests

        payload: dict[str, object] = {
            "sender": {"name": "Prepwise", "email": self._sender},
            "to": [{"email": to}],
            "subject": subject,
            "textContent": text,
            "htmlContent": html_body,
        }
        if attachments:
            payload["attachment"] = [
                {"name": name, "content": base64.b64encode(data).decode("ascii")}
                for name, data in attachments
            ]
        try:
            response = requests.post(
                BREVO_SEND,
                json=payload,
                headers={"api-key": self._key.get_secret_value(), "accept": "application/json"},
                timeout=self._timeout,
            )
        except requests.RequestException as exc:
            raise NotifyError(f"Brevo unreachable ({type(exc).__name__})") from None
        if response.status_code >= 300:
            raise NotifyError(f"Brevo send failed (HTTP {response.status_code})")
        self.sent += 1


@dataclass
class BusinessList:
    code: str
    target: dt.date
    arm: str
    lines: list[RecLine] = field(default_factory=list)


def whatsapp_text(entry: BusinessList) -> str:
    day = f"{entry.target:%a %d %b}"
    if entry.arm != "treatment":
        return f"Prepwise {day}: tomorrow, prep as usual. / कल हमेशा की तरह बनाएँ।"
    rows = "\n".join(f"{line.item}: {line.qty}" for line in entry.lines)
    return f"Prepwise list for {day} / कल की सूची:\n{rows}"


def whatsapp_link(text: str) -> str:
    """wa.me with no number: WhatsApp asks which chat to send it to."""
    return "https://wa.me/?text=" + quote(text, safe="")


def digest(entries: Sequence[BusinessList], warnings: int) -> tuple[str, str, str]:
    """Subject, plain text and HTML of the nightly email to the product owner."""
    days = sorted({e.target for e in entries})
    subject = f"Prepwise lists for {', '.join(f'{d:%a %d %b}' for d in days)}"
    text_parts, html_parts = [], []
    for e in entries:
        arm = "use Prepwise numbers" if e.arm == "treatment" else "prep as usual (control day)"
        text_parts.append(f"{e.code} · {e.target:%a %d %b} · {arm}")
        rows = "".join(
            f"<tr><td>{html.escape(x.item)}</td><td style='text-align:right'><b>{x.qty}</b></td>"
            f"<td>{html.escape(x.reason)}</td></tr>"
            for x in e.lines
        )
        text_parts += [f"  {x.item}: {x.qty}  ({x.reason})" for x in e.lines]
        link = whatsapp_link(whatsapp_text(e))
        text_parts += [f"  Send on WhatsApp: {link}", ""]
        html_parts.append(
            f"<h3>{html.escape(e.code)} · {e.target:%a %d %b} · {html.escape(arm)}</h3>"
            f"<table cellpadding='4'><tr><th align='left'>Item</th><th>Qty</th>"
            f"<th align='left'>Why</th></tr>{rows}</table>"
            f"<p><a href='{html.escape(link)}'>Send this list on WhatsApp</a></p>"
        )
    note = f"{warnings} data-quality warnings this run." if warnings else "No data warnings."
    text_parts.append(note)
    html_parts.append(f"<p>{note}</p>")
    return subject, "\n".join(text_parts), "".join(html_parts)


def failure_alert(run_id: str, failures: Sequence[tuple[str, str, str]]) -> tuple[str, str, str]:
    """Subject, text and HTML naming each failed business and step (TC-17.1).

    ``failures`` is (business code, step, error class/summary); never secrets or data rows.
    """
    subject = f"Prepwise run failed for {len(failures)} business(es)"
    lines = [f"{code}: failed at step '{step}' ({error})" for code, step, error in failures]
    text = "\n".join(
        [*lines, "", f"Run {run_id}. Their Sheets say 'not updated'; owners prep as usual."]
    )
    body = "".join(f"<li>{html.escape(line)}</li>" for line in lines)
    return subject, text, f"<ul>{body}</ul><p>Run {html.escape(run_id)}.</p>"
