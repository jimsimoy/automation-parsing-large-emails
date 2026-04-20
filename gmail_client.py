"""Gmail API client: list large messages and fetch raw MIME."""
import base64
from googleapiclient.discovery import build
from google.oauth2 import service_account
from config import GoogleConfig
from logger import get_logger

log = get_logger(__name__)

SCOPES = ["https://www.googleapis.com/auth/gmail.modify"]


def _build_service(cfg: GoogleConfig, mailbox: str):
    creds = service_account.Credentials.from_service_account_file(
        cfg.service_account_json, scopes=SCOPES
    )
    return build("gmail", "v1", credentials=creds.with_subject(mailbox), cache_discovery=False)


def list_large_unprocessed_messages(cfg: GoogleConfig, mailbox: str) -> list[dict]:
    service = _build_service(cfg, mailbox)
    label_id = _get_or_create_label(service, cfg.large_email_label)
    results = service.users().messages().list(userId="me", labelIds=[label_id]).execute()
    messages = results.get("messages", [])
    log.info("Found %d message(s) in label '%s' for %s", len(messages), cfg.large_email_label, mailbox)
    return messages


def fetch_raw_message(cfg: GoogleConfig, mailbox: str, message_id: str) -> tuple[bytes, dict]:
    service = _build_service(cfg, mailbox)
    msg = service.users().messages().get(userId="me", id=message_id, format="raw").execute()
    raw = base64.urlsafe_b64decode(msg["raw"])
    metadata = {
        "gmail_id": message_id,
        "size_estimate": msg.get("sizeEstimate", 0),
        "label_ids": msg.get("labelIds", []),
    }
    log.info("Fetched raw message %s (est. %d bytes)", message_id, metadata["size_estimate"])
    return raw, metadata


def move_to_parsed_label(cfg: GoogleConfig, mailbox: str, message_id: str) -> None:
    """Remove the large-email label and add the parsed label to mark completion."""
    service = _build_service(cfg, mailbox)
    remove_id = _get_or_create_label(service, cfg.large_email_label)
    add_id = _get_or_create_label(service, cfg.parsed_label)
    service.users().messages().modify(
        userId="me",
        id=message_id,
        body={"removeLabelIds": [remove_id], "addLabelIds": [add_id]},
    ).execute()
    log.info("Moved message %s → '%s'", message_id, cfg.parsed_label)


def _get_or_create_label(service, label_name: str) -> str:
    labels = service.users().labels().list(userId="me").execute().get("labels", [])
    for label in labels:
        if label["name"].lower() == label_name.lower():
            return label["id"]
    created = service.users().labels().create(
        userId="me", body={"name": label_name, "messageListVisibility": "show"}
    ).execute()
    log.info("Created Gmail label '%s' with id %s", label_name, created["id"])
    return created["id"]
