"""Parse raw EML bytes into structured fields and attachment blobs."""
import email
import email.policy
from dataclasses import dataclass, field
from logger import get_logger

log = get_logger(__name__)


@dataclass
class Attachment:
    filename: str
    content_type: str
    data: bytes
    is_inline: bool = False
    content_id: str = ""


@dataclass
class ParsedEmail:
    message_id: str
    from_addr: str
    to_addrs: list[str]
    cc_addrs: list[str]
    bcc_addrs: list[str]
    subject: str
    date: str
    text_body: str
    html_body: str
    attachments: list[Attachment] = field(default_factory=list)
    raw_headers: dict = field(default_factory=dict)


def parse(raw: bytes) -> ParsedEmail:
    msg = email.message_from_bytes(raw, policy=email.policy.default)

    def addr_list(header: str) -> list[str]:
        val = msg.get(header, "")
        return [a.strip() for a in val.split(",") if a.strip()] if val else []

    text_body = ""
    html_body = ""
    attachments: list[Attachment] = []

    for part in msg.walk():
        ct = part.get_content_type()
        disp = part.get_content_disposition() or ""

        if ct == "text/plain" and not disp:
            text_body = part.get_content()
        elif ct == "text/html" and not disp:
            html_body = part.get_content()
        elif disp in ("attachment", "inline") or part.get_filename():
            payload = part.get_payload(decode=True)
            if payload is not None:
                attachments.append(
                    Attachment(
                        filename=part.get_filename() or "unnamed",
                        content_type=ct,
                        data=payload,
                        is_inline=(disp == "inline"),
                        content_id=part.get("Content-ID", "").strip("<>"),
                    )
                )

    parsed = ParsedEmail(
        message_id=msg.get("Message-ID", "").strip(),
        from_addr=msg.get("From", ""),
        to_addrs=addr_list("To"),
        cc_addrs=addr_list("Cc"),
        bcc_addrs=addr_list("Bcc"),
        subject=msg.get("Subject", ""),
        date=msg.get("Date", ""),
        text_body=text_body,
        html_body=html_body,
        attachments=attachments,
        raw_headers=dict(msg.items()),
    )
    log.info(
        "Parsed email '%s' from %s — %d attachment(s)",
        parsed.subject,
        parsed.from_addr,
        len(parsed.attachments),
    )
    return parsed
