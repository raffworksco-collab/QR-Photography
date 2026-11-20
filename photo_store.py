"""Storage and photo metadata for the LAN pilot."""
from contextlib import closing
from datetime import datetime
from hashlib import sha256
from pathlib import Path
import re
import sqlite3
import struct

PAGE_SIZE = 24
SESSIONS = {"pagi", "petang"}
ZONES = {"pentas", "lobi", "laman", "dewan"}
VARIANTS = ("thumb", "preview", "original")


def capture_datetime(jpeg):
    """Read EXIF DateTimeOriginal from the JPEG APP1 TIFF directory."""
    position = 2
    try:
        while position + 4 <= len(jpeg) and jpeg[position] == 0xFF:
            marker = jpeg[position + 1]
            if marker in (0xDA, 0xD9):
                return None
            length = int.from_bytes(jpeg[position + 2:position + 4], "big")
            if length < 2:
                return None
            end = position + 2 + length
            payload = jpeg[position + 4:end]
            position = end
            if marker != 0xE1 or not payload.startswith(b"Exif\0\0"):
                continue

            tiff = payload[6:]
            endian = {b"II": "<", b"MM": ">"}[tiff[:2]]

            def number(offset, kind):
                return struct.unpack_from(endian + kind, tiff, offset)[0]

            def find_tag(directory, tag):
                for index in range(number(directory, "H")):
                    offset = directory + 2 + 12 * index
                    if number(offset, "H") == tag:
                        return offset
                return None

            if number(2, "H") != 42:
                return None
            exif_directory = find_tag(number(4, "I"), 0x8769)
            if exif_directory is None:
                continue
            date_entry = find_tag(number(exif_directory + 8, "I"), 0x9003)
            if date_entry is None or number(date_entry + 2, "H") != 2:
                continue
            count = number(date_entry + 4, "I")
            offset = number(date_entry + 8, "I")
            raw = tiff[offset:offset + count].rstrip(b"\0").decode("ascii")
            return datetime.strptime(raw, "%Y:%m:%d %H:%M:%S")
    except (KeyError, ValueError, struct.error):
        return None
    return None


class PhotoStore:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.files = self.directory / "photos"
        self.files.mkdir(parents=True, exist_ok=True)
        self.database = self.directory / "gallery.sqlite"
        with closing(self.connect()) as db, db:
            db.executescript("""
                PRAGMA journal_mode = WAL;
                CREATE TABLE IF NOT EXISTS photos (
                    id INTEGER PRIMARY KEY,
                    digest TEXT NOT NULL UNIQUE,
                    captured TEXT NOT NULL,
                    minutes INTEGER NOT NULL,
                    session TEXT NOT NULL,
                    zone TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS photos_captured ON photos(captured, id);
                CREATE INDEX IF NOT EXISTS photos_filters ON photos(session, zone, minutes);
            """)

    def connect(self):
        return sqlite3.connect(self.database, timeout=20)

    def import_photo(self, variants, session, zone, fallback):
        if session not in SESSIONS or zone not in ZONES:
            raise ValueError("Sesi atau zon tidak sah.")
        if any(not (image.startswith(b"\xff\xd8\xff") and image.endswith(b"\xff\xd9"))
               for image in variants.values()):
            raise ValueError("Fail mesti JPG yang lengkap.")
        original = variants["original"]
        digest = sha256(original).hexdigest()
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT id FROM photos WHERE digest = ?", (digest,)).fetchone()
            if existing:
                return existing[0], True

            timestamp = capture_datetime(original)
            if timestamp is None:
                try:
                    timestamp = datetime.strptime(fallback, "%Y-%m-%dT%H:%M")
                except ValueError:
                    raise ValueError("JPG tiada waktu EXIF. Isi tarikh dan waktu ganti.") from None

            folder = self.files / digest
            folder.mkdir(exist_ok=True)
            for name, image in variants.items():
                temporary = folder / f"{name}.tmp"
                temporary.write_bytes(image)
                temporary.replace(folder / f"{name}.jpg")
            result = db.execute(
                "INSERT INTO photos(digest, captured, minutes, session, zone) VALUES (?, ?, ?, ?, ?)",
                (digest, timestamp.isoformat(), timestamp.hour * 60 + timestamp.minute, session, zone),
            )
            return result.lastrowid, False

    def search(self, params):
        match = re.fullmatch(r"(?:KON[-_\s]*)?(\d{1,12})", params.get("q", "").strip(), re.I)
        conditions, values = [], []
        if params.get("q"):
            conditions.append("id = ?")
            values.append(int(match[1]) if match else 0)
        for field in ("session", "zone"):
            if params.get(field):
                conditions.append(f"{field} = ?")
                values.append(params[field])
        hour = params.get("hour", "")
        if re.fullmatch(r"(?:[01]?\d|2[0-3])", hour):
            conditions.append("minutes >= ? AND minutes < ?")
            values.extend((int(hour) * 60, (int(hour) + 1) * 60))
        if "saved" in params:
            conditions.append("instr(',' || ? || ',', ',' || id || ',') > 0")
            values.append(params["saved"])

        where = " WHERE " + " AND ".join(conditions) if conditions else ""
        direction = "ASC" if params.get("sort") == "oldest" else "DESC"
        columns = ("number", "minutes", "session", "zone")
        with closing(self.connect()) as db, db:
            total = db.execute("SELECT count(*) FROM photos" + where, values).fetchone()[0]
            requested = params.get("page", "")
            page = int(requested) if requested.isdecimal() and len(requested) <= 9 else 1
            page = min(max(1, page), max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE))
            rows = db.execute(
                "SELECT id, minutes, session, zone FROM photos" + where
                + f" ORDER BY captured {direction}, id {direction} LIMIT ? OFFSET ?",
                (*values, PAGE_SIZE, (page - 1) * PAGE_SIZE),
            )
            photos = [dict(zip(columns, row)) for row in rows]
        return {"total": total, "page": page, "photos": photos}

    def photo_path(self, number, variant):
        with closing(self.connect()) as db, db:
            row = db.execute("SELECT digest FROM photos WHERE id = ?", (number,)).fetchone()
        return self.files / row[0] / f"{variant}.jpg" if row else None
