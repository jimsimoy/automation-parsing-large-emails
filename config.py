"""Load company config from config.{company}.json.

Usage:
    COMPANY=euromovers venv/bin/python main.py
    venv/bin/python main.py --company euromovers
"""
import json
import os
import sys
from dataclasses import dataclass


@dataclass
class GoogleConfig:
    service_account_json: str
    mailboxes: list[str]
    large_email_label: str
    parsed_label: str
    large_email_threshold_bytes: int


@dataclass
class StorageConfig:
    gcs_bucket: str
    signed_url_expiry_seconds: int


@dataclass
class PhpEndpointConfig:
    url: str
    secret: str


@dataclass
class ProcessingConfig:
    dedup_db: str
    eml_archive: str
    poll_interval_seconds: int
    max_retries: int
    log_level: str


@dataclass
class CompanyConfig:
    company: str
    google: GoogleConfig
    storage: StorageConfig
    php_endpoint: PhpEndpointConfig
    processing: ProcessingConfig


def load(company: str) -> CompanyConfig:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(base_dir, f"config.{company}.json")
    if not os.path.exists(path):
        raise FileNotFoundError(f"Config file not found: {path}")

    with open(path) as f:
        raw = json.load(f)

    g = raw["google"]
    s = raw["storage"]
    p = raw["php_endpoint"]
    pr = raw["processing"]

    return CompanyConfig(
        company=raw["company"],
        google=GoogleConfig(
            service_account_json=g["service_account_json"],
            mailboxes=g["mailboxes"],
            large_email_label=g.get("large_email_label", "Large Emails"),
            parsed_label=g.get("parsed_label", "Large Emails Parsed"),
            large_email_threshold_bytes=g.get("large_email_threshold_bytes", 20 * 1024 * 1024),
        ),
        storage=StorageConfig(
            gcs_bucket=s["gcs_bucket"],
            signed_url_expiry_seconds=s.get("signed_url_expiry_seconds", 7 * 24 * 3600),
        ),
        php_endpoint=PhpEndpointConfig(
            url=p["url"],
            secret=p.get("secret", ""),
        ),
        processing=ProcessingConfig(
            dedup_db=pr.get("dedup_db", f"data/{raw['company']}/dedup.db"),
            eml_archive=pr.get("eml_archive", f"data/{raw['company']}/eml_archive"),
            poll_interval_seconds=pr.get("poll_interval_seconds", 60),
            max_retries=pr.get("max_retries", 3),
            log_level=pr.get("log_level", "INFO"),
        ),
    )


def resolve_company() -> str:
    """Resolve company name from --company flag or COMPANY env var."""
    for i, arg in enumerate(sys.argv[1:], 1):
        if arg == "--company" and i < len(sys.argv):
            return sys.argv[i + 1]
        if arg.startswith("--company="):
            return arg.split("=", 1)[1]
    company = os.getenv("COMPANY", "").strip()
    if not company:
        raise ValueError(
            "Company name required. Set COMPANY=name env var or pass --company name."
        )
    return company
