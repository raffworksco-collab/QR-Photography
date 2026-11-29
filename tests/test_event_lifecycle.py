from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import unittest
from PIL import Image
from event_backup import archive_and_delete
from photo_store import PhotoStore


class EventLifecycle(unittest.TestCase):
    def photo(self, store, credit, code, hour, color):
        output=BytesIO()
        Image.new("RGB",(20,20),color).save(output,"JPEG")
        data=output.getvalue()
        store.import_photo(dict.fromkeys(("original","preview","thumb"),data),"pagi","pentas",
                           f"2026-11-29T{hour}:00",code,True,photographer=credit)
        return data

    def test_backup_groups_and_arrival_order(self):
        with TemporaryDirectory() as parent:
            folder=Path(parent)/"event";store=PhotoStore(folder)
            first=self.photo(store,"Guest submission","GUEST","16","red")
            second=self.photo(store,"Guest submission","GUEST","08","green")
            crew=self.photo(store,"Amin","CREW","07","orange")
            desk=self.photo(store,"","DESK","18","blue")
            queue=store.search({"review":"held","photographer":"Guest submission"},operator=True)
            self.assertEqual([photo["code"] for photo in queue["photos"]],["GUEST-00001","GUEST-00002"])
            archive=archive_and_delete(folder)
            self.assertFalse(folder.exists())
            with ZipFile(archive) as saved:
                for name,data in [("Guests/GUEST-00001.jpg",first),("Guests/GUEST-00002.jpg",second),
                                  ("Photographers/Amin/CREW-00001.jpg",crew),("Operator/DESK-00001.jpg",desk)]:
                    self.assertEqual(saved.read(name),data)

    def test_failed_backup_keeps_folder(self):
        with TemporaryDirectory() as parent:
            folder=Path(parent)/"event";store=PhotoStore(folder)
            self.photo(store,"","DESK","09","white")
            next(store.files.rglob("original.jpg")).write_bytes(b"damaged")
            with self.assertRaises(ValueError):archive_and_delete(folder)
            self.assertTrue(store.database.exists())
            self.assertFalse(list(folder.parent.glob("*.zip")))
