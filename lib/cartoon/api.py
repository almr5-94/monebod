"""Cartoon entry points shared by the ``monebod`` CLI, the MCP server and the Studio (via lib.studio_api).

Nothing here spends credits: packs are files, and the gate runs on this machine.
"""

from __future__ import annotations

from typing import Any, Optional


def _run(name: str, inputs: dict[str, Any]) -> dict[str, Any]:
    from lib import studio_api as api

    tool = api._registry().get(name)
    if tool is None:
        raise api.StudioError(f"the {name} tool is not registered")
    r = tool.execute({k: v for k, v in inputs.items() if v is not None})
    if not r.success:
        raise api.StudioError(r.error or f"{name} failed")
    return r.data


def cartoon_style_packs() -> dict[str, Any]:
    """Every style pack: title, lane, face profile, and the settings no tool reads yet."""
    return _run("style_pack_loader", {"mode": "list"})


def cartoon_style_resolve(pack: Any, *, overrides: Optional[list[dict[str, Any]]] = None,
                          project_id: Optional[str] = None) -> dict[str, Any]:
    """The pack a show works from, with its overrides, version and sha256; saved as style_pack with a project_id."""
    data = _run("style_pack_loader", {"pack": pack, "overrides": overrides})
    if project_id:
        from lib import studio_api as api

        data["saved_to"] = api.save_artifact(project_id, "style_pack", data["pack"], actor="claude")["path"]
    return data


def cartoon_style_import(note: Any, *, decisions: Any = None, output_path: Optional[str] = None) -> dict[str, Any]:
    """Turn a short-form style note into a strict pack; lists every value it interpreted."""
    return _run("style_pack_loader", {"mode": "import", "pack": note, "decisions": decisions, "output_path": output_path})


def cartoon_style_gate(images: list[str], pack: Any, *, model_sheet: Any = None, cast_ids: Optional[list[str]] = None,
                       measured_only: bool = False, output_path: Optional[str] = None) -> dict[str, Any]:
    """Do these frames belong to the show? Each failure names its rule, the number and the limit."""
    return _run("style_gate", {"images": images, "pack": pack, "model_sheet": model_sheet, "cast_ids": cast_ids,
                               "measured_only": measured_only, "output_path": output_path})
