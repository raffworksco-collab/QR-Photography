import asyncio
from contextlib import suppress
import hashlib
import os
import secrets
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from aiohttp import ClientSession, web
from event_link import GATEWAY, event_secret, relay
from gateway import app
from photo_store import PhotoStore
from test_lan import JPEG


class RelayTests(unittest.IsolatedAsyncioTestCase):
    async def exercise(self, base):
        async with ClientSession() as client, client.get(base+"/health") as response:
            self.assertEqual((await response.json())["gateway"], "online")
        async with ClientSession() as client:
            with TemporaryDirectory() as folder:
                store = PhotoStore(folder)
                store.import_photo(dict.fromkeys(("original","preview","thumb"),JPEG),"pagi","lobi","2026-11-20T10:30")
                secret = event_secret(store)
                event = hashlib.sha256(secret.encode()).hexdigest()
                url = base+"/e/"+event+"/"
                server = SimpleNamespace(photos=store,event_qr=b"<svg/>")
                for attempt in range(2):
                    self.assertEqual(event_secret(PhotoStore(folder)),secret)
                    task = asyncio.create_task(relay(server,secret,base))
                    try:
                        for _ in range(100):
                            async with client.get(url+"health") as r:
                                if (await r.json())["gallery"]=="online":
                                    break
                            await asyncio.sleep(.15)
                        async with client.get(url) as r:
                            self.assertEqual(r.status,200)
                            self.assertIn("hero-studio-logo",await r.text())
                        async with client.get(url+"assets/as-film-studio.jpg") as r:
                            self.assertEqual(r.status,200)
                            self.assertTrue((await r.read()).startswith(b"\xff\xd8\xff"))
                        async with client.get(url+"api/photos") as r:
                            self.assertEqual((await r.json())["total"],1)
                        async with client.get(url+"media/1/original.jpg") as r:
                            self.assertEqual(await r.read(),JPEG)
                        async with client.get(url+"api/operator") as r:
                            self.assertEqual(r.status,404)
                    finally:
                        task.cancel()
                        with suppress(asyncio.CancelledError):
                            await task
                    for _ in range(30):
                        async with client.get(url+"health") as r:
                            if (await r.json())["gallery"]=="offline":
                                break
                        await asyncio.sleep(.15)
                    async with client.get(url) as r:
                        self.assertEqual(r.status,503)

    async def test_local(self):
        runner = web.AppRunner(app())
        await runner.setup()
        site = web.TCPSite(runner,"127.0.0.1",0)
        await site.start()
        try:
            await self.exercise("http://127.0.0.1:"+str(runner.addresses[0][1]))
        finally:
            await runner.cleanup()

    @unittest.skipUnless(os.getenv("QR_LIVE_TEST"),"explicit live pilot check")
    async def test_live(self):
        await self.exercise(GATEWAY)
