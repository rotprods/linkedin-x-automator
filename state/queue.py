"""Robust publish queue (JSON, tracked). Replaces the fragile .md queue.

Each item has a unique id so marking is atomic and unambiguous (fixes #15).
The queue is read/written by scripts and the scheduled jobs.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import uuid
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

QUEUE_FILE = Path(__file__).resolve().parent / "queue.json"
MAD = ZoneInfo("Europe/Madrid")
# Seguir con una cola vacía borraría los pendientes en la próxima escritura.
_DAMAGED = "state/queue.json está dañado; repáralo o recupera una copia antes de seguir"


def _now() -> str:
    """Own timestamps in Europe/Madrid, not UTC (fixes the 2h best_hours drift)."""
    return datetime.now(MAD).isoformat(timespec="seconds")


def _load() -> list[dict]:
    if not QUEUE_FILE.exists():
        return []
    try:
        items = json.loads(QUEUE_FILE.read_text(encoding="utf-8"))
    except ValueError as exc:  # JSON o UTF-8 no válidos
        raise RuntimeError(_DAMAGED) from exc
    if not isinstance(items, list) or not all(isinstance(it, dict) for it in items):
        raise RuntimeError(_DAMAGED)
    return items


def _save(items: list[dict]) -> None:
    fd, tmp = tempfile.mkstemp(dir=QUEUE_FILE.parent, prefix=".queue-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, 0o644)
        os.replace(tmp, QUEUE_FILE)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def add(platform: str, topic: str, body: str, source_url: str = "", image_url: str = "",
        kind: str = "news", media_url: str = "", orientation: str = "",
        untrusted: bool = True) -> dict:
    """Append a pending item. Returns the item.

    kind: 'news' (cite the source_url) or 'opinion' (original thought-post,
    e.g. checklists/takes — source_url optional). The watchdog only requires a
    source for kind='news'.

    untrusted: True (default) means the text may come from other people and a
    person must approve it with ``hourly_tick.py --approve ID`` first.

    clip fields:
      media_url  — the video/file URL to publish (horizontal 16:9 or vertical 9:16).
      orientation — 'horizontal' (X, LinkedIn) | 'vertical' (TikTok, YouTube Shorts).
    """
    items = _load()
    item = {
        "id": uuid.uuid4().hex[:12],
        "platform": platform,
        "topic": topic,
        "body": body,
        "source_url": source_url,
        "image_url": image_url,
        "media_url": media_url,
        "orientation": orientation,
        "kind": kind,
        "untrusted": untrusted,
        "status": "pending",
        "created_at": _now(),
    }
    items.append(item)
    _save(items)
    return item


# --- Enrutador orientación → plataformas --------------------------
# Los clips horizontales (16:9) van a X y LinkedIn; los verticales (9:16) a
# TikTok y YouTube Shorts. Consulta config/platforms.yaml (video_orientation).

def platforms_for(orientation: str, plat_cfg: dict | None = None) -> list[str]:
    """Plataformas que publican una orientación dada, según la config.

    orientation: 'horizontal' | 'vertical' | '' (todas las habilitadas).
    Devuelve la lista de slugs de plataforma habilitadas que coinciden.
    """
    if plat_cfg is None:
        from signal_pipeline import config as cfg
        plat_cfg = cfg.platforms().get("platforms", {})
    out = []
    for slug, p in plat_cfg.items():
        if not p.get("enabled", False):
            continue
        if not orientation:
            out.append(slug)
            continue
        if p.get("video_orientation") == orientation:
            out.append(slug)
    return out


def orientation_for(platform: str, plat_cfg: dict | None = None) -> str:
    """Orientación esperada de una plataforma según la config."""
    if plat_cfg is None:
        from signal_pipeline import config as cfg
        plat_cfg = cfg.platforms().get("platforms", {})
    p = plat_cfg.get(platform, {})
    return p.get("video_orientation", "")


def next_pending(platform: str | None = None) -> dict | None:
    """First pending item (optionally filtered by platform)."""
    items = _load()
    for it in items:
        if it.get("status") != "pending":
            continue
        if platform and it.get("platform") != platform:
            continue
        return it
    return None


def mark_published(item_id: str, external_id: str) -> bool:
    items = _load()
    for it in items:
        if it.get("id") == item_id and it.get("status") == "pending":
            it["status"] = "published"
            it["external_id"] = external_id
            it["published_at"] = _now()
            _save(items)
            return True
    return False


def content_digest(item: dict) -> str:
    """Fingerprint of everything that would be published for this item."""
    fields = [str(item.get(k) or "") for k in ("id", "platform", "topic", "body", "source_url", "image_url", "media_url")]
    return hashlib.sha256(json.dumps(fields, ensure_ascii=False).encode("utf-8", "surrogatepass")).hexdigest()


def is_approved(item: dict) -> bool:
    """Only an explicit ``untrusted: false`` skips approval. Editing an item voids it.

    This guards against text that slips through, not against a process that can already
    write this file or drive a terminal.
    """
    return item.get("untrusted") is False or item.get("approved_digest") == content_digest(item)


def approve(item_id: str, digest: str) -> bool:
    """Approve exactly the content that was reviewed."""
    items = _load()
    for it in items:
        if it.get("id") == item_id and it.get("status") == "pending" and content_digest(it) == digest:
            it["approved_digest"] = digest
            it["approved_at"] = _now()
            _save(items)
            return True
    return False


def list_pending() -> list[dict]:
    return [it for it in _load() if it.get("status") == "pending"]


def list_published() -> list[dict]:
    return [it for it in _load() if it.get("status") == "published"]


def count() -> dict:
    items = _load()
    return {"pending": sum(1 for i in items if i.get("status") == "pending"),
            "published": sum(1 for i in items if i.get("status") == "published"),
            "total": len(items)}