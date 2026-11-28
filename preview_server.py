"""Loopback-only interactive gallery prototype. Demo data stays outside the static site."""
import io, json, os, secrets, sqlite3, sys, tempfile
from pathlib import Path
from contextlib import closing
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs
from PIL import Image, ImageOps
import numpy as np
from photo_ai import PhotoAI

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "design-preview"
EVENTS = ["UTHM Convocation", "Faculty Portraits", "Graduation Walk", "Family Reception"]
DB = Path(tempfile.gettempdir()) / "qrp-mockup-review-v1.sqlite"
stage = Path(os.environ["QRP_BUILD_STAGE"]) if os.environ.get("QRP_BUILD_STAGE") else None
ai = PhotoAI(None, (stage / "src" if stage else ROOT) / "models/face_recognition_sface_2021dec.onnx")
def photo(raw):
    with Image.open(io.BytesIO(raw)) as im:
        if im.format not in ("JPEG","PNG","WEBP") or im.width*im.height > 24000000:
            raise ValueError("Choose a JPG, PNG or WebP under 24 megapixels.")
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((1440,1440))
        buf=io.BytesIO(); im.save(buf,"JPEG",quality=86)
        return buf.getvalue()
def vectors(raw):
    return ai.analyze(ai.read(io.BytesIO(raw)))[0]
sample=photo((WEB/"gallery/sample-portrait.png").read_bytes())
with closing(sqlite3.connect(DB)) as db, db:
    db.execute("CREATE TABLE IF NOT EXISTS photos(id INTEGER PRIMARY KEY, event TEXT, state TEXT, image BLOB, faces BLOB)")
    if not db.execute("SELECT 1 FROM photos LIMIT 1").fetchone():
        v=np.asarray(vectors(sample),dtype="float32").tobytes()
        db.executemany("INSERT INTO photos(event,state,image,faces) VALUES(?,'sample',?,?)",[(e,sample,v) for e in EVENTS])
class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*args,**kwargs): super().__init__(*args,directory=str(WEB),**kwargs)
    def reply(self,data,code=200,mime="application/json"):
        if mime=="application/json": data=json.dumps(data).encode()
        self.send_response(code);self.send_header("Content-Type",mime);self.send_header("Cache-Control","no-store");self.send_header("Content-Length",str(len(data)));self.end_headers();self.wfile.write(data)
    def do_GET(self):
        path=urlsplit(self.path)
        if not path.path.startswith("/local/"): return super().do_GET()
        q=dict((k,v[0]) for k,v in parse_qs(path.query).items())
        with closing(sqlite3.connect(DB)) as db:
            if path.path=="/local/list":
                rows=db.execute("SELECT id,state FROM photos WHERE event=? AND state=? ORDER BY id DESC",(q.get("event"),"pending" if q.get("review")=="1" else "published"))
                return self.reply([dict(id=i,state=s) for i,s in rows])
            if path.path=="/local/sample":return self.reply(sample,mime="image/jpeg")
            if path.path=="/local/image":
                row=db.execute("SELECT image FROM photos WHERE id=? AND (state IN ('published','sample') OR (state='pending' AND ?='1'))",(q.get("id"),q.get("review"))).fetchone()
                if row:return self.reply(row[0],mime="image/jpeg")
            self.reply({"error":"Photo unavailable."},404)
    def do_POST(self):
        try:
            if self.headers.get("Origin") != "http://127.0.0.1:18746":return self.reply({"error":"Open the local demo to continue."},403)
            u=urlsplit(self.path);q={k:v[0] for k,v in parse_qs(u.query).items()}
            n=int(self.headers.get("Content-Length",0))
            if n>10*1024*1024:return self.reply({"error":"Choose a file under 10 MB."},413)
            raw=self.rfile.read(n)
            with closing(sqlite3.connect(DB,timeout=15)) as db, db:
                if u.path=="/local/upload":
                    data=photo(raw)
                    db.execute("INSERT INTO photos(event,state,image) VALUES(?,'pending',?)",(q["event"],data))
                    return self.reply({"message":"Submitted for review."})
                if u.path=="/local/review":
                    row=db.execute("SELECT image FROM photos WHERE id=? AND event=? AND state='pending'",(q["id"],q["event"])).fetchone()
                    if not row:return self.reply({"error":"This submission has already been reviewed."},409)
                    if q["action"]=="publish":
                        features=np.asarray(vectors(row[0]),dtype="float32").tobytes()
                        db.execute("UPDATE photos SET state='published',faces=? WHERE id=? AND state='pending'",(features,q["id"]))
                    elif q["action"]=="decline":db.execute("DELETE FROM photos WHERE id=? AND state='pending'",(q["id"],))
                    else:raise ValueError("Unknown action.")
                    return self.reply({"ok":True})
                if u.path=="/local/search":
                    vec=vectors(photo(raw))
                    if len(vec)!=1:raise ValueError("More than one face detected. Retake the selfie with only you in the frame." if vec else "No face detected. Try a clear, front-facing selfie.")
                    found=[]
                    for event in EVENTS:
                        if q.get("only") and q["only"]!=event:continue
                        if event==q.get("offline"):continue
                        for i,blob in db.execute("SELECT id,faces FROM photos WHERE event=? AND state IN ('sample','published')",(event,)):
                            if blob and (np.frombuffer(blob,np.float32).reshape(-1,len(vec[0]))@vec[0]).max()>=.45:found.append(dict(id=i,event=event))
                    return self.reply({"matches":found})
                self.reply({"error":"Unknown action."},404)
        except (OSError,ValueError,KeyError,Image.DecompressionBombError):self.reply({"error":str(sys.exc_info()[1]) if isinstance(sys.exc_info()[1],ValueError) else "Unable to read this photo. Choose a smaller JPG or PNG."},400)
        except Exception:self.reply({"error":"The local demo is busy. Please retry."},503)
ThreadingHTTPServer(("127.0.0.1",18746),Handler).serve_forever()
