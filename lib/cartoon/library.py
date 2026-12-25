"""A show's reusable parts: rigs, plates, props, sounds and music under ``projects/<show>/library/``.

``index.json`` is the only record of what exists. Files are copied in, one folder per version, and are never changed or
removed afterwards. The same file added twice is one item: identity is the sha256, not the name.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

from lib.cartoon.ledger import order
from lib.cartoon.locking import locked

FOLDERS = {"rig": "rigs", "plate": "plates", "prop": "props", "sound": "sounds", "music": "music"}
ITEM_ID = re.compile(r"[a-z0-9][a-z0-9_-]*")
ITEM_KEYS = {"id", "kind", "source", "states", "head_angles", "licence", "origin", "note"}


class LibraryError(ValueError):
    """The library refuses; the message names the thing to fix."""


def root(show_dir: Path) -> Path:
    return Path(show_dir) / "library"


def load(show_dir: Path) -> dict[str, Any]:
    p = root(show_dir) / "index.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"version": "1.0", "items": []}


@contextmanager
def _writing(show_dir: Path) -> Iterator[dict[str, Any]]:
    """The index, locked against other sessions, saved in one step when the block succeeds."""
    base = root(show_dir)
    with locked(base / ".lock"):
        index = load(show_dir)
        yield index
        tmp = base / "index.json.tmp"
        tmp.write_text(json.dumps(index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, base / "index.json")


def sha256(path: Path) -> str:
    """One file by its bytes; a folder (a rig in several files) by the names and bytes of everything in it."""
    if path.is_file():
        digest = hashlib.sha256()
        with open(path, "rb") as f:
            while chunk := f.read(1 << 20):
                digest.update(chunk)
        return digest.hexdigest()
    files = sorted(p for p in path.rglob("*") if p.is_file())
    if not files:
        raise LibraryError(f"Nothing to add at {path}")
    lines = [f"{p.relative_to(path).as_posix()}\0{sha256(p)}\n" for p in files]
    return hashlib.sha256("".join(lines).encode()).hexdigest()


def _view(show_dir: Path, item: dict[str, Any]) -> dict[str, Any]:
    return {**item, "absolute_path": str(Path(show_dir) / item["path"])}


def add(show_dir: Path, item: dict[str, Any]) -> dict[str, Any]:
    """Copy a file or folder in and index it. A file already here, under any name, returns the item that has it."""
    unknown = set(item) - ITEM_KEYS
    if unknown:
        raise LibraryError(f"{', '.join(sorted(unknown))} is not an item key; use {', '.join(sorted(ITEM_KEYS))}")
    iid, kind = str(item.get("id") or ""), item.get("kind")
    if not ITEM_ID.fullmatch(iid):
        raise LibraryError(f"Item id {iid!r}: use lowercase letters, digits, - and _")
    if kind not in FOLDERS:
        raise LibraryError(f"Kind {kind!r} is not one of {', '.join(FOLDERS)}")
    if not str(item.get("licence") or "").strip():
        raise LibraryError("Licence is empty")
    source = Path(str(item.get("source") or "")).expanduser()
    if not item.get("source") or not source.exists():
        raise LibraryError(f"No file at {item.get('source')!r}")
    if root(show_dir).resolve().is_relative_to(source.resolve()):
        raise LibraryError(f"{source} contains the library itself")
    sha = sha256(source)
    with _writing(show_dir) as index:
        same = next((i for i in index["items"] if i["sha256"] == sha), None)
        if same:
            return {**_view(show_dir, same), "already_here": True}
        versions = [i for i in index["items"] if i["id"] == iid]
        if versions and versions[0]["kind"] != kind:
            raise LibraryError(f"{iid} is already a {versions[0]['kind']}")
        version = max((i["version"] for i in versions), default=0) + 1
        folder = root(show_dir) / FOLDERS[kind] / iid / f"v{version}"
        if folder.exists():
            raise LibraryError(f"{folder} exists but is not in the index; move it to components/ first")
        if source.is_dir():
            shutil.copytree(source, folder)
            stored = folder
        else:
            folder.mkdir(parents=True)
            stored = folder / source.name
            shutil.copy2(source, stored)
        entry = {"id": iid, "kind": kind, "version": version, "path": stored.relative_to(show_dir).as_posix(),
                 "sha256": sha, "licence": str(item["licence"]).strip(), "states": list(item.get("states") or []),
                 "head_angles": list(item.get("head_angles") or []), "episodes": [],
                 "added_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        entry.update({k: item[k] for k in ("origin", "note") if item.get(k)})
        index["items"].append(entry)
    return {**_view(show_dir, entry), "already_here": False}


def _pick(index: dict[str, Any], iid: str, version: Optional[int]) -> dict[str, Any]:
    found = [i for i in index["items"] if i["id"] == iid and version in (None, i["version"])]
    if not found:
        raise LibraryError(f"No {iid}{f' v{version}' if version else ''} in this show's library")
    return max(found, key=lambda i: (version is not None or "retired" not in i, i["version"]))


def get(show_dir: Path, iid: str, *, version: Optional[int] = None, episode: Optional[str] = None) -> dict[str, Any]:
    """The newest version in use (or the one asked for), checked against its sha256. ``episode`` records the use."""
    if episode:
        order(episode)
    item = _pick(load(show_dir), iid, version)
    path = Path(show_dir) / item["path"]
    if not path.exists():
        raise LibraryError(f"File missing: {item['path']}")
    if sha256(path) != item["sha256"]:
        raise LibraryError(f"File changed since it was registered: {item['path']}")
    if episode and episode not in item["episodes"]:
        with _writing(show_dir) as index:
            item = _pick(index, iid, item["version"])
            if episode not in item["episodes"]:
                item["episodes"].append(episode)
    return _view(show_dir, item)


def find(show_dir: Path, query: Optional[dict[str, Any]] = None) -> list[dict[str, Any]]:
    """Items matching every key of ``query``: id, kind, state, head_angle, episode, text. Retired ones are included and
    marked, unless ``retired`` is false."""
    q = dict(query or {})
    unknown = set(q) - {"id", "kind", "state", "head_angle", "episode", "text", "retired"}
    if unknown:
        raise LibraryError(f"Cannot search by {', '.join(sorted(unknown))}")

    def matches(i: dict[str, Any]) -> bool:
        words = " ".join([i["id"], i["kind"], i.get("note", ""), *i["states"]]).lower()
        return (("id" not in q or i["id"] == q["id"]) and ("kind" not in q or i["kind"] == q["kind"])
                and ("state" not in q or q["state"] in i["states"])
                and ("head_angle" not in q or q["head_angle"] in i["head_angles"])
                and ("episode" not in q or q["episode"] in i["episodes"])
                and ("text" not in q or str(q["text"]).lower() in words)
                and ("retired" not in q or ("retired" in i) == bool(q["retired"])))

    return [_view(show_dir, i) for i in load(show_dir)["items"] if matches(i)]


def retire(show_dir: Path, iid: str, why: str, *, version: Optional[int] = None) -> dict[str, Any]:
    """Mark an item as no longer used. The file and its entry stay."""
    if not str(why or "").strip():
        raise LibraryError("Say why it is retired")
    with _writing(show_dir) as index:
        item = _pick(index, iid, version)
        item.setdefault("retired", {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "why": why})
    return _view(show_dir, item)


def stats(show_dir: Path) -> dict[str, Any]:
    """Counts, and for each episode how much of what it used had been used in an earlier one."""
    items = load(show_dir)["items"]
    episodes: dict[str, dict[str, Any]] = {}
    for code in sorted({e for i in items for e in i["episodes"]}, key=order):
        used = [i for i in items if code in i["episodes"]]
        reused = sum(min(map(order, i["episodes"])) < order(code) for i in used)
        episodes[code] = {"used": len(used), "reused": reused, "reuse_share": round(reused / len(used), 3)}
    return {"items": len(items), "ids": len({i["id"] for i in items}), "retired": sum("retired" in i for i in items),
            "by_kind": {k: sum(i["kind"] == k for i in items) for k in FOLDERS}, "episodes": episodes}


def verify(show_dir: Path) -> dict[str, Any]:
    """Re-read every file. ``passed`` is false when one is missing or no longer matches its sha256."""
    missing, changed = [], []
    items = load(show_dir)["items"]
    for i in items:
        path = Path(show_dir) / i["path"]
        if not path.exists():
            missing.append(i["path"])
        elif sha256(path) != i["sha256"]:
            changed.append(i["path"])
    return {"passed": not missing and not changed, "checked": len(items), "missing": missing, "changed": changed}
