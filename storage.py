"""Upload attachments to Google Cloud Storage and return signed URLs."""
import datetime
import os
from google.cloud import storage
from google.oauth2 import service_account
from config import StorageConfig, GoogleConfig
from logger import get_logger

log = get_logger(__name__)


def _parse_bucket(gcs_bucket: str) -> tuple[str, str]:
    """Split 'bucket-name/optional/prefix' into (bucket_name, prefix)."""
    parts = gcs_bucket.split("/", 1)
    return parts[0], (parts[1].rstrip("/") + "/") if len(parts) > 1 else ""


def _client(google_cfg: GoogleConfig) -> storage.Client:
    creds = service_account.Credentials.from_service_account_file(
        google_cfg.service_account_json,
        scopes=["https://www.googleapis.com/auth/cloud-platform"],
    )
    return storage.Client(credentials=creds)


def upload_attachment(
    google_cfg: GoogleConfig,
    storage_cfg: StorageConfig,
    message_id: str,
    filename: str,
    data: bytes,
    content_type: str,
) -> str:
    client = _client(google_cfg)
    bucket_name, prefix = _parse_bucket(storage_cfg.gcs_bucket)
    bucket = client.bucket(bucket_name)
    blob_name = f"{prefix}email-attachments/{message_id}/{filename}"
    blob = bucket.blob(blob_name)
    blob.upload_from_string(data, content_type=content_type)
    url = blob.generate_signed_url(
        version="v4",
        expiration=datetime.timedelta(seconds=storage_cfg.signed_url_expiry_seconds),
        method="GET",
    )
    log.info("Uploaded %s → gs://%s/%s", filename, bucket_name, blob_name)
    return url


def archive_eml(eml_archive_path: str, message_id: str, raw: bytes) -> None:
    os.makedirs(eml_archive_path, exist_ok=True)
    path = os.path.join(eml_archive_path, f"{message_id}.eml")
    with open(path, "wb") as f:
        f.write(raw)
    log.info("Archived .eml → %s", path)
