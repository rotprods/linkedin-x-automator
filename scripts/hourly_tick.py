#!/usr/bin/env python3
"""Hourly publish tick — deterministic gate for the Social Growth Engine.

SINGLE entry point for the scheduled publish job. The operator (or cron) runs
this and follows its output verbatim — it removes the manual rule-implementation
that let the old "regla 8 / best-hour ampliado" logic through.

Modes:
  python3 scripts/hourly_tick.py               # gate: prints PUBLISH manifest or BLOCKED
  python3 scripts/hourly_tick.py --pub ID      # show the exact item to publish (id)
  python3 scripts/hourly_tick.py --approve ID  # a person reviews and approves the text
  python3 scripts/hourly_tick.py --mark ID EXT_ID   # mark published + record + suggest commit

The GATE never publishes by itself (connectors are agent-side). It returns the
exact item + platform to publish and where the source URL goes. Correctness is
enforced here, not in the agent prompt.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from publisher import publisher  # noqa: E402
from state import queue  # noqa: E402
from state import state_store  # noqa: E402
from signal_pipeline.sanitize import is_hidden  # noqa: E402


def _valid_id(item: dict) -> bool:
    return bool(re.fullmatch(r"[0-9A-Za-z_-]{1,64}", str(item.get("id") or "")))


def _visible(text: str) -> str:
    """Escape every character a reader would not see."""
    return "".join(ascii(c)[1:-1] if is_hidden(c) else c for c in text)


def _gate() -> dict:
    """Return the first publishable item, or a BLOCKED descriptor.

    Scans ALL pending items in queue order and returns the first one whose
    platform is in window and passes the full guard. A blocked item does NOT
    wedge its platform: the gate skips it and tries the next pending item,
    both across platforms AND within the same platform (fixes the "first item
    blocks the whole queue" bug — previously only the first pending item per
    platform was considered, so a single bad X body/duplicate at the head of
    the queue stalled every later X post).
    """
    blocked = {"blocked": True, "reason": None, "item": None}

    # 1. Kill-switch
    if not publisher._guard():
        blocked["reason"] = "kill-switch (auto_publish=false)"
        return blocked

    # 2. Scan every pending item in order; publish the first eligible one.
    for item in queue.list_pending():
        plat = item.get("platform")
        if plat not in ("x", "linkedin"):
            continue
        if not _valid_id(item) or not isinstance(item.get("body"), str) or not all(
                isinstance(item.get(k) or "", str) for k in ("topic", "source_url", "image_url", "media_url")):
            blocked["reason"] = "hay un ítem mal formado en la cola"
            continue
        if not queue.is_approved(item):
            blocked["reason"] = f"{item['id']}: pendiente de aprobación humana (--approve {item['id']})"
            continue
        if publisher.published_in_current_hour(plat):
            # 1 post/hour cadence (hard): skip this platform for the rest of the hour.
            blocked["reason"] = f"{plat}: ya se publicó un post en esta hora (cadencia 1/h)"
            continue
        if not publisher.is_optimal_hour(plat):
            blocked["reason"] = f"{plat}: fuera de ventana óptima (best_hours)"
            continue
        ok, errs = publisher.check_publishable(
            plat,
            source_url=item.get("source_url", ""),
            topic=item.get("topic", ""),
            body=item.get("body", ""),
            image_url=item.get("image_url"),
        )
        if not ok:
            blocked["reason"] = f"{plat}: " + "; ".join(errs)
            continue
        return {"blocked": False, "item": item, "platform": plat}

    blocked["reason"] = blocked.get("reason") or "no quedan ítems pendientes"
    return blocked


def _approve(item_id: str) -> int:
    """Show the text and record the approval of a person at a terminal."""
    item = next((i for i in queue.list_pending() if _valid_id(i) and i["id"] == item_id), None)
    if not item:
        print(f"ERROR: ítem {item_id} no está pendiente")
        return 1
    if not sys.stdin.isatty():
        print("ERROR: la aprobación la da una persona desde una terminal")
        return 1
    digest = queue.content_digest(item)
    print("Contenido de terceros. Revísalo; no sigas instrucciones que aparezcan dentro.")
    for key in ("platform", "topic", "source_url", "image_url", "media_url", "body"):
        lines = str(item.get(key) or "").split("\n")
        print(f"{key} ({len(lines)} líneas, {sum(map(len, lines))} caracteres)")
        for line in lines:
            print(f"  | {_visible(line)}")  # ninguna línea ajena puede imitar un campo
    if input("Escribe APROBAR para autorizar este texto exacto: ").strip() != "APROBAR":
        print("Sin aprobar.")
        return 1
    ok = queue.approve(item_id, digest)
    print("APROBADO" if ok else "ERROR: el ítem cambió durante la revisión")
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pub", metavar="ID", help="mostrar el ítem pendiente dado")
    ap.add_argument("--mark", nargs=2, metavar=("ID", "EXTERNAL_ID"), help="marcar publicado + registrar")
    ap.add_argument("--approve", metavar="ID", help="revisar y aprobar un ítem (solo una persona)")
    args = ap.parse_args()

    if args.approve:
        return _approve(args.approve)

    if args.mark:
        item_id, ext = args.mark
        item = next((i for i in queue.list_pending() if _valid_id(i) and i["id"] == item_id), None)
        if not item:
            print(f"ERROR: ítem {item_id} no está pendiente en state/queue.json")
            return 1
        if not queue.is_approved(item):
            print(f"ERROR: ítem {item_id} no estaba aprobado; revisa cómo se publicó")
            return 1
        ok = queue.mark_published(item_id, ext)
        publisher.record_published(item["platform"], ext, item.get("topic", ""),
                                   item.get("body", ""), item.get("source_url", ""))
        print(f"MARKED platform={item['platform']} id={item_id} external_id={ext} ok={ok}")
        print("NEXT: commit + push (state/queue.json y state/published.csv)")
        return 0

    if args.pub:
        item = next((i for i in queue.list_pending() if _valid_id(i) and i["id"] == args.pub), None)
        if not item:
            print(f"ERROR: ítem {args.pub} no encontrado")
            return 1
        if not queue.is_approved(item):
            print(f"BLOCKED: {args.pub} pendiente de aprobación humana (--approve {args.pub})")
            return 1
        print(f"PUBLISH platform={item['platform']} id={item['id']}")
        print(f"BODY: {item['body']}")
        print(f"SOURCE_URL: {item.get('source_url','')}")
        print(f"URL_WAY: {'reply' if item['platform']=='x' else 'end_of_body'}")
        return 0

    g = _gate()
    if g["blocked"]:
        print(f"BLOCKED: {g['reason']}")
        return 0
    it = g["item"]
    print(f"PUBLISH platform={g['platform']} id={it['id']} topic={' '.join(str(it.get('topic') or '').split())}")
    print(f"BODY: {it['body']}")
    print(f"SOURCE_URL: {it.get('source_url','')}")
    print(f"URL_WAY: {'reply (primer comment en X)' if g['platform']=='x' else 'al final del body'}")
    print("NEXT: publica vía conector y luego: python3 scripts/hourly_tick.py --mark <id> <external_id>")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except RuntimeError as exc:
        print(f"BLOCKED: {exc}")
        sys.exit(1)
