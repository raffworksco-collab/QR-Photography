"""Local face matching, review flags and operator-requested portrait rendering."""
from contextlib import closing
from io import BytesIO
from pathlib import Path
from threading import Event, Lock, Thread
from tempfile import TemporaryDirectory


class PhotoAI:
    def __init__(self, store, model):
        import cv2
        import mediapipe as mp
        import numpy as np
        self.cv, self.np, self.store = cv2, np, store
        cv2.setNumThreads(1)
        self.mesh = mp.solutions.face_mesh.FaceMesh(static_image_mode=True, max_num_faces=32)
        self.encoder = cv2.FaceRecognizerSF.create("onnx", np.fromfile(model, dtype=np.uint8), np.empty(0, dtype=np.uint8))
        self.lock = Lock()
        self.stopped = Event()

    def read(self, source):
        from PIL import Image, ImageOps
        with Image.open(source) as img:
            if img.width * img.height > 60_000_000:
                raise ValueError("Image exceeds 60 megapixels.")
            return self.np.array(ImageOps.exif_transpose(img).convert("RGB"))

    def analyze(self, rgb):
        cv, np = self.cv, self.np
        scale = min(1, 1280 / max(rgb.shape[:2]))
        small = cv.resize(rgb, None, fx=scale, fy=scale, interpolation=cv.INTER_AREA)
        height, width = small.shape[:2]
        gray = cv.cvtColor(small, cv.COLOR_RGB2GRAY)
        flags = []
        if cv.Laplacian(gray, cv.CV_64F).var() < 65:
            flags.append("Mungkin kabur")
        bgr = cv.cvtColor(small, cv.COLOR_RGB2BGR)
        vectors, boxes = [], []
        with self.lock:
            faces = self.mesh.process(small).multi_face_landmarks or []
            for face in faces:
                points = np.array([(p.x*width, p.y*height) for p in face.landmark], dtype=np.float32)
                lo, hi = points.min(axis=0), points.max(axis=0)
                eyes = [points[[33,133]].mean(axis=0), points[[362,263]].mean(axis=0)]
                alignment = np.concatenate([lo, hi-lo, *eyes, points[1], points[61], points[291], [1]]).astype("float32")
                crop = self.encoder.alignCrop(bgr, alignment)
                vec = self.encoder.feature(crop).flatten()
                vectors.append((vec / max(np.linalg.norm(vec), 1e-9)).astype("float32"))
                boxes.append(tuple(np.concatenate([lo,hi])/scale))
                def gap(a,b):
                    return np.linalg.norm(points[a]-points[b])
                if min(gap(159,145)/max(1,gap(33,133)), gap(386,374)/max(1,gap(362,263))) < .14:
                    if "Semak mata" not in flags:
                        flags.append("Semak mata")
        return vectors, boxes, ", ".join(flags)

    def index_one(self):
        with closing(self.store.connect()) as db:
            row = db.execute("SELECT id,digest FROM photos WHERE analysis='pending' ORDER BY id LIMIT 1").fetchone()
        if not row:
            return False
        number, digest = row
        try:
            vectors, _, flags = self.analyze(self.read(self.store.files/digest/"preview.jpg"))
            status = "siap"
        except Exception as exc:
            print(f"Analisis {number}: {exc}", flush=True)
            vectors, flags, status = [], "", "gagal"
        with closing(self.store.connect()) as db, db:
            updated = db.execute("UPDATE photos SET flags=?,analysis=? WHERE id=? AND digest=?", (flags,status,number,digest))
            if updated.rowcount:
                db.executemany("INSERT INTO faces VALUES (?,?)", ((number,v.tobytes()) for v in vectors))
        return True

    def start(self):
        def worker():
            while not self.stopped.is_set():
                try:
                    if self.index_one():
                        continue
                except Exception as exc:
                    print(f"Indeks AI: {exc}", flush=True)
                self.stopped.wait(2)
        self.worker=Thread(target=worker,daemon=True)
        self.worker.start()

    def selfie_vector(self, data):
        vecs, _, _ = self.analyze(self.read(BytesIO(data)))
        if len(vecs) != 1:
            raise ValueError("More than one face detected. Retake the selfie with only you in the frame." if vecs else "No face detected. Choose a clear, front-facing selfie.")
        return vecs[0]

    def search(self, data):
        return self.matches(self.selfie_vector(data))

    def matches(self, vector):
        scores = {}
        with closing(self.store.connect()) as db:
            for number, blob in db.execute("SELECT photo,vector FROM faces JOIN photos ON photos.id=photo WHERE visible=1"):
                score = float(self.np.frombuffer(blob, dtype="float32") @ vector)
                if score >= .45:
                    scores[number] = max(score,scores.get(number,0))
            pending = db.execute("SELECT count(*) FROM photos WHERE visible=1 AND analysis='pending'").fetchone()[0]
        return {"ids": sorted(scores,key=scores.get,reverse=True), "pending": pending}

    def retouch(self, number):
        from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageStat
        item = self.store.photo_media(number, "original", True, "original")
        if not item:
            raise ValueError("Photo has been deleted.")
        folder = item[0].parent
        if all((folder/f"retouch-{v}.jpg").exists() for v in ("original","preview","thumb")):
            return
        rgb = self.read(item[0])
        _, boxes, _ = self.analyze(rgb)
        img = Image.fromarray(rgb)
        mean = ImageStat.Stat(img.convert("L")).mean[0]
        result = ImageEnhance.Brightness(img).enhance(max(.94,min(1.15,128/max(1,mean))))
        for x1,y1,x2,y2 in boxes:
            box = (max(0,int(x1)),max(0,int(y1)),min(img.width,int(x2)),min(img.height,int(y2)))
            if box[2]<=box[0] or box[3]<=box[1]:
                continue
            region = result.crop(box)
            mask = Image.new("L",region.size)
            ImageDraw.Draw(mask).ellipse((0,0,region.width-1,region.height-1),fill=90)
            mask = mask.filter(ImageFilter.GaussianBlur(max(1,region.width/18)))
            skin = ImageEnhance.Color(region.filter(ImageFilter.SMOOTH)).enhance(1.035)
            result.paste(skin,box,mask)
        with TemporaryDirectory(dir=self.store.directory) as temp:
            for variant, size in (("original",None),("preview",1440),("thumb",480)):
                if size:
                    result.thumbnail((size,size), Image.Resampling.LANCZOS)
                result.save(Path(temp)/f"retouch-{variant}.jpg", quality=93)
            with closing(self.store.connect()) as db, db:
                db.execute("BEGIN IMMEDIATE")
                if not db.execute("SELECT 1 FROM photos WHERE id=? AND digest=?", (number,folder.name)).fetchone():
                    raise ValueError("Photo has been deleted.")
                for file in Path(temp).iterdir():
                    file.replace(folder/file.name)
