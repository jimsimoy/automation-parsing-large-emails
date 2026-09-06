# Large Email Parsing Service

<div align="center">

<img src="https://img.shields.io/badge/python-3.11%2B-blue.svg?style=flat-square" alt="Python 3.11+">
<a href="https://github.com/jimsimoy/automation-parsing-large-emails/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg?style=flat-square" alt="License: MIT"></a>
<img src="https://img.shields.io/badge/Google%20Workspace-Gmail%20%2B%20Cloud%20Storage-4285F4.svg?style=flat-square&logo=google&logoColor=white" alt="Google Workspace">

**A Python service that handles inbound emails too large for Gmail auto-forwarding or SendGrid Inbound Parse (typically above 20 MB).**

by [Jan Ivan Simoy](https://github.com/jimsimoy)

</div>

---

## Problem

A common email ingestion pipeline looks like this:

```
Google Workspace mailbox → Gmail auto-forward → SendGrid Inbound Parse → backend endpoint → CMS
```

This fails for large emails because:
- Gmail auto-forwarding drops emails above ~25 MB
- SendGrid Inbound Parse rejects messages above ~30 MB
- MIME encoding overhead means attachments below 25 MB can still produce oversized messages on the wire

## Solution

Two parallel paths based on email size:

```
Small emails  (< 20 MB): Gmail filter → forward to SendGrid → backend endpoint → CMS
Large emails  (≥ 20 MB): Gmail filter → "Large Emails" label → this service → backend endpoint → CMS
```

This service polls the `Large Emails` Gmail label, fetches the raw email via Gmail API, parses MIME, uploads attachments to Google Cloud Storage, and delivers a SendGrid-compatible `multipart/form-data` payload to your existing backend endpoint — no backend changes required.

## Requirements

- Python 3.11+
- A Google Cloud project with Gmail API and Cloud Storage API enabled
- A Google service account with domain-wide delegation configured in Google Workspace Admin
- A GCS bucket for attachment storage

## Setup

### 1. Clone and initialise

```bash
git clone <repo-url>
cd automation-parsing-large-emails
bash setup.sh
```

`setup.sh` will:
- Install `python3-venv` if missing
- Create a Python virtual environment in `venv/`
- Install all dependencies from `requirements.txt`
- Create `secrets/` and `data/` directories
- Report any missing configs

### 2. Create a config for your organisation

```bash
cp config.example.json config.<name>.json
# e.g.
cp config.example.json config.myorg.json
```

Fill in the values — see [Config reference](#config-reference) below.

### 3. Add the service account key

Place the Google service account JSON key at the path specified in your config:

```
secrets/<name>_service_account.json
```

The `secrets/` directory is excluded from git.

### 4. Configure Gmail filters (per mailbox)

In each monitored Gmail mailbox, **disable the account-level auto-forward** and create two filters instead:

| Filter | Action |
|---|---|
| `smaller:20971521` | Forward to your SendGrid inbound parse address |
| `has:attachment larger:20M` | Apply label `Large Emails` |

This routes large emails to this service and small emails to SendGrid with no overlap. The two thresholds are contiguous — emails of exactly 20 MB are covered by the `smaller:20971521` rule.

### 5. Configure Google Workspace domain-wide delegation

In Google Workspace Admin → Security → API Controls → Domain-wide Delegation:

- Add the service account **Client ID** (found in your SA JSON key file under `client_id`)
- Grant scope: `https://www.googleapis.com/auth/gmail.modify`

> One service account with domain-wide delegation covers all mailboxes within the same Google Workspace organisation.

### 6. Run

```bash
bash run_parsing.sh myorg
```

## Running as a systemd service (recommended for production)

Create `/etc/systemd/system/large-email-parser-myorg.service`:

```ini
[Unit]
Description=Large Email Parser — myorg
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/path/to/automation-parsing-large-emails
ExecStart=/path/to/automation-parsing-large-emails/run_parsing.sh myorg
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
```

Enable and start:

```bash
systemctl daemon-reload
systemctl enable large-email-parser-myorg
systemctl start large-email-parser-myorg
systemctl status large-email-parser-myorg
```

View logs:

```bash
journalctl -u large-email-parser-myorg -f
```

## Adding a second organisation

```bash
cp config.example.json config.secondorg.json
# fill in values, add secrets/secondorg_service_account.json
bash run_parsing.sh secondorg
```

Each organisation runs as an independent process with its own dedup database, eml archive, and GCS bucket.

## Config reference

```json
{
  "company": "myorg",
  "google": {
    "service_account_json": "/path/to/secrets/myorg_service_account.json",
    "mailboxes": ["info@yourdomain.com", "support@yourdomain.com"],
    "large_email_label": "Large Emails",
    "parsed_label": "Large Emails Parsed",
    "large_email_threshold_bytes": 20971520
  },
  "storage": {
    "gcs_bucket": "your-bucket-name",
    "signed_url_expiry_seconds": 604800
  },
  "php_endpoint": {
    "url": "https://your-backend.com/api/inbound-email",
    "secret": ""
  },
  "processing": {
    "dedup_db": "/path/to/data/myorg/dedup.db",
    "eml_archive": "/path/to/data/myorg/eml_archive",
    "poll_interval_seconds": 60,
    "max_retries": 3,
    "log_level": "INFO"
  }
}
```

| Field | Description |
|---|---|
| `company` | Identifier used in logs |
| `google.service_account_json` | Path to the service account key file |
| `google.mailboxes` | List of mailboxes to monitor |
| `google.large_email_label` | Gmail label to poll (default: `Large Emails`) |
| `google.parsed_label` | Label applied after successful delivery (default: `Large Emails Parsed`) |
| `google.large_email_threshold_bytes` | Routing threshold in bytes (default: 20 MB) |
| `storage.gcs_bucket` | GCS bucket name, optionally with a folder prefix (`bucket/prefix`) |
| `storage.signed_url_expiry_seconds` | Signed URL lifetime (default: 7 days) |
| `php_endpoint.url` | Full URL of the backend inbound email endpoint |
| `php_endpoint.secret` | Optional shared secret sent as `X-Inbound-Secret` header |
| `processing.dedup_db` | Path to SQLite deduplication database |
| `processing.eml_archive` | Directory for `.eml` backups |
| `processing.poll_interval_seconds` | How often to poll Gmail (default: 60s) |
| `processing.max_retries` | Retry attempts on delivery failure (default: 3) |
| `processing.log_level` | `DEBUG`, `INFO`, `WARNING`, or `ERROR` |

## How it works

1. Polls each configured mailbox for messages in the `Large Emails` label
2. Skips messages already recorded in the dedup database
3. Fetches the raw MIME message via Gmail API
4. Archives the original `.eml` locally for audit and debugging
5. Parses headers, text body, HTML body, and all attachments
6. Uploads each attachment to Google Cloud Storage and generates a signed URL
7. Sends a `multipart/form-data` POST to the backend endpoint in SendGrid-compatible format
8. Marks the message as processed in SQLite
9. Moves the email from `Large Emails` → `Large Emails Parsed`

## SendGrid payload compatibility

The service mimics the SendGrid Inbound Parse POST format so existing backend endpoints require no changes. Fields sent:

`from`, `to`, `cc`, `subject`, `text`, `html`, `headers`, `attachments`, `attachment-info`, `content-ids`, `envelope`, `charsets`, `SPF`, `dkim`, `sender_ip`, plus file uploads as `attachment1`, `attachment2`, ...

## Project structure

```
├── config.example.json     # Template — copy to config.<name>.json
├── config.py               # Config loader
├── main.py                 # Entry point and polling loop
├── gmail_client.py         # Gmail API: poll labels, fetch raw messages
├── mime_parser.py          # MIME parsing into structured dataclass
├── storage.py              # GCS upload and .eml archiving
├── php_client.py           # SendGrid-compatible delivery to backend endpoint
├── deduplication.py        # SQLite dedup store
├── logger.py               # Structured logging
├── requirements.txt        # Python dependencies
├── setup.sh                # One-command server initialisation
├── run_parsing.sh          # Start the service for a given organisation
├── secrets/                # Service account JSON keys (excluded from git)
└── data/                   # Runtime data: dedup DB and eml archives (excluded from git)
```

## License

[MIT](./LICENSE) — free to use, modify, and distribute.
