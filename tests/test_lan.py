from contextlib import contextmanager
from datetime import datetime
from functools import partial
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
import sqlite3
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

from photo_store import PhotoStore, capture_datetime
from start_local import GALLERY, GalleryHandler, qr_svg

JPEG = Path(__file__).with_name("fixture.jpg").read_bytes()


def jpeg_with_capture():
    # Add a minimal EXIF TIFF directory and EXIF DateTimeOriginal tag.
    timestamp = b"2026:11:20 09:07:12\0"
    pack = lambda fmt, *args: struct.pack("<" + fmt, *args)
    tiff = (
        b"II" + pack("HI", 42, 8)
        + pack("HHHII", 1, 0x8769, 4, 1, 26) + pack("I", 0)
        + pack("HHHII", 1, 0x9003, 2, len(timestamp), 44) + pack("I", 0)
        + timestamp
    )
    app1 = b"Exif\0\0" + tiff
    return JPEG[:2] + b"\xff\xe1" + (len(app1) + 2).to_bytes(2, "big") + app1 + JPEG[2:]


class QuietGallery(GalleryHandler):
    def log_message(self, *_args):
        pass


@contextmanager
def gallery(directory):
    handler = partial(QuietGallery, directory=str(GALLERY))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        server.origin = f"http://127.0.0.1:{server.server_port}"
        server.event_qr = qr_svg(server.origin + "/?via=qr")
        server.photos = PhotoStore(directory)
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield server
        finally:
            server.shutdown()
            worker.join()


class LanTests(unittest.TestCase):
    def request(self, server, method, path, body=None, headers=None):
        conn = HTTPConnection("127.0.0.1", server.server_port, timeout=8)
        try:
            conn.request(method, path, body, headers or {})
            response = conn.getresponse()
            return response.status, response.read(), dict(response.getheaders())
        finally:
            conn.close()

    def upload(self, server, original, fallback="", origin=None, prefix=None):
        boundary = "qr-ci-fixture"
        parts = []
        for name, value in (
            ("session", b"pagi"), ("zone", b"pentas"), ("fallback", fallback.encode()),
            ("original", original), ("thumb", JPEG), ("preview", JPEG),
            *((("prefix", prefix.encode()),) if prefix is not None else ()),
        ):
            disposition = f'Content-Disposition: form-data; name="{name}"'
            if name in ("original", "thumb", "preview"):
                disposition += '; filename="photo.jpg"\r\nContent-Type: image/jpeg'
            parts.append(f"--{boundary}\r\n{disposition}\r\n\r\n".encode() + value + b"\r\n")
        body = b"".join(parts) + f"--{boundary}--\r\n".encode()
        status, response, _ = self.request(server, "POST", "/api/import", body, {
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Origin": origin or server.origin,
            "X-QR-Upload": "1",
        })
        return status, json.loads(response)

    def test_upload_search_download_and_restart(self):
        original = jpeg_with_capture()
        self.assertEqual(capture_datetime(original), datetime(2026, 11, 20, 9, 7, 12))
        with TemporaryDirectory() as directory:
            with gallery(directory) as server:
                status, page, _ = self.request(server, "GET", "/?via=qr")
                self.assertEqual(status, 200)
                self.assertIn(b"QR Photography", page)
                status, qr, _ = self.request(server, "GET", "/event-qr.svg")
                self.assertEqual(status, 200)
                self.assertIn(b"<svg", qr)
                self.assertEqual(self.upload(server, original, origin="http://example.invalid")[0], 403)
                self.assertEqual(self.upload(server, original), (201, {"code": "KON-00001", "duplicate": False}))
                self.assertEqual(self.upload(server, original), (200, {"code": "KON-00001", "duplicate": True}))
                _, body, _ = self.request(server, "GET", "/api/photos?q=KON-00001&session=pagi&zone=pentas&hour=9")
                self.assertEqual(json.loads(body)["photos"], [
                    {"number": 1, "minutes": 547, "session": "pagi", "zone": "pentas", "code": "KON-00001"}
                ])
                status, body, headers = self.request(server, "GET", "/media/1/original.jpg")
                self.assertEqual(status, 200)
                self.assertEqual(body, original)
                self.assertIn("KON-00001.jpg", headers["Content-Disposition"])
                self.assertEqual(self.upload(server, b"invalid")[0], 400)
            with gallery(directory) as server:
                _, body, _ = self.request(server, "GET", "/api/photos")
                self.assertEqual(json.loads(body)["total"], 1)
                self.assertEqual(self.request(server, "GET", "/media/1/original.jpg")[1], original)

    def test_fallback_time_and_pagination(self):
        with TemporaryDirectory() as directory, gallery(directory) as server:
            self.assertEqual(self.upload(server, JPEG)[0], 400)
            self.assertEqual(self.upload(server, JPEG, fallback="2026-11-20T14:20")[0], 201)
            for number in range(25):
                # A valid JPEG comment makes each fixture bytewise distinct.
                original = JPEG[:2] + b"\xff\xfe\x00\x03" + bytes([number]) + JPEG[2:]
                server.photos.import_photo(
                    {"original": original, "thumb": JPEG, "preview": JPEG},
                    "pagi", "pentas", "2026-11-20T14:20",
                )
            _, body, _ = self.request(server, "GET", "/api/photos?hour=14&page=2")
            result = json.loads(body)
            self.assertEqual((result["total"], result["page"], len(result["photos"])), (26, 2, 2))

    def test_code_sequence_and_legacy_migration(self):
        with TemporaryDirectory() as directory:
            # Reproduce a database from the previous LAN build.
            db = sqlite3.connect(Path(directory) / "gallery.sqlite")
            try:
                db.execute("""CREATE TABLE photos (
                    id INTEGER PRIMARY KEY, digest TEXT NOT NULL UNIQUE, captured TEXT NOT NULL,
                    minutes INTEGER NOT NULL, session TEXT NOT NULL, zone TEXT NOT NULL
                )""")
                db.execute("INSERT INTO photos VALUES (7, 'legacy', '2026-11-20T09:00', 540, 'pagi', 'pentas')")
                db.commit()
            finally:
                db.close()

            original = jpeg_with_capture()
            second = original[:2] + b"\xff\xfe\x00\x03A" + original[2:]
            third = original[:2] + b"\xff\xfe\x00\x03B" + original[2:]
            with gallery(directory) as server:
                _, legacy, _ = self.request(server, "GET", "/api/photos?q=KON00007")
                self.assertEqual(json.loads(legacy)["photos"][0]["code"], "KON-00007")
                self.assertEqual(self.upload(server, original, prefix="invalid-prefix")[0], 400)
                self.assertEqual(self.upload(server, original, prefix="uthm"),
                                 (201, {"code": "UTHM-00001", "duplicate": False}))
                self.assertEqual(self.upload(server, second, prefix="UUM")[1]["code"], "UUM-00001")
                self.assertEqual(self.upload(server, third, prefix="UTHM")[1]["code"], "UTHM-00002")
                self.assertEqual(self.upload(server, original, prefix="UUM"),
                                 (200, {"code": "UTHM-00001", "duplicate": True}))
                _, results, _ = self.request(server, "GET", "/api/photos?q=uthm_00001")
                photos = json.loads(results)["photos"]
                self.assertEqual([photo["code"] for photo in photos], ["UTHM-00001"])
                status, data, headers = self.request(server, "GET", f"/media/{photos[0]['number']}/original.jpg")
                self.assertEqual((status, data), (200, original))
                self.assertEqual(headers["Content-Disposition"], 'attachment; filename="UTHM-00001.jpg"')
            with gallery(directory) as server:
                fourth = original[:2] + b"\xff\xfe\x00\x03C" + original[2:]
                self.assertEqual(self.upload(server, fourth, prefix="UTHM")[1]["code"], "UTHM-00003")
