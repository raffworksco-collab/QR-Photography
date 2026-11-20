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
from urllib.parse import parse_qsl, urlsplit
import webbrowser

from photo_store import PhotoStore, VARIANTS
from qrencoder import QRCode, QRErrorCorrectLevel

GALLERY = Path(__file__).resolve().parent / "gallery"


def detect_ip():
    # The UDP socket selects an interface. It sends no packets.
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as route:
        route.connect(("192.0.2.1", 9))
        return route.getsockname()[0]


def qr_svg(url):
    qr = QRCode(None, QRErrorCorrectLevel.M)
    qr.addData(url)
    qr.make()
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

    def local_operator(self):
        return self.client_address[0] == self.server.server_address[0]

    def do_GET(self):
        request = urlsplit(self.path)
        if Path(self.translate_path(request.path)).name in ("admin.html", "admin.js") and not self.local_operator():
            self.send_error(403, "Admin hanya boleh dibuka pada laptop server.")
            return
        if request.path == "/event-qr.svg":
            self.send_data(self.server.event_qr, "image/svg+xml")
            return
        if request.path == "/api/photos":
            self.send_json(self.server.photos.search(dict(parse_qsl(request.query, keep_blank_values=True))))
            return

        media = re.fullmatch(r"/media/(\d{1,12})/(thumb|preview|original)\.jpg", request.path)
        if media:
            number, variant = int(media[1]), media[2]
            item = self.server.photos.photo_media(number, variant)
            if item is None or not item[0].is_file():
                self.send_error(404)
                return
            photo, code = item
            with photo.open("rb") as handle:
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Content-Length", str(photo.stat().st_size))
                self.send_header("Cache-Control", "private, max-age=3600")
                if variant == "original":
                    self.send_header("Content-Disposition", f'attachment; filename="{code}.jpg"')
                self.end_headers()
                shutil.copyfileobj(handle, self.wfile)
            return
        super().do_GET()

    def do_POST(self):
        if self.path != "/api/import":
            self.send_error(404)
            return
        if (not self.local_operator() or self.headers.get("Origin") != self.server.origin
                or self.headers.get("X-QR-Upload") != "1"):
            self.send_json({"error": "Import dibenarkan dari laptop server sahaja."}, 403)
            return

        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= 42 * 1024 * 1024:
                self.send_json({"error": "Fail terlalu besar. Had JPG asal ialah 40 MB."}, 413)
                return
            mime = self.headers.get("Content-Type", "")
            if not mime.startswith("multipart/form-data;"):
                raise ValueError("Format upload tidak sah.")
            envelope = f"Content-Type: {mime}\r\nMIME-Version: 1.0\r\n\r\n".encode()
            parts = BytesParser(policy=policy.default).parsebytes(envelope + self.rfile.read(length))
            data = {
                part.get_param("name", header="content-disposition"): part
                for part in parts.iter_parts()
            }
            variants = {name: data[name].get_payload(decode=True) for name in VARIANTS}
            if len(variants["original"]) > 40 * 1024 * 1024:
                raise ValueError("Had JPG asal ialah 40 MB.")
            code, duplicate = self.server.photos.import_photo(
                variants, data["session"].get_content().strip(), data["zone"].get_content().strip(),
                data["fallback"].get_content().strip(),
                data["prefix"].get_content() if "prefix" in data else "KON",
            )
        except (KeyError, ValueError, TypeError) as error:
            self.send_json({"error": str(error) if isinstance(error, ValueError) else "Data batch tidak lengkap."}, 400)
            return
        except (OSError, sqlite3.Error):
            self.send_json({"error": "Storan gagal. Semak ruang disk dan cuba semula."}, 503)
            return

        self.send_json({"code": code, "duplicate": duplicate}, 200 if duplicate else 201)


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
        server = ThreadingHTTPServer((str(address), args.port), handler)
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
