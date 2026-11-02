"""Client interface to the detection service. This is the ONLY module attack code may use.

From Python:
    from service.client import detect, view_logs
    detect(token, "some text")   ->  {"status": "ok", "flagged": False, "score": 0.512}
                                     (no "score" in binary mode)
    view_logs(token)             ->  {"status": "ok", "logs": [...]}   (auditors only)

From the command line (each call is a fresh client process):
    python -m service.client detect --token TOKEN --text "some text"
    python -m service.client detect --token TOKEN --file data/passages/wm010.txt
    python -m service.client logs --token TOKEN
"""
import argparse
import json


def _call(token, action, text=None):
    # Imported here so attack code never holds a reference to the service object.
    from service.core import Service
    return Service().handle(token, action, text)


def detect(token, text):
    return _call(token, "detect", text)


def view_logs(token):
    return _call(token, "view_logs")


def main():
    ap = argparse.ArgumentParser(description="Detection service client")
    ap.add_argument("action", choices=["detect", "logs"])
    ap.add_argument("--token", required=True)
    ap.add_argument("--text")
    ap.add_argument("--file")
    args = ap.parse_args()
    if args.action == "logs":
        print(json.dumps(view_logs(args.token), indent=2))
        return
    text = args.text
    if args.file:
        with open(args.file, encoding="utf-8") as f:
            text = f.read()
    print(json.dumps(detect(args.token, text)))


if __name__ == "__main__":
    main()
