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
PREFIX_PATTERN = r"[A-Z][A-Z0-9]{0,11}"


def format_code(prefix, sequence):
    return f"{prefix}-{sequence:05}"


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

            db.execute("BEGIN IMMEDIATE")
            columns = {row[1] for row in db.execute("PRAGMA table_info(photos)")}
            if "prefix" not in columns:
                db.execute("ALTER TABLE photos ADD COLUMN prefix TEXT NOT NULL DEFAULT 'KON'")
                db.execute("ALTER TABLE photos ADD COLUMN sequence INTEGER NOT NULL DEFAULT 0")
                db.execute("UPDATE photos SET sequence = id")
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS photos_code ON photos(prefix, sequence)")

    def connect(self):
        return sqlite3.connect(self.database, timeout=20)

    def import_photo(self, variants, session, zone, fallback, prefix="KON"):
        prefix = prefix.strip().upper()
        if not re.fullmatch(PREFIX_PATTERN, prefix, re.ASCII):
            raise ValueError("Kod utama mesti bermula dengan huruf A–Z dan mengandungi maksimum 12 huruf atau angka.")
        if session not in SESSIONS or zone not in ZONES:
            raise ValueError("Sesi atau zon tidak sah.")
        if any(not (image.startswith(b"\xff\xd8\xff") and image.endswith(b"\xff\xd9"))
               for image in variants.values()):
            raise ValueError("Fail mesti JPG yang lengkap.")
        original = variants["original"]
        digest = sha256(original).hexdigest()
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT prefix, sequence FROM photos WHERE digest = ?", (digest,)).fetchone()
            if existing:
                return format_code(*existing), True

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
            sequence = db.execute(
                "SELECT COALESCE(MAX(sequence), 0) + 1 FROM photos WHERE prefix = ?", (prefix,)
            ).fetchone()[0]
            db.execute(
                "INSERT INTO photos(digest, captured, minutes, session, zone, prefix, sequence) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (digest, timestamp.isoformat(), timestamp.hour * 60 + timestamp.minute,
                 session, zone, prefix, sequence),
            )
            return format_code(prefix, sequence), False

    def search(self, params):
        query = params.get("q", "").strip().upper()
        conditions, values = [], []
        if query:
            match = re.fullmatch(rf"(?:({PREFIX_PATTERN})[-_\s]+)?([0-9]{{1,12}})", query)
            match = match or re.fullmatch(r"(KON)([0-9]{1,12})", query)
            conditions.append("sequence = ?")
            values.append(int(match[2]) if match else 0)
            if match and match[1]:
                conditions.append("prefix = ?")
                values.append(match[1])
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
                "SELECT id, minutes, session, zone, prefix, sequence FROM photos" + where
                + f" ORDER BY captured {direction}, id {direction} LIMIT ? OFFSET ?",
                (*values, PAGE_SIZE, (page - 1) * PAGE_SIZE),
            )
            photos = [dict(zip(columns, row[:4]), code=format_code(*row[4:])) for row in rows]
        return {"total": total, "page": page, "photos": photos}

    def photo_media(self, number, variant):
        with closing(self.connect()) as db, db:
            row = db.execute("SELECT digest, prefix, sequence FROM photos WHERE id = ?", (number,)).fetchone()
        return (self.files / row[0] / f"{variant}.jpg", format_code(*row[1:])) if row else None
