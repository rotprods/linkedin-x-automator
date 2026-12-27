"""Cliente opcional de la BD central de contenido.

Se activa con dos variables de entorno:
  CONTENT_DB_DIR     carpeta que contiene db.py
  CONTENT_DB_SHA256  huella SHA-256 esperada de db.py
Sin ellas, las funciones devuelven False y el motor sigue con su BD local.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import types
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def _db():
    folder = os.environ.get("CONTENT_DB_DIR", "")
    if not folder:
        return None
    src = Path(folder).expanduser().resolve() / "db.py"
    data = src.read_bytes()
    expected = os.environ.get("CONTENT_DB_SHA256", "").strip().lower()
    if not hmac.compare_digest(hashlib.sha256(data).hexdigest().encode(), expected.encode()):
        raise RuntimeError("db.py no coincide con CONTENT_DB_SHA256; no se importa")
    mod = types.ModuleType("content_db")
    mod.__file__ = str(src)
    exec(compile(data, str(src), "exec"), mod.__dict__)  # los mismos bytes que se han comprobado
    return mod


def add_signal(sig: dict) -> bool:
    db = _db()
    if db is None:
        return False
    return db.add_signal(sig)


def add_post(post: dict) -> bool:
    db = _db()
    if db is None:
        return False
    db.add_post(post)
    return True


def add_metrics(m: dict) -> bool:
    db = _db()
    if db is None:
        return False
    db.add_metrics(m)
    return True


def add_campaign(c_id, name, signal_id, plan) -> bool:
    db = _db()
    if db is None:
        return False
    db.add_campaign(c_id, name, signal_id, plan)
    return True
