"""Local operator credentials and the selected event survive desktop restarts."""
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import URLError
import os
import sqlite3

# Fingerprint of the existing operator-owned event, never its host credential.
GATEWAY = "https://qrp-raffworks.onrender.com"

OWNER_FINGERPRINT = '3b5119908fa72b1c929dece3b1a807b857297ead6553c0d1a24de6347463d7b6'


def is_owner(secret):
    event = sha256(secret.encode()).hexdigest()
    return sha256(event.encode()).hexdigest() == OWNER_FINGERPRINT


def settings():
    folder = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "QRPhotography"
    folder.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(folder / "operator.sqlite")
    db.execute("CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY,v TEXT NOT NULL)")
    return db


def setup_owner(secret):
    if is_owner(secret):
        with closing(settings()) as db, db:
            db.execute("INSERT OR REPLACE INTO settings VALUES('owner',?)",(secret,))


def primary_headers(event):
    with closing(settings()) as db:
        prefs = dict(db.execute("SELECT k,v FROM settings"))
    if prefs.get("event")==event and prefs.get("owner"):
        return {"X-Primary-Owner":prefs["owner"]}
    return {}


def choose(server):
    if not getattr(server,"gateway_online",False):
        raise ValueError("Tunggu sehingga gateway tersambung.")
    event = server.public_url.rstrip("/").split("/")[-1]
    with closing(settings()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        owner = db.execute("SELECT v FROM settings WHERE k='owner'").fetchone()
        if not owner:
            raise ValueError("Buka folder galeri asal pilot sekali pada laptop ini untuk sahkan operator.")
        request = Request(server.public_url.split("/e/")[0]+"/primary/"+event,
                          method="POST", headers={"Authorization":"Bearer "+owner[0]})
        try:
            with urlopen(request,timeout=12) as response:
                if response.status != 204:
                    raise ValueError("Gateway belum mengesahkan event utama.")
        except URLError as exc:
            raise ValueError("Gagal memilih event utama. Semak sambungan gateway.") from exc
        db.execute("INSERT OR REPLACE INTO settings VALUES('event',?)",(event,))
