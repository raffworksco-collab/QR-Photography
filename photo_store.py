"""Storage and photo metadata for the LAN pilot."""
from contextlib import closing
from datetime import datetime
from hashlib import sha256
from pathlib import Path
import re
import shutil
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

            for name, definition in (("visible", "INTEGER DEFAULT 1"), ("retouched", "INTEGER DEFAULT 0"),
                                     ("analysis", "TEXT DEFAULT 'pending'"), ("flags", "TEXT DEFAULT ''"), ("photographer", "TEXT NOT NULL DEFAULT ''")):
                if name not in columns:
                    db.execute(f"ALTER TABLE photos ADD COLUMN {name} {definition}")
            if "source" not in {row[1] for row in db.execute("PRAGMA table_info(photos)")}:
                db.execute("ALTER TABLE photos ADD COLUMN source TEXT NOT NULL DEFAULT 'operator'")
                db.execute("UPDATE photos SET source=CASE WHEN photographer='Guest submission' THEN 'guest' WHEN photographer!='' THEN 'photographer' ELSE 'operator' END")
            db.execute("CREATE TABLE IF NOT EXISTS counters(name TEXT PRIMARY KEY, value INTEGER NOT NULL)")
            db.execute("INSERT OR IGNORE INTO counters SELECT prefix, MAX(sequence) FROM photos GROUP BY prefix")
            db.execute("INSERT OR IGNORE INTO counters SELECT '#id', COALESCE(MAX(id),0) FROM photos")
            db.execute("CREATE TABLE IF NOT EXISTS faces(photo INTEGER NOT NULL, vector BLOB NOT NULL)")
            db.execute("CREATE INDEX IF NOT EXISTS faces_photo ON faces(photo)")
            db.execute("CREATE INDEX IF NOT EXISTS analysis_queue ON photos(analysis,id)")
            db.execute("CREATE TABLE IF NOT EXISTS event_settings(id INTEGER PRIMARY KEY CHECK(id=1), hero TEXT NOT NULL, auto_publish INTEGER NOT NULL)")
            db.execute("INSERT OR IGNORE INTO event_settings VALUES(1,'default',0)")
            db.execute("CREATE TABLE IF NOT EXISTS zones(key TEXT PRIMARY KEY,label TEXT UNIQUE COLLATE NOCASE,active INTEGER NOT NULL DEFAULT 1)")
            db.executemany("INSERT OR IGNORE INTO zones(key,label) VALUES(?,?)",
                           [("pentas","Stage"),("lobi","Lobby"),("laman","Courtyard"),("dewan","Hall")])
            db.execute("CREATE TABLE IF NOT EXISTS discarded(digest TEXT PRIMARY KEY)")
        self.cleanup()

    def cleanup(self):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            for (digest,) in db.execute("SELECT digest FROM discarded").fetchall():
                if not db.execute("SELECT 1 FROM photos WHERE digest=?", (digest,)).fetchone():
                    folder = self.files / digest
                    if folder.exists():
                        try:
                            shutil.rmtree(folder)
                        except OSError:
                            continue
                db.execute("DELETE FROM discarded WHERE digest=?", (digest,))

    @staticmethod
    def allocate(db, name):
        db.execute("INSERT INTO counters VALUES (?,1) ON CONFLICT(name) DO UPDATE SET value=value+1", (name,))
        return db.execute("SELECT value FROM counters WHERE name=?", (name,)).fetchone()[0]

    def connect(self):
        return sqlite3.connect(self.database, timeout=20)

    def zone_options(self, active=True):
        with closing(self.connect()) as db:
            return dict(db.execute("SELECT key,label FROM zones" + (" WHERE active=1" if active else "") + " ORDER BY rowid"))

    def change_zone(self, label=None, remove=None):
        import uuid
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if remove is not None:
                if db.execute("SELECT COUNT(*) FROM zones WHERE active=1").fetchone()[0] <= 1:
                    raise ValueError("Keep at least one zone for new imports.")
                db.execute("UPDATE zones SET active=0 WHERE key=?", (remove,))
            else:
                if not isinstance(label,str) or not re.fullmatch(r"[\w][\w .&()'-]{0,39}",label.strip()):
                    raise ValueError("Use a zone name of 1–40 letters, numbers, spaces or punctuation.")
                db.execute("INSERT INTO zones VALUES(?,?,1) ON CONFLICT(label) DO UPDATE SET active=1",
                           (uuid.uuid4().hex,label.strip()))
        return self.zone_options()

    def set_hero(self, hero):
        if hero not in ("default","as-film"):
            raise ValueError("Unknown banner style.")
        with closing(self.connect()) as db, db:
            db.execute("UPDATE event_settings SET hero=? WHERE id=1", (hero,))

    def set_auto_publish(self, enabled):
        if type(enabled) is not bool:
            raise ValueError("Invalid auto-publish setting.")
        with closing(self.connect()) as db, db:
            db.execute("UPDATE event_settings SET auto_publish=? WHERE id=1", (enabled,))

    def import_photo(self, variants, session, zone, fallback, prefix="KON", hold=False, photographer="", include_visibility=False, source=None):
        source = source or ("guest" if photographer=="Guest submission" else "photographer" if photographer else "operator")
        prefix = prefix.strip().upper()
        if not re.fullmatch(PREFIX_PATTERN, prefix, re.ASCII):
            raise ValueError("Use up to 12 letters or numbers starting with A–Z.")
        if session not in SESSIONS or zone not in self.zone_options(False):
            raise ValueError("Invalid session or zone.")
        if any(not (image.startswith(b"\xff\xd8\xff") and image.endswith(b"\xff\xd9"))
               for image in variants.values()):
            raise ValueError("Choose a complete JPG.")
        original = variants["original"]
        digest = sha256(original).hexdigest()
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT prefix, sequence, visible FROM photos WHERE digest = ?", (digest,)).fetchone()
            if existing:
                code = format_code(*existing[:2])
                return (code, True, bool(existing[2])) if include_visibility else (code, True)

            if hold is None:
                hold = not db.execute("SELECT auto_publish FROM event_settings WHERE id=1").fetchone()[0]

            timestamp = capture_datetime(original)
            if timestamp is None:
                try:
                    timestamp = datetime.strptime(fallback, "%Y-%m-%dT%H:%M")
                except ValueError:
                    raise ValueError("Enter a capture time for this JPG.") from None

            folder = self.files / digest
            folder.mkdir(exist_ok=True)
            for name, image in variants.items():
                temporary = folder / f"{name}.tmp"
                temporary.write_bytes(image)
                temporary.replace(folder / f"{name}.jpg")
            sequence = self.allocate(db, prefix)
            db.execute(
                "INSERT INTO photos(id,digest,captured,minutes,session,zone,prefix,sequence,visible,photographer,source) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (self.allocate(db, "#id"), digest, timestamp.isoformat(), timestamp.hour * 60 + timestamp.minute,
                 session, zone, prefix, sequence, int(not hold), photographer, source),
            )
            code = format_code(prefix, sequence)
            return (code, False, not hold) if include_visibility else (code, False)

    def search(self, params, operator=False):
        query = params.get("q", "").strip().upper()
        conditions, values = [], []
        if not operator:
            conditions.append("visible=1")
        if operator and params.get("review") == "held":
            conditions.append("visible=0")
        if operator and params.get("review") == "published":
            conditions.append("visible=1")
        if operator and params.get("review") == "flagged":
            conditions.append("flags!=''")
        if operator and params.get("photographer"):
            conditions.append("photographer=?")
            values.append(params["photographer"])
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
        order = "id ASC" if operator and (params.get("review")=="held" or params.get("photographer")=="Guest submission") else f"captured {direction}, id {direction}"
        columns = ("number", "minutes", "session", "zone")
        with closing(self.connect()) as db, db:
            total = db.execute("SELECT count(*) FROM photos" + where, values).fetchone()[0]
            requested = params.get("page", "")
            page = int(requested) if requested.isdecimal() and len(requested) <= 9 else 1
            page = min(max(1, page), max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE))
            rows = db.execute(
                "SELECT id, minutes, session, zone, prefix, sequence FROM photos" + where
                + f" ORDER BY {order} LIMIT ? OFFSET ?",
                (*values, PAGE_SIZE, (page - 1) * PAGE_SIZE),
            )
            photos = [dict(zip(columns, row[:4]), code=format_code(*row[4:])) for row in rows]
            if operator:
                for photo in photos:
                    detail = db.execute("SELECT captured,visible,analysis,flags,retouched,photographer FROM photos WHERE id=?",
                                        (photo["number"],)).fetchone()
                    photo.update(zip(("captured","visible","analysis","flags","retouched","photographer"), detail))
            result = {"zones": self.zone_options(False), "total": total, "page": page, "photos": photos}
            hero, auto_publish = db.execute("SELECT hero,auto_publish FROM event_settings WHERE id=1").fetchone()
            result["hero"] = hero
            if operator:
                result["active_zones"] = self.zone_options()
                result["auto_publish"] = bool(auto_publish)
                result["photographers"] = [row[0] for row in db.execute(
                    "SELECT DISTINCT photographer FROM photos WHERE photographer != '' ORDER BY photographer COLLATE NOCASE")]
        return result

    def photo_media(self, number, variant, operator=False, version=None):
        with closing(self.connect()) as db:
            row = db.execute("SELECT digest,prefix,sequence,visible,retouched FROM photos WHERE id=?", (number,)).fetchone()
        if not row or not (operator or row[3]):
            return None
        edited = row[4] if version is None else version == "retouch"
        filename = ("retouch-" if edited else "") + variant + ".jpg"
        return self.files / row[0] / filename, format_code(row[1], row[2])

    def manage(self, data):
        ids = data.get("ids")
        if not isinstance(ids, list) or not 1 <= len(ids) <= 250 or any(type(i) != int for i in ids):
            raise ValueError("Select 1 to 250 photos.")
        action = data.get("action")
        if action not in ("preview", "edit", "delete", "publish", "hold", "original", "retouch"):
            raise ValueError("Unknown action.")
        prefix = str(data.get("prefix", "")).strip().upper()
        session, zone, captured = (data.get(k, "") for k in ("session", "zone", "captured"))
        if ((prefix and not re.fullmatch(PREFIX_PATTERN, prefix, re.ASCII)) or
                (session and session not in SESSIONS) or (zone and zone not in self.zone_options(False))):
            raise ValueError("Check the prefix, session and zone.")
        timestamp = datetime.strptime(captured, "%Y-%m-%dT%H:%M") if captured else None
        codes = []
        failures = {}
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            for number in sorted(set(ids)):
                row = db.execute("SELECT prefix,sequence,digest FROM photos WHERE id=?", (number,)).fetchone()
                if not row:
                    if action == "publish":
                        failures[number] = "Photo no longer in the gallery."
                        continue
                    raise ValueError("Selection changed. Refresh the list.")
                old, seq, digest = row
                if action == "delete":
                    db.execute("DELETE FROM faces WHERE photo=?", (number,))
                    db.execute("DELETE FROM photos WHERE id=?", (number,))
                    db.execute("INSERT OR IGNORE INTO discarded VALUES (?)", (digest,))
                elif action in ("hold", "publish"):
                    if action == "publish":
                        retouched = db.execute("SELECT retouched FROM photos WHERE id=?", (number,)).fetchone()[0]
                        stem = "retouch-" if retouched else ""
                        if not all((self.files/digest/f"{stem}{variant}.jpg").is_file() for variant in VARIANTS):
                            failures[number] = "The gallery JPG is incomplete."
                            continue
                        codes.append(format_code(old, seq))
                    db.execute("UPDATE photos SET visible=? WHERE id=?", (int(action=="publish"), number))
                elif action in ("retouch", "original"):
                    if action=="retouch" and not all((self.files/digest/f"retouch-{v}.jpg").is_file() for v in VARIANTS):
                        raise ValueError("Generate and review a retouch first.")
                    db.execute("UPDATE photos SET retouched=? WHERE id=?", (int(action=="retouch"), number))
                else:
                    if prefix and prefix != old:
                        seq = self.allocate(db, prefix)
                    codes.append(format_code(prefix or old, seq))
                    db.execute("UPDATE photos SET prefix=?, sequence=?, session=COALESCE(?,session), "
                               "zone=COALESCE(?,zone), captured=COALESCE(?,captured), minutes=COALESCE(?,minutes) WHERE id=?",
                               (prefix or old, seq, session or None, zone or None,
                                timestamp.isoformat() if timestamp else None,
                                timestamp.hour*60+timestamp.minute if timestamp else None, number))
            if action == "preview":
                db.rollback()
            elif action == "edit" and codes != data.get("codes"):
                raise ValueError("Photo codes changed. Review the preview again.")
        if action == "delete":
            self.cleanup()
        return {"codes": codes, "failures": failures} if action == "publish" else {"codes": codes}
