import json
import os
import pathlib

import pytest

from driver.experiment import advance, setup as reset_service
from service.core import Service

TEXT = "The old man walked slowly along the quiet road toward the village."
ROOT = pathlib.Path(__file__).resolve().parent.parent


@pytest.fixture
def env(tmp_path, monkeypatch):
    """A throwaway service with a demo key and config, in its own folder."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "key.bin").write_bytes(bytes(32))
    (tmp_path / "config.json").write_text(json.dumps({"threshold": 0.70}))
    state = str(tmp_path / "state")

    def make(config="B"):
        _, tokens = reset_service(config, simulated_clock=True, state_dir=state)
        return Service(state_dir=state), tokens, state
    return make


def test_invalid_token_rejected(env):
    svc, tok, _ = env()
    assert svc.handle("wrong", "detect", TEXT)["error"] == "invalid credentials"
    assert svc.handle("", "detect", TEXT)["error"] == "invalid credentials"


def test_roles(env):
    svc, tok, _ = env()
    assert svc.handle(tok["alice"], "view_logs")["status"] == "error"
    assert svc.handle(tok["audrey"], "view_logs")["status"] == "ok"


def test_logs_have_no_text_or_scores(env):
    svc, tok, _ = env("A")
    svc.handle(tok["alice"], "detect", TEXT)
    logs = svc.handle(tok["audrey"], "view_logs")["logs"]
    assert "village" not in json.dumps(logs)
    assert all("score" not in entry and "text" not in entry for entry in logs)


def test_response_modes(env):
    svc, tok, _ = env("A")
    r = svc.handle(tok["alice"], "detect", TEXT)
    assert "score" in r and "flagged" in r
    svc, tok, _ = env("C")
    r = svc.handle(tok["alice"], "detect", TEXT)
    assert set(r) == {"status", "flagged"}


def test_rate_limit_survives_restart_and_window(env):
    svc, tok, state = env("B")
    for _ in range(20):
        assert svc.handle(tok["alice"], "detect", TEXT)["status"] == "ok"
    assert svc.handle(tok["alice"], "detect", TEXT)["error"] == "rate limit exceeded"
    restarted = Service(state_dir=state)
    assert restarted.handle(tok["alice"], "detect", TEXT)["error"] == "rate limit exceeded"
    assert restarted.handle(tok["attacker"], "detect", TEXT)["status"] == "ok"   # own allowance
    advance(60, state_dir=state)
    assert restarted.handle(tok["alice"], "detect", TEXT)["status"] == "ok"


def test_rate_limit_disabled_in_config_a(env):
    svc, tok, _ = env("A")
    assert all(svc.handle(tok["alice"], "detect", TEXT)["status"] == "ok" for _ in range(30))


def test_empty_and_too_long_input(env):
    svc, tok, _ = env("A")
    assert svc.handle(tok["alice"], "detect", "!!!")["error"] == "input contains no words"
    assert "longer than" in svc.handle(tok["alice"], "detect", "word " * 1001)["error"]


def test_repeated_word_reveals_color_in_binary_mode(env):
    """The disclosure Attack 3 relies on: one repeated word scores 0 or 1."""
    svc, tok, _ = env("C")
    r = svc.handle(tok["alice"], "detect", "garden " * 50)
    assert set(r) == {"status", "flagged"}


def test_attack_code_respects_boundary():
    """Query-access attack code may only use service.client (simulated security boundary)."""
    forbidden = ["detector", "key.bin", "word_color", "service.core", "driver", "_Service__key",
                 "hidden_score"]
    attacks = ROOT / "attacks"
    for path in attacks.glob("*.py") if attacks.exists() else []:
        if path.name.startswith("key_") or path.name == "__init__.py":
            continue                       # key-access attacks (Attack 2) may use the key
        src = path.read_text(encoding="utf-8")
        for word in forbidden:
            assert word not in src, f"{path.name} uses forbidden '{word}'"
