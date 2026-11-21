from contextlib import closing
from io import BytesIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from photo_store import PhotoStore
from test_lan import JPEG

def add(store, data=JPEG, hold=False):
    return store.import_photo(dict.fromkeys(("original","preview","thumb"),data),
                              "pagi","pentas","2026-05-01T10:00","UTHM",hold)

class OperatorTests(unittest.TestCase):
    def test_event_hero_and_auto_publish(self):
        from PIL import Image
        with TemporaryDirectory() as first, TemporaryDirectory() as second:
            wedding, standard = PhotoStore(first), PhotoStore(second)
            wedding.set_hero("as-film")
            add(wedding, hold=None)
            wedding.set_auto_publish(True)
            image = BytesIO()
            Image.new("RGB", (20,20), "red").save(image, "JPEG")
            self.assertEqual(add(wedding, hold=None), ("UTHM-00001", True))
            add(wedding, image.getvalue(), hold=None)
            add(standard, image.getvalue(), hold=None)
            wedding = PhotoStore(first)
            self.assertEqual(wedding.search({})["hero"], "as-film")
            self.assertEqual(standard.search({})["hero"], "default")
            self.assertTrue(wedding.search({},operator=True)["auto_publish"])
            self.assertEqual([photo["code"] for photo in wedding.search({})["photos"]], ["UTHM-00002"])
            self.assertEqual(standard.search({})["total"], 0)
            wedding.set_auto_publish(False)
            self.assertEqual(wedding.search({})["total"], 1)

    def test_manage_and_reimport(self):
        with TemporaryDirectory() as folder:
            store = PhotoStore(folder)
            add(store,hold=True)
            self.assertEqual(store.search({})["total"],0)
            self.assertIsNone(store.photo_media(1,"preview"))
            edit = dict(ids=[1],prefix="ABC",session="petang",zone="lobi",captured="2026-05-02T14:20")
            codes = store.manage(dict(edit,action="preview"))["codes"]
            self.assertEqual(codes,["ABC-00001"])
            with self.assertRaises(ValueError):
                store.manage(dict(edit,action="edit",codes=[]))
            store.manage(dict(edit,action="edit",codes=codes))
            store.manage(dict(ids=[1],action="publish"))
            self.assertEqual(store.search({"q":"ABC-00001","hour":"14"})["total"],1)
            path,_ = store.photo_media(1,"original")
            with closing(store.connect()) as db, db:
                db.execute("INSERT INTO faces VALUES(1,?)",(b"fixture",))
            store.manage(dict(ids=[1],action="delete"))
            self.assertFalse(path.parent.exists())
            with closing(store.connect()) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM faces").fetchone()[0],0)
            self.assertEqual(add(PhotoStore(folder)),("UTHM-00002",False))
            self.assertIsNone(store.photo_media(1,"original"))

    @unittest.skipUnless(os.getenv("QR_TEST_PORTRAIT"),"Windows AI portrait integration fixture")
    def test_face_search_and_retouch(self):
        from PIL import Image, ImageOps
        from photo_ai import PhotoAI
        from setup_ai import MODEL
        with TemporaryDirectory() as folder:
            store = PhotoStore(folder)
            ai = PhotoAI(store, MODEL)
            with Image.open(os.environ["QR_TEST_PORTRAIT"]) as img:
                photo, selfie = BytesIO(), BytesIO()
                img.convert("RGB").save(photo,"JPEG")
                ImageOps.mirror(img.crop((140,38,310,208)).convert("RGB")).save(selfie,"JPEG")
            add(store,photo.getvalue())
            self.assertTrue(ai.index_one())
            self.assertEqual(ai.search(selfie.getvalue())["ids"],[1])
            ai.retouch(1)
            store.manage(dict(ids=[1],action="retouch"))
            self.assertNotEqual(store.photo_media(1,"original")[0].read_bytes(),photo.getvalue())
            store.manage(dict(ids=[1],action="hold"))
            self.assertEqual(ai.search(selfie.getvalue())["ids"],[])
