"""Atomic writes, the stage manifest and the progress checkpoint."""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import polars as pl

from .paths import MANIFEST, PROGRESS, ROOT


def utcnow() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def atomic_write_text(path: Path, text: str) -> None:
    atomic_write_bytes(path, text.encode("utf-8"))


def atomic_write_json(path: Path, obj) -> None:
    atomic_write_text(path, json.dumps(obj, indent=2, sort_keys=False, default=str) + "\n")


def write_parquet(df: pl.DataFrame, path: Path, stage: str, extra: dict | None = None) -> None:
    """Write Parquet atomically (temp file, then rename) and record it in the manifest."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    df.write_parquet(tmp, compression="zstd")
    os.replace(tmp, path)
    manifest = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}
    manifest[stage] = {
        "path": str(path.relative_to(ROOT)),
        "rows": df.height,
        "columns": df.columns,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "written_at": utcnow(),
        **(extra or {}),
    }
    atomic_write_json(MANIFEST, manifest)


def load_progress() -> dict:
    return json.loads(PROGRESS.read_text())


def mark_step(step: str, outputs: list[str], status: str = "done", note: str | None = None) -> None:
    """Mark a step in progress.json and refresh the heartbeat lock."""
    p = load_progress()
    now = utcnow()
    entry = {"status": status, "at": now, "outputs": outputs}
    if note:
        entry["note"] = note
    p["steps"][step] = entry
    p["lock"] = now
    atomic_write_json(PROGRESS, p)
