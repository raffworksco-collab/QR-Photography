import hashlib
from unittest.mock import patch
from unittest import IsolatedAsyncioTestCase

from aiohttp.test_utils import TestClient, TestServer
from gateway import app


class PrimaryGalleryTests(IsolatedAsyncioTestCase):
    async def test_two_events_and_reconnect(self):
        secrets = ["1"*64, "2"*64]
        events = [hashlib.sha256(key.encode()).hexdigest() for key in secrets]
        owner = {"Authorization":"Bearer owner"}
        with patch("gateway.is_owner", side_effect=lambda value: value == "owner"):
            async with TestClient(TestServer(app())) as client:
                sockets = []
                for key, event in zip(secrets, events):
                    sockets.append(await client.ws_connect("/host", headers={"Authorization":"Bearer "+key}))
                    self.assertEqual((await client.post("/primary/"+event)).status,403)
                    self.assertEqual((await client.post("/primary/"+event,headers=owner)).status,204)
                    response = await client.get("/",allow_redirects=False)
                    self.assertEqual(response.status,302)
                    self.assertEqual(response.headers["Location"],"/e/"+event+"/")
                self.assertEqual((await client.get("/e/"+events[0]+"/")).status,200)
                await sockets[1].close()
                self.assertEqual((await client.get("/")).status,503)
                ws = await client.ws_connect("/host",headers={"Authorization":"Bearer "+secrets[1],"X-Primary-Owner":"owner"})
                self.assertEqual((await client.get("/",allow_redirects=False)).headers["Location"],"/e/"+events[1]+"/")
                await ws.close()
                await sockets[0].close()
