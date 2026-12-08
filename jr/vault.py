"""The applied list, stored encrypted (data/applied.enc) because this repo is public.
Key: env APPLIED_KEY (a Fernet key, kept as a GitHub Actions secret). Without a valid key nothing is read or written."""
import json, os
from pathlib import Path

from cryptography.fernet import Fernet

PATH = Path(__file__).parent.parent / "data/applied.enc"


def _fernet():
    return Fernet((os.getenv("APPLIED_KEY") or "").strip().encode())   # raises ValueError if missing or malformed


def load_applied(path=PATH):
    """The list, [] if there is no file yet. Raises if the key is missing/wrong or the file is damaged."""
    if not path.exists():
        _fernet()                                    # still insist on a key: never act as if the list were empty
        return []
    return json.loads(_fernet().decrypt(path.read_bytes()))


def save_applied(items, path=PATH):
    data = _fernet().encrypt(json.dumps(items, ensure_ascii=False).encode())
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)                                # atomic
