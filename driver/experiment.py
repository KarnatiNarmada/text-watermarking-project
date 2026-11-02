"""Experiment driver for Milestone 2. Sets up and resets the service; attack code must not use it.

    python -m driver.experiment setup --config A      # reset state, new accounts, configuration A
    python -m driver.experiment setup --config C --simulated-clock
    python -m driver.experiment advance --seconds 60  # move the simulated clock forward
    python -m driver.experiment show                  # print current settings

Configurations (Section 5.2, Attack 3):
    A: score response, rate limit disabled
    B: score response, rate limit enabled
    C: decision-only response, same allowance as B

Accounts (demo credentials) are recreated on every setup with fresh random tokens, written to
service/state/tokens.json (never committed). Tokens are shown to the team; only hashes are stored
in accounts.json.

hidden_score() lets the driver record a passage's true score for analysis even when the attacker
only sees yes/no. It loads the key, so it must never be called from attack code.
"""
import argparse
import json
import os
import secrets
import shutil

from service.core import DEFAULT_SETTINGS, STATE_DIR, token_hash, write_json, read_json

CONFIGS = {
    "A": {"response_mode": "score", "rate_limit_enabled": False},
    "B": {"response_mode": "score", "rate_limit_enabled": True},
    "C": {"response_mode": "binary", "rate_limit_enabled": True},
}

DEMO_ACCOUNTS = {
    "alice": "submitter",       # ordinary user
    "attacker": "submitter",    # account used by query-access attack code
    "attacker2": "submitter",   # second account, to study how extra accounts add allowance
    "audrey": "auditor",        # may also view query metadata
}


def setup(config, simulated_clock=False, state_dir=STATE_DIR):
    """Reset all service state (counters, logs, clock, accounts) and apply a configuration."""
    if os.path.isdir(state_dir):
        shutil.rmtree(state_dir)
    os.makedirs(state_dir)
    settings = {**DEFAULT_SETTINGS, **CONFIGS[config], "simulated_clock": simulated_clock,
                "configuration": config}
    write_json(os.path.join(state_dir, "settings.json"), settings)
    if simulated_clock:
        write_json(os.path.join(state_dir, "clock.json"), {"now": 1_800_000_000.0})
    tokens, accounts = {}, {}
    for name, role in DEMO_ACCOUNTS.items():
        tok = secrets.token_urlsafe(24)
        tokens[name] = tok
        accounts[name] = {"role": role, "token_sha256": token_hash(tok)}
    write_json(os.path.join(state_dir, "accounts.json"), accounts)
    write_json(os.path.join(state_dir, "tokens.json"), tokens)
    return settings, tokens


def advance(seconds, state_dir=STATE_DIR):
    path = os.path.join(state_dir, "clock.json")
    clock = read_json(path, None)
    if clock is None:
        raise SystemExit("Simulated clock is off. Run setup with --simulated-clock.")
    clock["now"] += seconds
    write_json(path, clock)
    return clock["now"]


def hidden_score(text, key_path="key.bin"):
    """True score for analysis only (driver side). Never call this from attack code."""
    from detector.scoring import load_key, score
    return score(text, load_key(key_path), 0.5)["green_fraction"]


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("setup")
    s.add_argument("--config", choices=list(CONFIGS), required=True)
    s.add_argument("--simulated-clock", action="store_true")
    a = sub.add_parser("advance")
    a.add_argument("--seconds", type=float, required=True)
    sub.add_parser("show")
    args = ap.parse_args()

    if args.cmd == "setup":
        settings, tokens = setup(args.config, args.simulated_clock)
        print(json.dumps(settings, indent=2))
        print(f"Tokens written to {os.path.join(STATE_DIR, 'tokens.json')}")
    elif args.cmd == "advance":
        print("Simulated time is now", advance(args.seconds))
    else:
        print(json.dumps(read_json(os.path.join(STATE_DIR, "settings.json"), {}), indent=2))


if __name__ == "__main__":
    main()
