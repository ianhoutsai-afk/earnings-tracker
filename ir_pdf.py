"""Bounded text extraction for public IR announcements. Never infer text from images."""

import io
from pathlib import Path
import subprocess
import sys

MAX_BYTES = 6 * 1024 * 1024
MAX_PAGES = 24
MAX_CHARS = 250_000


def extract_pdf_text(body: bytes) -> str:
    """Return selectable announcement text, or an empty string on any extraction failure."""
    if not (
        isinstance(body, bytes)
        and len(body) <= MAX_BYTES
        and body.startswith(b"%PDF-")
        and body.rstrip().endswith(b"%%EOF")
    ):
        return ""

    # An input byte limit alone cannot bound compressed page streams. Isolate the
    # parser so malformed files cannot exhaust the scanner's memory or CPU.
    try:
        result = subprocess.run(
            [sys.executable, "-B", str(Path(__file__).resolve())],
            input=body,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=8,
            check=False,
        )
        return result.stdout.decode("utf-8") if result.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired, UnicodeError):
        return ""


def _read_text(body: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(body), strict=True)
    if reader.is_encrypted or not 1 <= len(reader.pages) <= MAX_PAGES:
        return ""
    pages = []
    remaining = MAX_CHARS
    for page in reader.pages:
        raw = page.extract_text()
        remaining -= len(raw)
        if (
            remaining < 0
            or "\ufffd" in raw
            or any(ord(char) < 32 and not char.isspace() for char in raw)
        ):
            return ""
        text = "\n".join(
            " ".join(line.split()) for line in raw.splitlines() if line.strip()
        )
        if text:
            pages.append(text)
    return ".\n".join(pages)


if __name__ == "__main__":
    if sys.platform.startswith("linux"):
        import resource

        memory = 512 * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
        resource.setrlimit(resource.RLIMIT_CPU, (6, 6))
    sys.stdout.buffer.write(
        _read_text(sys.stdin.buffer.read(MAX_BYTES + 1)).encode("utf-8")
    )


def calendar_text(text):
    """Normalize only complete two-cell rows. Never pair dates across lines."""
    import re
    from official_events import DAY, QUARTER, UNCERTAIN, WITHDRAWN

    label = rf"(?:{QUARTER}) (?:FY ?)?20\d\d (?:earnings|financial results) (?:release|announcement)(?: date)?"
    lines = text.splitlines()
    calendar = re.search(
        r"financial calendar|reporting schedule|earnings calendar|financial results release|earnings release",
        text,
        re.I,
    )
    if not calendar:
        return text
    if (
        UNCERTAIN.search(text)
        or WITHDRAWN.search(text)
        or re.search(
            r"subject to change|indicative|not final|dates may|proposed|cancelled|postponed",
            text,
            re.I,
        )
    ):
        return ""
    normalized = []
    for line in lines:
        for pattern in [
            rf"(?P<label>{label})[ |:–—-]+(?P<date>{DAY})",
            rf"(?P<date>{DAY})[ |:–—-]+(?P<label>{label})",
        ]:
            match = re.fullmatch(pattern, line.strip().rstrip("."), re.I)
            if match:
                quarter = re.split(
                    r" earnings| financial results", match["label"], flags=re.I
                )[0]
                normalized.append(quarter + " Earnings Release: " + match["date"])
                break
        else:
            normalized.append(line)
    return ". ".join(normalized)
