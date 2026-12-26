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
        if remaining < 0 or "\ufffd" in raw or any(
            ord(char) < 32 and not char.isspace() for char in raw
        ):
            return ""
        text = " ".join(raw.split())
        if text:
            pages.append(text)
    return ".\n".join(pages)


if __name__ == "__main__":
    if sys.platform.startswith("linux"):
        import resource

        memory = 512 * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
        resource.setrlimit(resource.RLIMIT_CPU, (6, 6))
    sys.stdout.buffer.write(_read_text(sys.stdin.buffer.read(MAX_BYTES + 1)).encode("utf-8"))
