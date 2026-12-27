"""Clean third-party text before it can become the body of a post.

This removes links, markup and control characters. It does not detect prompt
injection: text from other people still needs human approval before publishing.
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit

MAX_TEXT = 1200
_TAG = re.compile(r"<[^>]{0,500}>")
_LINK = re.compile(
    r"(?:[a-z][a-z0-9+.-]*://|www\.)\S+|(?<![@\w])(?:[a-z0-9-]+\.)+[a-z]{2,}/\S*",
    re.IGNORECASE,
)
_CTRL = re.compile(r"[\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]")


def clean_text(value, limit: int = MAX_TEXT) -> str:
    """Return one line of plain text without links, tags or hidden characters."""
    text = _CTRL.sub(" ", str(value or ""))
    text = _LINK.sub("", _TAG.sub(" ", text))
    return " ".join(text.split())[:limit]


def clean_url(value) -> str:
    """Return the link only when it is plain https without embedded credentials."""
    url = str(value or "").strip()
    if re.search(r"\s", url) or _CTRL.search(url):
        return ""
    try:
        parts = urlsplit(url)
        host = parts.hostname
    except ValueError:
        return ""
    if parts.scheme != "https" or not host or parts.username or parts.password:
        return ""
    return url
