"""The agent is told why a Monebod tool refused, and list_pipelines answers in the shape it promises."""
from __future__ import annotations

import asyncio

from mcp_server import monebod_mcp as m


def _call(name: str, args: dict):
    return asyncio.run(m.mcp.call_tool(name, args))


def _text(result) -> str:
    content = result[0] if isinstance(result, tuple) else getattr(result, "content", result)
    return " ".join(getattr(c, "text", str(c)) for c in content)


def test_a_refusal_reaches_the_agent_with_its_reason():
    try:
        _call("approve_stage", {"project_id": "no-such-project-for-this-test", "stage": "compose", "reason": "test"})
    except Exception as exc:  # the SDK raises ToolError to the caller
        said = str(exc)
    else:
        raise AssertionError("approving a stage of a missing project must fail")
    assert "no-such-project-for-this-test" in said and said != "Error executing tool approve_stage"


def test_list_pipelines_returns_the_promised_dict():
    out = m.list_pipelines()
    assert isinstance(out, dict) and out["count"] == len(out["pipelines"]) > 0
    _call("list_pipelines", {})   # passes the SDK's own output check
