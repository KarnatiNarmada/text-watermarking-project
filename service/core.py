"""Local detection service (Milestone 2, Section 5.1).

Wraps the Milestone 1 detector behind an access-controlled interface:
- Authentication: random access tokens; only their SHA-256 hashes are stored.
- Authorization: roles decide which actions an account may perform.
- Logging: account, time, action, outcome, rate-limit status. Never document text or scores.
- Rate limiting: per-account requests per time window, stored on disk, so limits survive
  client and service restarts.
- Response modes: "score" (green fraction + decision) or "binary" (decision only).

All service state lives in one folder (default service/state/, never committed).
Attack code must not import this module; it talks to the service only through service.client.
"""
import hashlib
import hmac
import json
import os
import time
from datetime import datetime, timezone

from detector.scoring import load_key, score

STATE_DIR = os.environ.get("WM_SERVICE_STATE", os.path.join("service", "state"))

ROLES = {
    "submitter": {"detect"},
    "auditor": {"detect", "view_logs"},
}

DEFAULT_SETTINGS = {
    "response_mode": "score",      # "score" or "binary"
    "score_digits": 3,             # digits of the score returned in score mode
    "rate_limit_enabled": True,
    "requests_per_window": 20,     # allowance per account ...
    "window_seconds": 60,          # ... per 60 seconds
    "max_words": 1000,             # longer inputs are rejected
    "simulated_clock": False,      # True: time comes from clock.json (set by the driver)
}


def read_json(path, default):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_json(path, data):
    """Write atomically, so a crash never leaves a half-written state file."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


def token_hash(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class Service:
    def __init__(self, state_dir=STATE_DIR, key_path="key.bin", config_path="config.json"):
        self.dir = state_dir
        os.makedirs(self.dir, exist_ok=True)
        self.__key = load_key(key_path)                  # private to the service
        with open(config_path, encoding="utf-8") as f:
            self.threshold = json.load(f)["threshold"]

    # ---------- state files ----------
    def _file(self, name):
        return os.path.join(self.dir, name)

    def settings(self):
        return {**DEFAULT_SETTINGS, **read_json(self._file("settings.json"), {})}

    def now(self):
        if self.settings()["simulated_clock"]:
            return read_json(self._file("clock.json"), {"now": 0.0})["now"]
        return time.time()

    def _log(self, entry):
        with open(self._file("log.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")

    # ---------- checks ----------
    def _authenticate(self, token):
        """Return (account, role) or None. Compares hashes in constant time."""
        if not token:
            return None
        h = token_hash(token)
        for name, acc in read_json(self._file("accounts.json"), {}).items():
            if hmac.compare_digest(acc["token_sha256"], h):
                return name, acc["role"]
        return None

    def _rate_limit(self, account, now, s):
        """Record this request if allowed. Returns (status, retry_after_seconds)."""
        if not s["rate_limit_enabled"]:
            return "disabled", 0
        path = self._file("rate_limits.json")
        windows = read_json(path, {})
        recent = [t for t in windows.get(account, []) if now - t < s["window_seconds"]]
        if len(recent) >= s["requests_per_window"]:
            windows[account] = recent
            write_json(path, windows)
            return "limited", round(s["window_seconds"] - (now - min(recent)), 1)
        recent.append(now)
        windows[account] = recent
        write_json(path, windows)
        return "allowed", 0

    # ---------- the one entry point ----------
    def handle(self, token, action, text=None):
        s = self.settings()
        now = self.now()
        entry = {"time": datetime.fromtimestamp(now, timezone.utc).isoformat(timespec="seconds"),
                 "account": None, "role": None, "action": action,
                 "outcome": None, "rate_limit": None, "response_mode": s["response_mode"]}

        who = self._authenticate(token)
        if who is None:
            entry.update(outcome="rejected: invalid credentials", rate_limit="not checked")
            self._log(entry)
            return {"status": "error", "error": "invalid credentials"}
        account, role = who
        entry.update(account=account, role=role)

        if action not in ROLES.get(role, set()):
            entry.update(outcome="rejected: not permitted for role", rate_limit="not checked")
            self._log(entry)
            return {"status": "error", "error": f"role '{role}' may not perform '{action}'"}

        status, retry_after = self._rate_limit(account, now, s)
        entry["rate_limit"] = status
        if status == "limited":
            entry["outcome"] = "rejected: rate limit"
            self._log(entry)
            return {"status": "error", "error": "rate limit exceeded", "retry_after": retry_after}

        if action == "view_logs":
            entry["outcome"] = "logs shown"
            self._log(entry)
            with open(self._file("log.jsonl"), encoding="utf-8") as f:
                return {"status": "ok", "logs": [json.loads(line) for line in f]}

        # action == "detect"
        try:
            result = score(text or "", self.__key, self.threshold)
        except ValueError:
            entry["outcome"] = "rejected: no words"
            self._log(entry)
            return {"status": "error", "error": "input contains no words"}
        if result["total_words"] > s["max_words"]:
            entry["outcome"] = "rejected: too long"
            self._log(entry)
            return {"status": "error", "error": f"input longer than {s['max_words']} words"}

        entry["outcome"] = "flagged" if result["flagged"] else "not flagged"
        self._log(entry)                                   # no text, no score
        response = {"status": "ok", "flagged": result["flagged"]}
        if s["response_mode"] == "score":
            response["score"] = round(result["green_fraction"], s["score_digits"])
        return response
