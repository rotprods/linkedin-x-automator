#!/usr/bin/env python3
"""Encola un clip de video para publicarse en las plataformas según su orientación.

Usa el enrutador orientación→plataforma de state/queue:
  - horizontal (16:9) → X y LinkedIn
  - vertical (9:16)   → TikTok y YouTube Shorts

Uso:
  python3 scripts/enqueue_clip.py --media <URL> --orientation horizontal \\
      --topic "Titulo" [--body "texto"] [--source <url>]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from state import queue  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--media", required=True, help="URL del clip de video")
    ap.add_argument("--orientation", required=True,
                    choices=["horizontal", "vertical", ""],
                    help="horizontal=16:9 (X/LinkedIn), vertical=9:16 (TikTok/YT Shorts)")
    ap.add_argument("--topic", required=True, help="Título/tema del clip")
    ap.add_argument("--body", default="", help="Texto del post (opcional)")
    ap.add_argument("--source", default="", help="URL fuente (opcional)")
    args = ap.parse_args()

    targets = queue.platforms_for(args.orientation)
    if not targets:
        print(f"❌ Ninguna plataforma habilitada para orientación '{args.orientation}' "
              "(revisa config/platforms.yaml -> enabled + video_orientation)")
        return 1

    for plat in targets:
        item = queue.add(
            platform=plat, topic=args.topic, body=args.body,
            source_url=args.source, media_url=args.media,
            orientation=args.orientation, kind="clip",
        )
        print(f"✅ {plat:10s} → enqueued id={item['id']} media={item['media_url'][:60]}...")

    print(f"\nEncolado en {len(targets)} plataformas: {', '.join(targets)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())