"""Archive an event's received originals before deleting its dedicated directory."""
from contextlib import closing
from datetime import datetime
from hashlib import file_digest
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile
import os
import re
import shutil
import sqlite3

def archive_and_delete(folder):
    root = Path(folder).absolute()
    if root != root.resolve() or root == Path(root.anchor) or root in (Path.home(), Path.cwd()):
        raise ValueError("Select a dedicated event folder.")
    if not root.is_dir() or any(p.is_symlink() or getattr(os.path,"isjunction",lambda _:False)(p) for p in [root, *root.parents]):
        raise ValueError("The linked event folder is missing or redirected.")
    allowed = {"photos", "gallery.sqlite", "gallery.sqlite-wal", "gallery.sqlite-shm"}
    entries = list(root.iterdir())
    if any(p.name not in allowed for p in entries) or (entries and not (root/"gallery.sqlite").is_file()):
        raise ValueError("This folder contains other files. Move them out before deleting the event.")
    for path in root.rglob("*"):
        if path.is_symlink() or getattr(os.path,"isjunction",lambda _:False)(path):
            raise ValueError("The event contains a linked path. Deletion stopped.")
    token = uuid4().hex[:12]
    backup = root.parent / (root.name+"-originals-"+datetime.now().strftime("%Y%m%d-%H%M%S")+"-"+token+".zip")
    holding = root.with_name(".qr-delete-"+token)
    root.rename(holding)
    try:
        with ZipFile(backup,"x") as archive:
            indexed = set()
            dbpath = holding/"gallery.sqlite"
            if dbpath.exists():
                with closing(sqlite3.connect(dbpath)) as db:
                    columns={row[1] for row in db.execute("PRAGMA table_info(photos)")}
                    origin="source" if "source" in columns else "CASE WHEN photographer='Guest submission' THEN 'guest' WHEN photographer!='' THEN 'photographer' ELSE 'operator' END"
                    for digest,prefix,seq,credit,channel in db.execute("SELECT digest,prefix,sequence,photographer,"+origin+" FROM photos"):
                        if not re.fullmatch("[a-f0-9]{64}",digest) or not re.fullmatch("[A-Z][A-Z0-9]{0,11}",prefix):
                            raise ValueError("Invalid photo record. Deletion stopped.")
                        source = holding/"photos"/digest/"original.jpg"
                        with source.open("rb") as stream:
                            if file_digest(stream,"sha256").hexdigest()!=digest:
                                raise ValueError("An original is damaged. Deletion stopped.")
                        safe = re.sub(r"[^\w -]","_",credit or "").strip()[:48]
                        group = "Guests" if channel=="guest" else ("Photographers/"+(safe or "Unnamed") if channel=="photographer" else "Operator")
                        archive.write(source,f"{group}/{prefix}-{seq:05d}.jpg")
                        indexed.add(source)
            for extra in (holding/"photos").rglob("*"):
                if extra.is_file() and extra not in indexed and not (extra.name in {"thumb.jpg","preview.jpg"} and extra.with_name("original.jpg") in indexed):
                    archive.write(extra,"Additional/"+extra.relative_to(holding).as_posix())
        with ZipFile(backup) as archive:
            if archive.testzip():raise ValueError("ZIP verification failed.")
    except Exception:
        if not root.exists():holding.rename(root)
        backup.unlink(missing_ok=True)
        raise
    try:
        shutil.rmtree(holding)
    except OSError as exc:
        raise OSError(f"Originals backed up to {backup}. Folder cleanup incomplete at {holding}.") from exc
    return backup
