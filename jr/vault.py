"""The applied list, stored encrypted (data/applied.enc) because this repo is public.
Key: env APPLIED_KEY (a Fernet key, kept as a GitHub Actions secret). Without a valid key nothing is read or written."""
import base64, hashlib, json, os
from pathlib import Path

from cryptography.fernet import Fernet

PATH = Path(__file__).parent.parent / "data/applied.enc"
SYNC_PATH = Path(__file__).parent.parent / "data/applied.sync.enc"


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
    try:
        if path == PATH:                             # only the real list has a sync copy
            sync_copy(path)
    except Exception:
        pass                                         # the copy must never break marking a job applied


def sync_fernet(passphrase):
    """Second copy for the private application helper, under a passphrase she chose (secret SYNC_KEY in both repos).
    scrypt makes guessing the passphrase from the public file slow. The helper derives the same key."""
    raw = hashlib.scrypt(passphrase.strip().encode(), salt=b"daily-sync/applied/v1", n=2 ** 15, r=8, p=1, maxmem=64 * 1024 * 1024, dklen=32)
    return Fernet(base64.urlsafe_b64encode(raw))


def sync_copy(path=PATH, out=SYNC_PATH):
    """Keep data/applied.sync.enc equal to the applied list. No-op without both keys. Returns True when rewritten."""
    pw = (os.getenv("SYNC_KEY") or "").strip()
    if not pw or not (os.getenv("APPLIED_KEY") or "").strip():
        return False
    items = load_applied(path)
    f = sync_fernet(pw)
    if out.exists():
        try:
            if json.loads(f.decrypt(out.read_bytes())) == items:
                return False
        except Exception:
            pass                                     # passphrase changed or file damaged: rewrite
    tmp = out.with_suffix(".tmp")
    tmp.write_bytes(f.encrypt(json.dumps(items, ensure_ascii=False).encode()))
    tmp.replace(out)
    return True
