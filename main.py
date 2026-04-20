"""Entry point: polling loop for a single company config.

Usage:
    venv/bin/python main.py --company euromovers
    COMPANY=euromovers venv/bin/python main.py
"""
import time
import config as cfg_module
import gmail_client
import mime_parser
import storage
import php_client
import deduplication
from logger import get_logger


def process_message(cfg, mailbox: str, gmail_message: dict, log) -> None:
    gmail_id = gmail_message["id"]

    if deduplication.is_processed(cfg.processing.dedup_db, gmail_id):
        log.debug("Skipping already-processed message %s", gmail_id)
        return

    raw, _ = gmail_client.fetch_raw_message(cfg.google, mailbox, gmail_id)
    storage.archive_eml(cfg.processing.eml_archive, gmail_id, raw)

    parsed = mime_parser.parse(raw)
    if not parsed.message_id:
        parsed.message_id = gmail_id

    for att in parsed.attachments:
        storage.upload_attachment(
            cfg.google, cfg.storage, parsed.message_id, att.filename, att.data, att.content_type
        )

    php_client.send(cfg.php_endpoint, cfg.processing, parsed)

    deduplication.mark_processed(cfg.processing.dedup_db, gmail_id, mailbox)
    gmail_client.move_to_parsed_label(cfg.google, mailbox, gmail_id)
    log.info("Completed message %s for %s", gmail_id, mailbox)


def run_once(cfg, log) -> None:
    for mailbox in cfg.google.mailboxes:
        log.info("Polling mailbox: %s", mailbox)
        try:
            messages = gmail_client.list_large_unprocessed_messages(cfg.google, mailbox)
            for msg in messages:
                try:
                    process_message(cfg, mailbox, msg, log)
                except Exception:
                    log.exception("Failed to process message %s for %s — skipping", msg["id"], mailbox)
        except Exception:
            log.exception("Error polling mailbox %s — will retry next cycle", mailbox)


def main() -> None:
    company = cfg_module.resolve_company()
    cfg = cfg_module.load(company)
    log = get_logger("main", cfg.processing.log_level)

    log.info("=== Large-email processing service starting [%s] ===", cfg.company)
    log.info("Mailboxes : %s", cfg.google.mailboxes)
    log.info("Threshold : %d bytes", cfg.google.large_email_threshold_bytes)
    log.info("GCS bucket: %s", cfg.storage.gcs_bucket)
    log.info("PHP target: %s", cfg.php_endpoint.url)
    log.info("Poll every: %ds", cfg.processing.poll_interval_seconds)

    while True:
        run_once(cfg, log)
        log.info("Cycle complete — sleeping %ds", cfg.processing.poll_interval_seconds)
        time.sleep(cfg.processing.poll_interval_seconds)


if __name__ == "__main__":
    main()
