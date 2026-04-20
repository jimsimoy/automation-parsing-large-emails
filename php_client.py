"""Send SendGrid-compatible multipart/form-data payload to the PHP backend."""
import json
import time
import httpx
from config import PhpEndpointConfig, ProcessingConfig
from mime_parser import ParsedEmail, Attachment
from logger import get_logger

log = get_logger(__name__)

_RETRY_BACKOFF = [5, 15, 45]


def build_sendgrid_payload(parsed: ParsedEmail) -> tuple[dict, dict]:
    """
    Return (form_fields, files) mimicking the SendGrid Inbound Parse POST format.
    Files dict maps 'attachment1', 'attachment2', ... to (filename, data, content_type).
    """
    regular = [a for a in parsed.attachments if not a.is_inline]
    inline  = [a for a in parsed.attachments if a.is_inline]
    all_atts = regular + inline

    attachment_info: dict[str, dict] = {}
    content_ids: dict[str, str] = {}
    files: dict[str, tuple] = {}

    for i, att in enumerate(all_atts, start=1):
        key = f"attachment{i}"
        entry: dict = {
            "filename": att.filename,
            "name": att.filename,
            "type": att.content_type,
        }
        if att.content_id:
            entry["content-id"] = att.content_id
            content_ids[att.content_id] = key
        attachment_info[key] = entry
        files[key] = (att.filename, att.data, att.content_type)

    raw_headers = "\n".join(f"{k}: {v}" for k, v in parsed.raw_headers.items())

    envelope = {
        "to": parsed.to_addrs,
        "from": parsed.from_addr,
    }

    charsets = {
        "to": "UTF-8",
        "from": "UTF-8",
        "subject": "UTF-8",
        "text": "utf-8",
        "html": "utf-8",
    }

    fields: dict[str, str] = {
        "from":            parsed.from_addr,
        "to":              ", ".join(parsed.to_addrs),
        "subject":         parsed.subject,
        "text":            parsed.text_body,
        "html":            parsed.html_body,
        "headers":         raw_headers,
        "attachments":     str(len(all_atts)),
        "attachment-info": json.dumps(attachment_info),
        "content-ids":     json.dumps(content_ids),
        "envelope":        json.dumps(envelope),
        "charsets":        json.dumps(charsets),
        "SPF":             parsed.raw_headers.get("Received-SPF", ""),
        "dkim":            parsed.raw_headers.get("DKIM-Signature", ""),
        "sender_ip":       _extract_sender_ip(parsed.raw_headers),
    }

    if parsed.cc_addrs:
        fields["cc"] = ", ".join(parsed.cc_addrs)

    return fields, files


def _extract_sender_ip(headers: dict) -> str:
    """Best-effort extraction of the originating sender IP from Received headers."""
    for key, val in headers.items():
        if key.lower() == "received-spf":
            for part in val.split(";"):
                part = part.strip()
                if part.startswith("client-ip="):
                    return part.split("=", 1)[1].strip()
    return ""


def send(php_cfg: PhpEndpointConfig, processing_cfg: ProcessingConfig, parsed: ParsedEmail) -> None:
    fields, files = build_sendgrid_payload(parsed)

    headers: dict[str, str] = {}
    if php_cfg.secret:
        headers["X-Inbound-Secret"] = php_cfg.secret

    last_exc = None
    for attempt in range(processing_cfg.max_retries):
        try:
            resp = httpx.post(
                php_cfg.url,
                data=fields,
                files=files,
                headers=headers,
                timeout=60,
            )
            resp.raise_for_status()
            log.info("Delivered message_id=%s (HTTP %d)", parsed.message_id, resp.status_code)
            return
        except httpx.HTTPError as exc:
            last_exc = exc
            wait = _RETRY_BACKOFF[min(attempt, len(_RETRY_BACKOFF) - 1)]
            log.warning(
                "Attempt %d/%d failed: %s — retrying in %ds",
                attempt + 1, processing_cfg.max_retries, exc, wait,
            )
            time.sleep(wait)

    raise RuntimeError(
        f"All {processing_cfg.max_retries} delivery attempts failed for {parsed.message_id}"
    ) from last_exc
