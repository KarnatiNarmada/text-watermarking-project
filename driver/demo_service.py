"""Demonstrate the service controls required in Section 5.1 (output goes in the report).

    python -m driver.demo_service

Uses a separate temporary state folder, so it does not touch the team's service state.
Shows: invalid credentials rejected, role denial, auditor log access without text,
binary mode hiding scores (response and logs), rate limit enforced, enforced again after a
client restart, released after the window passes, and how extra accounts add allowance.
"""
import json
import os
import tempfile

from driver.experiment import advance, setup
from service.core import Service

TEXT = "The old man walked slowly along the quiet road toward the village."


def show(label, ok):
    print(f"[{'PASS' if ok else 'FAIL'}] {label}")
    return ok


def main():
    state = tempfile.mkdtemp(prefix="wm_demo_")
    results = []

    # Configuration B with a simulated clock, so the time window can be controlled.
    _, tok = setup("B", simulated_clock=True, state_dir=state)
    svc = Service(state_dir=state)

    r = svc.handle("not-a-real-token", "detect", TEXT)
    results.append(show("invalid credentials rejected -> " + json.dumps(r),
                        r == {"status": "error", "error": "invalid credentials"}))

    r = svc.handle(tok["alice"], "view_logs")
    results.append(show("submitter denied view_logs -> " + r.get("error", ""), r["status"] == "error"))

    r = svc.handle(tok["alice"], "detect", TEXT)
    results.append(show("submitter detect in score mode -> " + json.dumps(r),
                        r["status"] == "ok" and "score" in r))

    r = svc.handle(tok["audrey"], "view_logs")
    logs_text = json.dumps(r.get("logs", []))
    results.append(show("auditor can view logs; logs contain no document text",
                        r["status"] == "ok" and "village" not in logs_text))

    # Rate limit: alice has used 1 request; allow 19 more, the 21st is refused.
    outcomes = [svc.handle(tok["alice"], "detect", TEXT)["status"] for _ in range(19)]
    r = svc.handle(tok["alice"], "detect", TEXT)
    results.append(show(f"rate limit: 20 requests allowed, 21st -> {r.get('error')} "
                        f"(retry after {r.get('retry_after')} s)",
                        all(o == "ok" for o in outcomes) and r.get("error") == "rate limit exceeded"))

    restarted = Service(state_dir=state)                     # new client/service instance
    r = restarted.handle(tok["alice"], "detect", TEXT)
    results.append(show("after restart, the limit still applies -> " + str(r.get("error")),
                        r.get("error") == "rate limit exceeded"))

    r = restarted.handle(tok["attacker2"], "detect", TEXT)
    results.append(show("a second account has its own allowance (k accounts = k x 20/min)",
                        r["status"] == "ok"))

    advance(60, state_dir=state)
    r = restarted.handle(tok["alice"], "detect", TEXT)
    results.append(show("after the 60 s window passes, requests are allowed again",
                        r["status"] == "ok"))

    # Binary mode: decision only, and no score anywhere in the logs.
    settings_path = os.path.join(state, "settings.json")
    with open(settings_path) as f:
        settings = json.load(f)
    settings["response_mode"] = "binary"
    with open(settings_path, "w") as f:
        json.dump(settings, f)
    r = restarted.handle(tok["attacker"], "detect", TEXT)
    logs = restarted.handle(tok["audrey"], "view_logs")["logs"]
    results.append(show("binary mode returns only the decision -> " + json.dumps(r),
                        set(r) == {"status", "flagged"}))
    results.append(show("logs never contain scores", all("score" not in e for e in logs)))

    print(f"\n{sum(results)}/{len(results)} checks passed. Demo state folder: {state}")


if __name__ == "__main__":
    main()
