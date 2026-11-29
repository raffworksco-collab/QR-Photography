"""Event-scoped LAN upload for paired photographer phones."""
from contextlib import closing
from datetime import datetime
from io import BytesIO
import json
import re
import secrets
import sqlite3
from urllib.parse import unquote, urlencode

from photo_store import PREFIX_PATTERN, SESSIONS, ZONES

LIMIT = 40 * 1024 * 1024


def pair(handler):
    server = handler.server
    if (not handler.local_operator() or handler.headers.get("Origin") != server.origin
            or handler.headers.get("X-QR-Upload") != "1"):
        return handler.reject_upload("Pair from the operator laptop.",403)
    try:
        length = int(handler.headers.get("Content-Length", "0"))
        if not 0 < length <= 2048:
            raise ValueError()
        data = json.loads(handler.rfile.read(length))
        prefix = data["prefix"].strip().upper()
        session, zone = data["session"], data["zone"]
        if not re.fullmatch(PREFIX_PATTERN, prefix) or session not in SESSIONS or zone not in server.photos.zone_options():
            raise ValueError()
        with closing(server.photos.connect()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS photographer(id INTEGER PRIMARY KEY,event TEXT,token TEXT,prefix TEXT,session TEXT,zone TEXT)")
            db.execute("BEGIN IMMEDIATE")
            db.execute("INSERT OR IGNORE INTO photographer VALUES(1,?,?,?,?,?)",
                       (secrets.token_hex(16), secrets.token_hex(32), prefix, session, zone))
            db.execute("UPDATE photographer SET prefix=?,session=?,zone=? WHERE id=1", (prefix,session,zone))
            event, token = db.execute("SELECT event,token FROM photographer WHERE id=1").fetchone()
        from start_local import qr_svg
        url = f"{server.origin}/photographer.html?{urlencode(dict(prefix=prefix, name=getattr(server, 'event_name', '')))}#{event}/{token}"
        if handler.headers.get("Accept") == "application/json":
            return handler.send_json({"url":url})
        return handler.send_data(qr_svg(url), "image/svg+xml")
    except (KeyError, AttributeError, TypeError, ValueError):
        return handler.send_json({"error":"Check the photo prefix, session and zone."},400)


def receive(handler):
    try:
        with closing(handler.server.photos.connect()) as db:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='photographer'").fetchone():
                return handler.reject_upload("Reconnect to this event.",403)
            event, token, prefix, session, zone = db.execute(
                "SELECT event,token,prefix,session,zone FROM photographer WHERE id=1").fetchone()
        if (handler.headers.get("X-QR-Event") != event or not secrets.compare_digest(
                handler.headers.get("Authorization","").encode(), ("Bearer "+token).encode())):
            return handler.reject_upload("Reconnect to this event.",403)
        credit = handler.headers.get("X-QR-Photographer", "")
        credit = " ".join(unquote(credit).split())
        if len(credit) > 48 or any(ord(char) < 32 for char in credit):
            return handler.reject_upload("Invalid photographer name.", 400)
        length = int(handler.headers.get("Content-Length","0"))
        if not 0 < length <= LIMIT:
            return handler.send_json({"error":"Had 40 MiB setiap JPG."},413)
        if handler.headers.get("Content-Type") != "image/jpeg":
            return handler.send_json({"error":"JPG diperlukan."},415)
        slots = handler.server.photographer_slot
        if not slots.acquire(blocking=False):
            return handler.send_json({"error":"Penerima sibuk."},429)
        try:
            from PIL import Image, ImageOps
            handler.connection.settimeout(30)
            original = handler.rfile.read(length)
            if len(original) != length:
                raise ValueError("Incomplete transfer.")
            try:
                with Image.open(BytesIO(original)) as photo:
                    if photo.format != "JPEG" or photo.width * photo.height > 60_000_000:
                        raise ValueError("Unsupported JPG.")
                    photo.draft("RGB",(1440,1440))
                    image = ImageOps.exif_transpose(photo).convert("RGB")
            except (OSError, Image.DecompressionBombError) as exc:
                raise ValueError("JPG is damaged or too large.") from exc
            variants = {"original":original}
            for name, size, quality in (("preview",1440,84),("thumb",480,76)):
                image.thumbnail((size,size))
                buf = BytesIO()
                image.save(buf,"JPEG",quality=quality)
                variants[name] = buf.getvalue()
            code, duplicate = handler.server.photos.import_photo(
                variants,session,zone,datetime.now().strftime("%Y-%m-%dT%H:%M"),prefix,hold=None,photographer=credit,source="photographer")
        finally:
            slots.release()
        return handler.send_json({"event":event,"code":code,"duplicate":duplicate},200 if duplicate else 201)
    except ValueError as exc:
        return handler.send_json({"error":str(exc)},400)
    except (sqlite3.Error, OSError):
        return handler.send_json({"error":"Gagal menyimpan JPG pada laptop."},503)
