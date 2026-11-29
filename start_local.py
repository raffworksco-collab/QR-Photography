import guest_features
import argparse
from email import policy
from email.parser import BytesParser
import json
import os
import re
import shutil
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import IPv4Address
from pathlib import Path
import socket
import sqlite3
import struct
from urllib.parse import parse_qsl, urlsplit
import webbrowser
import zlib

from photo_store import PhotoStore, VARIANTS
from photo_ai import PhotoAI
from setup_ai import MODEL
from threading import BoundedSemaphore
from qrencoder import QRCode, QRErrorCorrectLevel

GALLERY = Path(__file__).resolve().parent / "gallery"


def detect_ip():
    # The UDP socket selects an interface. It sends no packets.
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as route:
        route.connect(("192.0.2.1", 9))
        return route.getsockname()[0]


def qr_matrix(url):
    qr = QRCode(None, QRErrorCorrectLevel.M)
    qr.addData(url)
    qr.make()
    return qr


def qr_svg(url):
    qr = qr_matrix(url)
    count = qr.getModuleCount()
    border = 4
    size = count + 2 * border
    pixels = "".join(
        f"M{column + border} {row + border}h1v1h-1z"
        for row in range(count)
        for column in range(count)
        if qr.isDark(row, column)
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" '
        f'shape-rendering="crispEdges"><rect width="{size}" height="{size}" '
        f'fill="white"/><path d="{pixels}" fill="black"/></svg>'
    ).encode("ascii")


def qr_png(url):
    qr = qr_matrix(url)
    count = qr.getModuleCount()
    size = count + 8
    scale = max(1, 2048 // size)
    width = size * scale
    border = b"\xff" * (4 * scale)
    white_row = b"\x00" + b"\xff" * width
    rows = [white_row * (4 * scale)]
    for y in range(count):
        modules = bytes(0 if qr.isDark(y, x) else 255 for x in range(count))
        pixels = b"".join(bytes((pixel,)) * scale for pixel in modules)
        rows.append((b"\x00" + border + pixels + border) * scale)
    rows.append(white_row * (4 * scale))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", width, width, 8, 0, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(b"".join(rows))) + chunk(b"IEND", b"")


class GalleryServer(ThreadingHTTPServer):
    daemon_threads = False

    def get_request(self):
        sock,address=super().get_request()
        sock.settimeout(30)
        return sock,address

    def __init__(self, address, handler):
        super().__init__(address, handler)
        self.photographer_slot = BoundedSemaphore(1)


class GalleryHandler(SimpleHTTPRequestHandler):
    def send_data(self, body, mime, status=200):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, value, status=200):
        self.send_data(json.dumps(value).encode(), "application/json", status)

    def reject_upload(self, message, status):
        # Drain small POSTs so Windows can deliver the rejection before closing the socket.
        length = self.headers.get("Content-Length", "")
        if length.isdecimal() and len(length) <= 6 and int(length) <= 65536:
            self.connection.settimeout(3)
            try:
                self.rfile.read(int(length))
            except OSError:
                pass
        return self.send_json({"error":message},status)

    def local_operator(self):
        return self.client_address[0] == self.server.server_address[0]

    def do_GET(self):
        request = urlsplit(self.path)
        if Path(self.translate_path(request.path)).name in ("admin.html", "admin.js") and not self.local_operator():
            self.send_error(403, "Admin hanya boleh dibuka pada laptop server.")
            return
        if request.path in ("/operator-qr.png", "/primary-qr.svg"):
            if not self.local_operator():
                return self.send_error(403)
            if request.path == "/primary-qr.svg" or request.query == "main":
                from primary import GATEWAY
                if request.path == "/primary-qr.svg":
                    return self.send_data(qr_svg(GATEWAY + "/"), "image/svg+xml")
                return self.send_data(qr_png(GATEWAY + "/"), "image/png")
            url = getattr(self.server, "public_url", self.server.origin + "/?via=qr")
            return self.send_data(qr_png(self.server.origin+"/?via=qr" if request.query=="lan" else url),"image/png")
        if request.path == "/lan-qr.svg":
            return self.send_data(qr_svg(self.server.origin+"/?via=qr"),"image/svg+xml")
        if request.path == "/guest-cover.jpg":
            data=guest_features.cover(self.server.photos)
            return self.send_data(data,"image/jpeg") if data else self.send_error(404)
        if request.path == "/health":
            return self.send_json({"status": "ok", "service": "qr-photography"})
        if request.path == "/event-qr.svg":
            self.send_data(self.server.event_qr, "image/svg+xml")
            return
        if request.path == "/api/photos":
            result = self.server.photos.search(dict(parse_qsl(request.query, keep_blank_values=True)))
            result["banner"] = guest_features.preferences(self.server.photos)
            result["event_name"] = getattr(self.server, "event_name", "")
            return self.send_json(result)

        if request.path == "/api/operator/workspace":
            if not self.local_operator():
                return self.send_error(403)
            return self.send_json({
                "events": getattr(self.server, "operator_events", list)(),
                "theme": getattr(self.server, "read_theme", lambda: "light")(),
                "event_name": getattr(self.server, "event_name", ""),
                "lan_url": self.server.origin + "/",
                "public_url": getattr(self.server, "public_url", None),
                "gateway": getattr(self.server, "gateway_state", "lan"),
                "ai": getattr(self.server, "ai", None) is not None,
            })
        if request.path == "/api/operator":
            if not self.local_operator():
                return self.send_error(403)
            result = self.server.photos.search(dict(parse_qsl(request.query)), operator=True)
            result["banner"] = guest_features.preferences(self.server.photos)
            result["event_name"] = getattr(self.server, "event_name", "")
            result["group_names"] = getattr(self.server,"group_names",lambda: [getattr(self.server,"event_name","")])()
            result["ai"] = getattr(self.server, "ai", None) is not None
            return self.send_json(result)
        media = re.fullmatch(r"/(?:media|operator-media)/(\d{1,12})/(thumb|preview|original)\.jpg", request.path)
        if media:
            number, variant = int(media[1]), media[2]
            operator = request.path.startswith("/operator-media/")
            if operator and not self.local_operator():
                return self.send_error(403)
            version = dict(parse_qsl(request.query)).get("version") if operator else None
            item = self.server.photos.photo_media(number, variant, operator, version)
            if item is None or not item[0].is_file():
                self.send_error(404)
                return
            photo, code = item
            with photo.open("rb") as handle:
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Content-Length", str(photo.stat().st_size))
                self.send_header("Cache-Control", "private, no-store")
                if variant == "original":
                    self.send_header("Content-Disposition", f'attachment; filename="{code}.jpg"')
                self.end_headers()
                shutil.copyfileobj(handle, self.wfile)
            return
        super().do_GET()

    def do_POST(self):
        if self.path == "/api/operator/theme":
            if (not self.local_operator() or self.headers.get("Origin") != self.server.origin
                    or self.headers.get("X-QR-Upload") != "1"):
                return self.send_error(403)
            if self.headers.get("Content-Length") not in ("4","5"):
                return self.send_error(400)
            theme = self.rfile.read(int(self.headers["Content-Length"])).decode("ascii", errors="replace")
            if theme not in ("light","dark"):
                return self.send_error(400)
            save_theme = getattr(self.server,"write_theme",None)
            if not save_theme:
                return self.send_error(404)
            try:
                save_theme(theme)
            except OSError:
                return self.send_error(500)
            return self.send_json({"theme":theme})
        if self.path == "/api/photographer/pair":
            from photographer import pair
            return pair(self)
        if self.path == "/api/photographer/upload":
            from photographer import receive
            return receive(self)
        if self.path == "/api/guest-upload":
            if self.headers.get("Origin")!=self.server.origin: return self.send_error(403)
            try:
                size=int(self.headers.get("Content-Length",0))
                if not 0<size<=4_000_000: return self.send_json({"error":"Choose a photo under 4 MB."},413)
                return self.send_json(guest_features.submit(self.server,self.rfile.read(size)),201)
            except ImportError:
                return self.send_json({"error":"Install the image dependencies on the host."},503)
            except (ValueError,OSError):
                return self.send_json({"error":"Could not import this image. Choose a smaller JPG or PNG."},400)
        if self.path == "/api/selfie":
            if self.headers.get("Origin") != self.server.origin or self.headers.get("Content-Type") != "image/jpeg":
                return self.send_error(403)
            if not getattr(self.server, "ai", None):
                return self.send_json({"error":"Face search is unavailable on this host."}, 503)
            if not self.server.selfie_slot.acquire(blocking=False):
                return self.send_json({"error":"Another search is in progress. Try again shortly."}, 429)
            try:
                length = int(self.headers.get("Content-Length",0))
                if not 0 < length <= 4_000_000:
                    raise ValueError("Choose a selfie under 4 MB.")
                return self.send_json(guest_features.search(self.server,self.rfile.read(length),only=self.headers.get("X-Retry-Event","")))
            except (OSError, ValueError) as exc:
                return self.send_json({"error":str(exc)}, 400)
            finally:
                self.server.selfie_slot.release()
        if self.path not in ("/api/import", "/api/manage"):
            self.send_error(404)
            return
        if (not self.local_operator() or self.headers.get("Origin") != self.server.origin
                or self.headers.get("X-QR-Upload") != "1"):
            self.reject_upload("Import from the operator laptop.",403)
            return

        try:
            length = int(self.headers.get("Content-Length", 0))
            if self.path == "/api/manage":
                if not 0 < length <= 12*1024*1024:
                    raise ValueError("Selection too large.")
                data = json.loads(self.rfile.read(length))
                if not isinstance(data, dict):
                    raise ValueError("Invalid format.")
                if data.get("action") == "zone":
                    return self.send_json(self.server.photos.change_zone(data.get("label"), data.get("remove")))
                if data.get("action") == "banner":
                    prefs=guest_features.preferences(self.server.photos,data)
                    if hasattr(self.server,"set_group"):self.server.set_group(prefs["group"])
                    return self.send_json(prefs)
                if data.get("action") == "primary":
                    from primary import choose
                    choose(self.server)
                    return self.send_json({"ok":True})
                if data.get("action") == "auto_publish":
                    self.server.photos.set_auto_publish(data.get("enabled"))
                    return self.send_json({"auto_publish":data["enabled"]})
                if data.get("action") == "generate":
                    if not getattr(self.server, "ai", None):
                        raise ValueError("AI unavailable. Run Setup-AI.bat.")
                    self.server.ai.retouch(int(data["number"]))
                    return self.send_json({"ok":True})
                return self.send_json(self.server.photos.manage(data))
            if not 0 < length <= 42 * 1024 * 1024:
                self.send_json({"error": "File too large. The original JPG limit is 40 MB."}, 413)
                return
            mime = self.headers.get("Content-Type", "")
            if not mime.startswith("multipart/form-data;"):
                raise ValueError("Invalid upload format.")
            envelope = f"Content-Type: {mime}\r\nMIME-Version: 1.0\r\n\r\n".encode()
            parts = BytesParser(policy=policy.default).parsebytes(envelope + self.rfile.read(length))
            data = {
                part.get_param("name", header="content-disposition"): part
                for part in parts.iter_parts()
            }
            variants = {name: data[name].get_payload(decode=True) for name in VARIANTS}
            if len(variants["original"]) > 40 * 1024 * 1024:
                raise ValueError("The original JPG limit is 40 MB.")
            hold = data["hold"].get_content().strip() if "hold" in data else ""
            code, duplicate, visible = self.server.photos.import_photo(
                variants, data["session"].get_content().strip(), data["zone"].get_content().strip(),
                data["fallback"].get_content().strip(),
                data["prefix"].get_content() if "prefix" in data else "KON",
                hold == "yes" if hold != "event" else None,
                include_visibility=True,
            )
        except (KeyError, ValueError, TypeError) as error:
            self.send_json({"error": str(error) if isinstance(error, ValueError) else "Incomplete batch."}, 400)
            return
        except (OSError, sqlite3.Error):
            self.send_json({"error": "Could not save. Check free disk space and retry."}, 503)
            return

        self.send_json({"code": code, "duplicate": duplicate, **({"visible":visible} if hold == "event" else {})}, 200 if duplicate else 201)


def main():
    parser = argparse.ArgumentParser(description="Host QR Photography on your local Wi-Fi.")
    parser.add_argument("--ip", type=IPv4Address, help="override the detected Wi-Fi IPv4 address")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument(
        "--data-dir", type=Path,
        default=Path(os.environ.get("QR_PHOTOGRAPHY_DATA_DIR") or GALLERY.parent / "data"),
        help="folder for photos and database, outside the gallery directory",
    )
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    try:
        address = args.ip or IPv4Address(detect_ip())
        if address.is_loopback or address.is_unspecified or address.is_multicast:
            raise ValueError("Pilih IPv4 adapter Wi-Fi laptop.")
        data_dir = args.data_dir.resolve()
        if data_dir == GALLERY or GALLERY in data_dir.parents:
            raise ValueError("Folder data mesti di luar folder gallery.")
        handler = partial(GalleryHandler, directory=str(GALLERY))
        server = GalleryServer((str(address), args.port), handler)
    except (OSError, ValueError, OverflowError) as error:
        parser.exit(
            1,
            f"Server tak dapat dimulakan: {error}\n"
            "Semak IPv4 Wi-Fi dengan ipconfig. Cuba Start-Local.bat --ip IP-LAPTOP.\n"
            "Jika port sedang digunakan, tambah --port 8001.\n",
        )

    with server:
        url = f"http://{address}:{server.server_port}/"
        server.origin = url.rstrip("/")
        server.event_qr = qr_svg(f"{url}?via=qr")
        try:
            server.photos = PhotoStore(data_dir)
        except (OSError, sqlite3.Error) as error:
            parser.exit(1, f"Folder data tak dapat dibuka: {error}\n")
        server.ai = None
        server.selfie_slot = BoundedSemaphore(1)
        if MODEL.is_file():
            try:
                server.ai = PhotoAI(server.photos, MODEL)
                server.ai.start()
            except Exception as exc:
                server.ai = None
                print(f"AI belum tersedia: {exc}", flush=True)
        print("AI lokal aktif." if server.ai else "Galeri aktif. Untuk AI, jalankan Setup-AI.bat dan restart.")
        print(f"Folder data:        {data_dir}", flush=True)
        print(f"Galeri pelanggan: {url}", flush=True)
        print(f"Admin upload:     {url}admin.html", flush=True)
        print("Telefon dan laptop mesti pada Wi-Fi yang sama. Tekan Ctrl+C untuk berhenti.", flush=True)
        if not args.no_browser:
            webbrowser.open(f"{url}admin.html")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nServer dihentikan.")


if __name__ == "__main__":
    main()
