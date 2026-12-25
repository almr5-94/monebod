"""What has happened in a show: ``projects/<show>/ledger/ledger.jsonl``, one fact per line, append only.

No line is ever edited. A correction is a new fact with ``supersedes``. When a fact becomes canon, the same fact is
written again with its new status, and the last line for an id is the one that counts. Whether a fact is superseded is
worked out on reading, never stored.

The episode code is the story order. Facts that are true before the first episode carry the code ``s00e00``.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Iterable

from jsonschema import Draft202012Validator

from lib.cartoon.locking import locked
from schemas.artifacts import load_schema

CODE = re.compile(r"s(\d{2})e(\d{2,3})")
BEFORE_THE_SHOW = "s00e00"


class LedgerError(ValueError):
    """The ledger refuses; the message names the thing to fix."""


def order(code: str) -> tuple[int, int]:
    m = CODE.fullmatch(str(code))
    if not m:
        raise LedgerError(f"Episode code {code!r} must look like s01e03")
    return int(m[1]), int(m[2])


def path(show_dir: Path) -> Path:
    return Path(show_dir) / "ledger" / "ledger.jsonl"


def _parse(text: str) -> list[dict[str, Any]]:
    latest: dict[str, dict[str, Any]] = {}
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            fact = json.loads(line)
            latest[fact["id"]] = fact
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            raise LedgerError(f"Ledger line {n} cannot be read: {exc}") from exc
    return list(latest.values())


def _stored(show_dir: Path) -> list[dict[str, Any]]:
    p = path(show_dir)
    return _parse(p.read_text(encoding="utf-8")) if p.exists() else []


def _replaced(facts: Iterable[dict[str, Any]]) -> set[str]:
    return {f["supersedes"] for f in facts if f.get("supersedes")}


def facts(show_dir: Path) -> list[dict[str, Any]]:
    """Every fact in the order it was first written, with its status today."""
    stored = _stored(show_dir)
    gone = _replaced(f for f in stored if f["status"] == "canon")
    return [{**f, "status": "superseded"} if f["id"] in gone else f for f in stored]


def artifact(show_dir: Path, series_id: str) -> dict[str, Any]:
    return {"version": "1.0", "series_id": series_id, "facts": facts(show_dir)}


def state_before(show_dir: Path, code: str) -> list[dict[str, Any]]:
    """The canon facts that hold when episode ``code`` opens. A later correction does not reach back past it."""
    limit = order(code)
    earlier = [f for f in _stored(show_dir) if f["status"] == "canon" and order(f["episode"]) < limit]
    gone = _replaced(earlier)
    return [f for f in earlier if f["id"] not in gone]


def _change(show_dir: Path, make) -> list[dict[str, Any]]:
    """Append what ``make(stored facts)`` returns, with the file locked from reading to writing."""
    with locked(path(show_dir).with_name(".lock")):
        new = make(_stored(show_dir))
        with open(path(show_dir), "a", encoding="utf-8") as f:
            f.write("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in new))
    return new


def add(show_dir: Path, new_facts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Append facts as ``proposed``. All of them are checked before any is written."""
    if not new_facts:
        raise LedgerError("No facts given")
    check = Draft202012Validator(load_schema("continuity_ledger")["properties"]["facts"]["items"])

    def make(stored: list[dict[str, Any]]) -> list[dict[str, Any]]:
        known = {f["id"]: f for f in stored}
        gone = _replaced(stored)
        number = max((int(m[1]) for i in known if (m := re.fullmatch(r"f(\d+)", i))), default=0)
        out = []
        for given in new_facts:
            if "id" in given or "status" in given:
                raise LedgerError("Leave out id and status: the ledger numbers facts, and approval makes them canon")
            number += 1
            fact = {"id": f"f{number:04d}", **given, "status": "proposed"}
            error = next(check.iter_errors(fact), None)
            if error:
                raise LedgerError(f"Fact about {given.get('subject')!r}: {error.message}")
            when = order(fact["episode"])
            old = fact.get("supersedes")
            if old:
                if old not in known:
                    raise LedgerError(f"There is no fact {old} to supersede")
                if old in gone:
                    raise LedgerError(f"{old} is already superseded; supersede the fact that replaced it")
                if known[old]["subject"] != fact["subject"]:
                    raise LedgerError(f"{old} is about {known[old]['subject']}, not {fact['subject']}")
                if when < order(known[old]["episode"]):
                    raise LedgerError(f"{old} happens in {known[old]['episode']}, after {fact['episode']}")
                gone.add(old)
            known[fact["id"]] = fact
            out.append(fact)
        return out

    return _change(show_dir, make)


def make_canon(show_dir: Path, code: str) -> list[dict[str, Any]]:
    """Turn one episode's proposed facts into canon. The caller has checked that the episode was approved."""
    order(code)
    return _change(show_dir, lambda stored: [{**f, "status": "canon"} for f in stored
                                             if f["episode"] == code and f["status"] == "proposed"])
