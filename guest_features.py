"""Guest submissions and scoped event search for the operator host."""
from contextlib import closing
from datetime import datetime
from io import BytesIO
import json
import sqlite3


def preferences(store, update=None):
    image_data=None
    if update and update.get("cover"):
        from base64 import b64decode
        from PIL import Image, ImageOps
        import hashlib
        raw=b64decode(update["cover"],validate=True)
        if len(raw)>8*1024*1024:raise ValueError("Choose a JPG or PNG under 8 MB.")
        try:
            with Image.open(BytesIO(raw)) as image:
                if image.format not in {"JPEG","PNG"} or image.width*image.height>32_000_000:
                    raise ValueError("Choose a JPG or PNG under 32 megapixels.")
                image=ImageOps.exif_transpose(image).convert("RGB")
                image.thumbnail((1920,1920))
                output=BytesIO();image.save(output,"JPEG",quality=88)
                image_data=output.getvalue()
        except (Image.DecompressionBombError,OSError) as exc:
            raise ValueError("Could not open the cover image.") from exc
    with closing(store.connect()) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS guest_preferences(id INTEGER PRIMARY KEY, data TEXT NOT NULL)")
        row = db.execute("SELECT data FROM guest_preferences WHERE id=1").fetchone()
        values = json.loads(row[0]) if row else {}
        if update is not None:
            for key, limit in (("heading",80),("eyebrow",64),("caption",100),("group",80)):
                value=update.get(key,"")
                if not isinstance(value,str) or len(value)>limit:
                    raise ValueError("Banner or group text is too long.")
                values[key]=value.strip()
            if image_data is not None or update.get("reset_cover"):
                db.execute("CREATE TABLE IF NOT EXISTS guest_cover(id INTEGER PRIMARY KEY,image BLOB NOT NULL)")
                db.execute("DELETE FROM guest_cover")
                db.execute("UPDATE event_settings SET hero='default' WHERE id=1")
                values.pop("cover_version",None)
                if image_data is not None:
                    db.execute("INSERT INTO guest_cover VALUES(1,?)",(image_data,))
                    values["cover_version"]=hashlib.sha256(image_data).hexdigest()[:16]
            db.execute("INSERT OR REPLACE INTO guest_preferences VALUES(1,?)",(json.dumps(values),))
        return values

def cover(store):
    with closing(store.connect()) as db:
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='guest_cover'").fetchone():
            row=db.execute("SELECT image FROM guest_cover WHERE id=1").fetchone()
            if row:return row[0]
    return None

def submit(server, raw):
    from PIL import Image, ImageOps
    if not 0<len(raw)<=4_000_000:raise ValueError("Choose a photo under 4 MB.")
    try:
        opened = Image.open(BytesIO(raw))
    except Image.DecompressionBombError as exc:
        raise ValueError("Choose a smaller image.") from exc
    with opened as image:
        if image.format not in {"JPEG","PNG","WEBP"} or image.width*image.height>24000000:
            raise ValueError("Choose a JPG, PNG or WebP under 24 megapixels.")
        rgb=ImageOps.exif_transpose(image).convert("RGB")
        variants={}
        for name,size in (("original",4096),("preview",1440),("thumb",480)):
            rgb.thumbnail((size,size));buf=BytesIO();rgb.save(buf,"JPEG",quality=90);variants[name]=buf.getvalue()
    code,duplicate=server.photos.import_photo(variants,"pagi","pentas",datetime.now().strftime("%Y-%m-%dT%H:%M"),"GUEST",True,photographer="Guest submission")
    return {"code":code,"duplicate":duplicate}

def search(server, raw, public=False, only=""):
    if not server.ai:raise ValueError("Face search is unavailable on this host.")
    vector=server.ai.selfie_vector(raw)
    targets = [(getattr(server, "event_name", "Event"), server)]
    if hasattr(server, "search_events"):
        targets = server.search_events()
    results=[]; offline=[];pending=0;local=[];total=0
    for name,peer in targets:
        if only and name!=only:continue
        total+=1
        if peer is None or not peer.ai or (public and not getattr(peer,"gateway_online",False)):
            offline.append(name);continue
        try:
            found=peer.ai.matches(vector);pending+=found["pending"]
            if peer is server:local=found["ids"]
            base = peer.public_url.rstrip("/") if public else peer.origin
            for number in found["ids"]:
                results.append({"event":name,"number":number,"url":f"{base}/media/{number}/preview.jpg","download":f"{base}/media/{number}/original.jpg"})
        except (OSError,sqlite3.Error):offline.append(name)
    return dict(ids=local,pending=pending,matches=results,offline=offline,total=total)
