"""Clean third-party text before it can become the body of a post.

This removes markup, hidden characters and links with common domains. It does not detect prompt
injection: text from other people still needs human approval before publishing.
"""
from __future__ import annotations

import re
import unicodedata
from urllib.parse import urlsplit

MAX_TEXT = 1200
_TAG = re.compile(r"</?[A-Za-z!][^<>]{0,500}>")
_TLD = (r"(?:com|co|news|io|ai|org|net|eu|dev|blog|media|gov|uk|kr|cn|es|me|xyz|app|site|link|ly|it|to|info|biz|online|"
        r"sh|shop|store|top|club|live|pro|tech|ru|de|fr|br|mx|ar|cl|us|ca|au|in|jp|gg|tv|cc|ws|su|pw|tk|ml|ga|cf|gq|test)")
_LINK = re.compile(
    r"(?:[a-z][a-z0-9+.-]*://|www\.)\S+|(?<![@\w.-])(?:[\w-]+\.)+" + _TLD + r"(?![\w-])(?:[:/?#]\S*)?",
    re.IGNORECASE,
)
# Caracteres que no se ven aunque str.isprintable() los dé por buenos.
_HIDDEN = {0x034F, 0x115F, 0x1160, 0x17B4, 0x17B5, 0x2800, 0x3164, 0xFFA0}


def is_hidden(char: str) -> bool:
    cp = ord(char)
    return (unicodedata.category(char) in {"Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp"} or cp in _HIDDEN
            or 0x180B <= cp <= 0x180F or 0xFE00 <= cp <= 0xFE0F or 0xE0000 <= cp <= 0xE0FFF)


def clean_text(value, limit: int = MAX_TEXT) -> str:
    """Return one line of plain text without links, tags or hidden characters."""
    text = "".join(" " if is_hidden(c) else c for c in str(value or ""))
    text = _LINK.sub("", _TAG.sub(" ", text))
    return " ".join(text.split())[:limit]


def clean_url(value) -> str:
    """Return the link only when it is plain https without embedded credentials."""
    url = str(value or "").strip()
    if any(c.isspace() or is_hidden(c) for c in url):
        return ""
    try:
        parts = urlsplit(url)
        host = parts.hostname
    except ValueError:
        return ""
    if parts.scheme != "https" or not host or parts.username or parts.password:
        return ""
    return url
