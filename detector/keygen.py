"""Generate the experiment key ONCE. Refuses to overwrite an existing key."""
import hashlib
import os
import secrets

PATH = "key.bin"

if os.path.exists(PATH):
    raise SystemExit("key.bin already exists. Do not regenerate the key.")

key = secrets.token_bytes(32)
with open(PATH, "wb") as f:
    f.write(key)

# Fingerprint lets teammates confirm they have the same key without revealing it.
print("Key saved to key.bin. Fingerprint:", hashlib.sha256(key).hexdigest()[:12])