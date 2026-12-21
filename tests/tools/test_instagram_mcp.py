"""The Instagram connector against a local stand-in for Meta's API (no network, no real account)."""

from __future__ import annotations

import asyncio
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from mcp_server import instagram_mcp as ig


@pytest.fixture
def meta(tmp_path, monkeypatch):
    calls: list[tuple] = []
    state = {"status": ["IN_PROGRESS", "FINISHED"], "n": 0, "fail": None}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def handle_any(self):
            u = urlparse(self.path)
            size = int(self.headers.get("Content-Length") or 0)
            params = json.loads(self.rfile.read(size)) if size else {k: v[0] for k, v in parse_qs(u.query).items()}
            path = u.path.replace("/v27.0", "", 1)  # Facebook-host calls keep their /fb prefix
            calls.append((self.command, path, params, self.headers.get("Authorization")))
            code, out = 200, {"data": []}
            if state["fail"]:
                code, out = 400, {"error": {"message": state["fail"]}}
            elif path == "/refresh_access_token":
                out = {"access_token": "renewed", "expires_in": 5184000}
            elif path == "/me":
                out = {"user_id": "77", "username": "lt_test", "account_type": "BUSINESS"}
            elif state.get("fb") and path in state["fb"]:
                out = state["fb"][path]
                code = 400 if "error" in out else 200
            elif path == "/fb/debug_token":
                out = {"data": {"expires_at": 0}}
            elif path == "/77/media" and self.command == "POST":
                state["n"] += 1
                out = {"id": f"c{state['n']}"}
            elif path == "/77/media_publish":
                out = {"id": "m1"}
            elif path == "/m1":
                out = {"id": "m1", "permalink": "https://www.instagram.com/p/x/"}
            elif path.startswith("/c"):
                out = {"status_code": state["status"].pop(0) if len(state["status"]) > 1 else state["status"][0]}
            body = json.dumps(out).encode()
            self.send_response(code)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        do_GET = do_POST = do_DELETE = handle_any

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    client = ig.Client(tmp_path / "s" / "instagram.json", f"http://127.0.0.1:{server.server_port}", 0,
                       f"http://127.0.0.1:{server.server_port}/fb")
    monkeypatch.setattr(ig, "client", client)
    client.login("tok")
    calls.clear()
    yield client, calls, state
    server.shutdown()
    server.server_close()


def test_login_file_is_private_and_missing_login_explains_itself(meta):
    client, _, _ = meta
    assert client.secret.stat().st_mode & 0o777 == 0o600
    client.secret.unlink()
    with pytest.raises(ig.InstagramError, match="instagram_mcp login"):
        ig.account_status()


def test_readable_login_file_is_refused(meta):
    client, calls, _ = meta
    os.chmod(client.secret, 0o644)
    with pytest.raises(ig.InstagramError, match="private"):
        ig.list_media()
    assert calls == []


def test_reel_waits_until_ready_then_publishes_once(meta):
    _, calls, _ = meta
    out = ig.publish("@LT_test", "reel", ["https://cdn.example/a.mp4"], caption="سلام")
    assert out == {"published": True, "media_id": "m1", "permalink": "https://www.instagram.com/p/x/"}
    posts = [(p, b) for m, p, b, _ in calls if m == "POST"]
    assert posts == [
        ("/77/media", {"media_type": "REELS", "video_url": "https://cdn.example/a.mp4", "caption": "سلام",
                       "share_to_feed": True}),
        ("/77/media_publish", {"creation_id": "c1"}),
    ]
    assert [p for _, p, _, _ in calls].index("/77/media_publish") > [p for _, p, _, _ in calls].index("/c1")


def test_carousel_mixes_pictures_and_video(meta):
    _, calls, state = meta
    state["status"] = ["FINISHED"]
    ig.publish("lt_test", "carousel", ["https://cdn.example/a.jpg", "https://cdn.example/b.mp4?x=1"], caption="c")
    posts = [b for m, p, b, _ in calls if m == "POST" and p == "/77/media"]
    assert posts[0] == {"image_url": "https://cdn.example/a.jpg", "is_carousel_item": True}
    assert posts[1] == {"video_url": "https://cdn.example/b.mp4?x=1", "is_carousel_item": True, "media_type": "VIDEO"}
    assert posts[2] == {"media_type": "CAROUSEL", "children": "c1,c2", "caption": "c"}


def test_failed_media_is_not_published(meta):
    _, calls, state = meta
    state["status"] = ["ERROR"]
    with pytest.raises(ig.InstagramError, match="nothing was published"):
        ig.publish("lt_test", "image", ["https://cdn.example/a.jpg"])
    assert not any(p == "/77/media_publish" for _, p, _, _ in calls)


@pytest.mark.parametrize("act", [
    lambda: ig.publish("someone_else", "image", ["https://cdn.example/a.jpg"]),
    lambda: ig.finish_publish("someone_else", "c1"),
    lambda: ig.reply_to_comment("someone_else", "9", "hi"),
    lambda: ig.hide_comment("someone_else", "9"),
    lambda: ig.delete_comment("someone_else", "9"),
    lambda: ig.send_message("someone_else", "5", "hi"),
])
def test_wrong_account_changes_nothing(meta, act):
    _, calls, _ = meta
    with pytest.raises(ig.InstagramError, match="nothing was changed"):
        act()
    assert calls == []


def test_local_file_is_refused_before_any_call(meta):
    _, calls, _ = meta
    with pytest.raises(ig.InstagramError, match="public https link"):
        ig.publish("lt_test", "image", ["/tmp/a.jpg"])
    assert calls == []


def test_week_old_login_renews_itself_and_errors_hide_the_token(meta):
    client, calls, state = meta
    cred = client.load()
    client.save({**cred, "renewed_at": int(time.time()) - 8 * ig.DAY})
    ig.list_media()
    assert client.load()["access_token"] == "renewed"
    assert calls[-1][3] == "Bearer renewed"
    state["fail"] = "bad renewed value"
    with pytest.raises(ig.InstagramError) as err:
        ig.list_media()
    assert "renewed" not in str(err.value) and "HTTP 400" in str(err.value)


def test_message_reaches_the_named_person(meta):
    _, calls, _ = meta
    ig.send_message("lt_test", "555", "hello")
    assert calls[-1][:3] == ("POST", "/77/messages", {"recipient": {"id": "555"}, "message": {"text": "hello"}})


def test_agent_is_told_the_real_reason(meta):
    client, _, _ = meta
    client.secret.unlink()
    with pytest.raises(ToolError, match="not signed in"):
        asyncio.run(ig.mcp.call_tool("account_status", {}))


PAGE = {"id": "900", "access_token": "pagetok", "instagram_business_account": {"id": "88", "username": "lt_test"}}
OTHER = {"id": "901", "access_token": "p2", "instagram_business_account": {"id": "89", "username": "someone"}}


def test_facebook_token_uses_facebook_and_the_page_only_for_messages(meta):
    client, calls, state = meta
    state["fb"] = {"/fb/me/accounts": {"data": [OTHER, PAGE]}, "/fb/debug_token": {"data": {"expires_at": 0}},
                   "/fb/88/media": {"data": []}, "/fb/88": {"id": "88", "username": "lt_test"}}
    client.login("EAAtok", "@LT_test")
    assert ig.account_status()["sign_in_ends_in_days"] == "no end date given by Meta"
    calls.clear()
    ig.list_media()
    ig.list_conversations()
    ig.send_message("lt_test", "5", "hi")
    assert [(m, p, a) for m, p, _, a in calls] == [
        ("GET", "/fb/88/media", "Bearer EAAtok"),
        ("GET", "/fb/900/conversations", "Bearer pagetok"),
        ("POST", "/fb/900/messages", "Bearer pagetok"),
    ]


def test_facebook_token_is_never_renewed_through_instagram(meta):
    client, calls, state = meta
    state["fb"] = {"/fb/me/accounts": {"data": [PAGE]}}
    client.login("EAAtok")
    cred = client.load()
    cred["renewed_at"] -= 30 * ig.DAY
    client.save(cred)
    calls.clear()
    ig.list_media()
    assert [p for _, p, _, _ in calls] == ["/fb/88/media"]


def test_facebook_token_without_page_access_still_reads_the_account(meta):
    client, _, state = meta
    denied = {"error": {"message": "no"}}
    state["fb"] = {"/fb/me/accounts": denied, "/fb/me": denied, "/fb/88": {"id": "88", "username": "lt_test"}}
    client.login("EAAtok", "lt_test", "88")
    ig.list_media()
    with pytest.raises(ig.InstagramError, match="direct messages"):
        ig.list_conversations()


def test_facebook_token_for_several_accounts_needs_a_name(meta):
    client, _, state = meta
    state["fb"] = {"/fb/me/accounts": {"data": [OTHER, PAGE]}}
    with pytest.raises(ig.InstagramError, match="lt_test, someone"):
        client.login("EAAtok")


def test_piped_tokens_keep_the_one_for_the_named_account(meta, monkeypatch, capsys):
    import io
    client, _, state = meta
    client.secret.unlink()
    state["fb"] = {"/fb/me/accounts": {"data": [PAGE]}}
    monkeypatch.setattr("sys.stdin", io.StringIO("wrongkind\nEAAtok\n"))
    assert ig.main(["login", "someone"]) == 1
    assert not client.secret.exists()
    monkeypatch.setattr("sys.stdin", io.StringIO("EAAtok\n"))
    assert ig.main(["login", "lt_test"]) == 0
    assert client.load()["access_token"] == "EAAtok"
    out = capsys.readouterr()
    assert "EAAtok" not in out.out + out.err


def test_piping_nothing_changes_nothing(meta, monkeypatch, capsys):
    import io
    client, _, _ = meta
    before = client.load()
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    assert ig.main(["login", "lt_test"]) == 1
    assert client.load() == before
