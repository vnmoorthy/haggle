"""Checks what deploy.py would send to Agentverse, without sending it."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
import deploy  # noqa: E402


def test_full_deploy_wires_the_agents_together(monkeypatch, tmp_path):
    calls = []

    def fake_call(method, path="", base="", **body):
        calls.append((method, path, body))
        return {"address": "agent1q" + body["name"].split()[-1].lower()} if method == "POST" and not path and not base else {"running": True}

    addresses = tmp_path / "addresses.json"
    addresses.write_text(json.dumps({name: "" for name in deploy.AGENTS}))
    monkeypatch.setattr(deploy, "ADDRESS_FILE", addresses)
    monkeypatch.setattr(deploy, "call", fake_call)
    monkeypatch.setattr(deploy, "setting", lambda name: "secret-value" if name == "RUNWARE_API_KEY" else "")
    deploy.main("all")
    code = {path.split("/")[1]: json.loads(body["code"])[0]["value"] for _, path, body in calls if path.endswith("/code")}
    assert set(code) == {"agent1qseller", "agent1qbuyer", "agent1qdesk"}
    assert all('SELLER_ADDRESS = "agent1qseller"' in c and 'DESK_ADDRESS = "agent1qdesk"' in c for c in code.values())
    assert not any("secret-value" in c for c in code.values()), "keys never go into the code"
    assert [(b["address"], b["name"]) for _, _, b in calls if "secret" in b] == [("agent1qdesk", "RUNWARE_API_KEY")]
    calls.clear()
    deploy.main("all")
    assert not any(method == "POST" and "name" in body and "secret" not in body for method, _, body in calls), "a second deploy must not create more agents"
