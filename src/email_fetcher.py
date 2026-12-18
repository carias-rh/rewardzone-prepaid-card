"""Fetch Prepaid MasterCard emails via Gmail IMAP and extract vault token URLs."""

import email
import imaplib
import logging
import re
from dataclasses import dataclass
from email.header import decode_header
from typing import Callable, Iterator

from bs4 import BeautifulSoup

from . import config

logger = logging.getLogger(__name__)

TOKEN_URL_RE = re.compile(config.TOKEN_URL_PATTERN, re.IGNORECASE)
VERIFICATION_CODE_RE = re.compile(r"\b([A-Z0-9]{6,12})\b")


def _extract_verification_code(text: str) -> str | None:
    for pattern in (
        r"verification code[:\s]+([A-Z0-9]{6,12})",
        r"your code[:\s]+([A-Z0-9]{6,12})",
        r"code[:\s]+([A-Z0-9]{6,12})",
    ):
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(1).upper()
    for match in VERIFICATION_CODE_RE.finditer(text):
        code = match.group(1)
        if 6 <= len(code) <= 12:
            return code
    return None


@dataclass
class VaultEmail:
    message_id: str
    subject: str
    date: str
    vault_url: str
    token_id: str


def _decode_subject(raw_subject: str | None) -> str:
    if not raw_subject:
        return ""
    parts = decode_header(raw_subject)
    chunks = []
    for part, enc in parts:
        if isinstance(part, bytes):
            chunks.append(part.decode(enc or "utf-8", errors="replace"))
        else:
            chunks.append(part)
    return "".join(chunks)


def _extract_body(msg: email.message.Message) -> str:
    bodies: list[str] = []
    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            if ctype in ("text/html", "text/plain"):
                payload = part.get_payload(decode=True)
                if payload:
                    charset = part.get_content_charset() or "utf-8"
                    bodies.append(payload.decode(charset, errors="replace"))
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            charset = msg.get_content_charset() or "utf-8"
            bodies.append(payload.decode(charset, errors="replace"))
    return "\n".join(bodies)


def _find_vault_url(text: str) -> str | None:
    match = TOKEN_URL_RE.search(text)
    return match.group(0) if match else None


def _token_id_from_url(url: str) -> str:
    return url.rstrip("/").split("/token/")[-1].split("?")[0]


def _peek_message_id(mail: imaplib.IMAP4_SSL, num: bytes) -> str | None:
    """Fetch only Message-ID header (fast) to skip already-processed emails."""
    status, msg_data = mail.fetch(num, "(BODY.PEEK[HEADER.FIELDS (MESSAGE-ID)])")
    if status != "OK" or not msg_data or not msg_data[0]:
        return None
    raw = msg_data[0][1]
    if isinstance(raw, bytes):
        text = raw.decode("utf-8", errors="replace")
    else:
        text = str(raw)
    for line in text.splitlines():
        if line.lower().startswith("message-id:"):
            return line.split(":", 1)[1].strip()
    return None


def fetch_vault_emails(
    user: str | None = None,
    password: str | None = None,
    subject_filter: str | None = None,
    from_filter: str | None = None,
    skip_message_id: Callable[[str], bool] | None = None,
) -> list[VaultEmail]:
    """Connect to Gmail IMAP and return all matching emails with vault links."""
    user = user or config.GMAIL_USER
    password = password or config.GMAIL_PASSWORD
    subject_filter = subject_filter or config.EMAIL_SUBJECT_FILTER
    from_filter = from_filter or config.EMAIL_FROM_FILTER

    if not user or not password:
        raise ValueError("GMAIL_USER and GMAIL_PASSWORD must be set in .env")

    results: list[VaultEmail] = []
    mail = imaplib.IMAP4_SSL("imap.gmail.com")
    try:
        mail.login(user, password)
        # All Mail includes archived messages; Inbox alone under-counts vs Gmail UI.
        status, _ = mail.select('"[Gmail]/All Mail"')
        if status != "OK":
            raise RuntimeError(f"Could not open [Gmail]/All Mail: {status}")

        if from_filter:
            query = f'(SUBJECT "{subject_filter}" FROM "{from_filter}")'
        else:
            query = f'(SUBJECT "{subject_filter}")'
        status, data = mail.search(None, query)
        if status != "OK":
            raise RuntimeError(f"IMAP search failed: {status}")

        ids = data[0].split()
        total = len(ids)
        logger.info("Found %d messages matching subject %r", total, subject_filter)
        print(f"  → scanning {total} Gmail messages (Chrome opens after this) …")

        skipped_headers = 0
        for i, num in enumerate(ids, 1):
            if i == 1 or i == total or i % 10 == 0:
                print(f"  → Gmail scan {i}/{total} …")

            if skip_message_id:
                message_id = _peek_message_id(mail, num)
                if message_id and skip_message_id(message_id):
                    skipped_headers += 1
                    continue

            parsed = _fetch_one(mail, num)
            if parsed:
                results.append(parsed)

        if skipped_headers:
            print(
                f"  → skipped {skipped_headers} already-known messages "
                f"(header-only check)"
            )
        print(f"  → loaded {len(results)} emails with vault links")
    finally:
        try:
            mail.logout()
        except Exception:
            pass

    return results


def _fetch_one(mail: imaplib.IMAP4_SSL, num: bytes) -> VaultEmail | None:
    status, msg_data = mail.fetch(num, "(RFC822)")
    if status != "OK" or not msg_data:
        return None

    raw = msg_data[0][1]
    msg = email.message_from_bytes(raw)
    subject = _decode_subject(msg.get("Subject"))
    date = msg.get("Date", "")
    message_id = msg.get("Message-ID", num.decode()) or num.decode()

    body = _extract_body(msg)
    # Also search HTML hrefs
    soup = BeautifulSoup(body, "html.parser")
    for a in soup.find_all("a", href=True):
        body += " " + a["href"]

    vault_url = _find_vault_url(body)
    if not vault_url:
        logger.warning("No vault URL in message %s (%r)", message_id[:40], subject)
        return None

    return VaultEmail(
        message_id=message_id,
        subject=subject,
        date=date,
        vault_url=vault_url,
        token_id=_token_id_from_url(vault_url),
    )


def iter_pending(
    emails: list[VaultEmail],
    is_done: Callable[[str, str], bool],
) -> Iterator[VaultEmail]:
    for em in emails:
        if not is_done(em.message_id, em.token_id):
            yield em


def fetch_latest_verification_code(
    *,
    user: str | None = None,
    password: str | None = None,
    subject_filter: str | None = None,
) -> str | None:
    """Return the newest verification code from a recent identity email."""
    user = user or config.GMAIL_USER
    password = password or config.GMAIL_PASSWORD
    subject_filter = subject_filter or config.IDENTITY_EMAIL_SUBJECT

    if not user or not password:
        raise ValueError("GMAIL_USER and GMAIL_PASSWORD must be set in .env")

    mail = imaplib.IMAP4_SSL("imap.gmail.com")
    try:
        mail.login(user, password)
        mail.select("INBOX")
        status, data = mail.search(None, f'(SUBJECT "{subject_filter}")')
        if status != "OK" or not data or not data[0]:
            logger.warning("No identity verification emails found")
            return None

        ids = data[0].split()
        for num in reversed(ids[-5:]):
            status, msg_data = mail.fetch(num, "(RFC822)")
            if status != "OK" or not msg_data:
                continue
            raw = msg_data[0][1]
            msg = email.message_from_bytes(raw)
            body = _extract_body(msg)
            soup = BeautifulSoup(body, "html.parser")
            text = soup.get_text(" ", strip=True) + " " + body
            code = _extract_verification_code(text)
            if code:
                logger.info("Found verification code from %r", subject_filter)
                return code
    finally:
        try:
            mail.logout()
        except Exception:
            pass

    logger.warning("Identity email found but no verification code extracted")
    return None
