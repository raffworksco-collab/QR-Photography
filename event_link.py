import guest_features
import asyncio
import hashlib
import json
import re
import secrets
from contextlib import closing
from pathlib import Path
from threading import Event, Thread
from urllib.parse import parse_qsl

from primary import GATEWAY, primary_headers, setup_owner
import aiohttp



def event_secret(store):
    with closing(store.connect()) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS relay_identity(id INTEGER PRIMARY KEY, secret TEXT NOT NULL)")
        db.execute("INSERT OR IGNORE INTO relay_identity VALUES(1,?)",(secrets.token_hex(32),))
        return db.execute("SELECT secret FROM relay_identity WHERE id=1").fetchone()[0]


def dispatch(server, command, body):
    path = command["path"]
    status, filename = 200, ""
    if path == "api/photos":
        result = server.photos.search(dict(parse_qsl(command["query"],keep_blank_values=True)))
        result["banner"]=guest_features.preferences(server.photos)
        result["event_name"] = getattr(server, "event_name", "")
        data = json.dumps(result).encode()
    elif path == "guest-cover.jpg":
        data=guest_features.cover(server.photos) or b""
        status=200 if data else 404
    elif path == "event-qr.svg":
        data = server.event_qr
    elif path in ("api/selfie","api/guest-upload"):
        try:
            data = json.dumps((guest_features.submit(server,body) if path=="api/guest-upload" else guest_features.search(server,body,public=True,only=command.get("retry","")))).encode()
        except (ValueError,OSError) as exc:
            status,data = 400,json.dumps({"error":str(exc)}).encode()
    elif m := re.fullmatch(r"media/(\d{1,12})/(thumb|preview|original)\.jpg",path):
        item = server.photos.photo_media(int(m[1]),m[2])
        if item and item[0].is_file():
            data = item[0].read_bytes()
            filename = item[1]+".jpg"
        else:
            status,data = 404,b""
    else:
        status,data = 404,b""
    return json.dumps({"status":status,"filename":filename}).encode()+b"\n"+data


async def relay(server, secret, gateway):
    async with aiohttp.ClientSession() as client:
        delay = 1
        while True:
            try:
                async with client.ws_connect(gateway+"/host",headers={"Authorization":"Bearer "+secret, **primary_headers(hashlib.sha256(secret.encode()).hexdigest())},
                                             heartbeat=20,max_msg_size=4_100_000) as ws:
                    server.gateway_online = True
                    server.gateway_state = "online"
                    delay = 1
                    async for msg in ws:
                        if msg.type != aiohttp.WSMsgType.TEXT:
                            break
                        cmd = json.loads(msg.data)
                        body = await ws.receive_bytes() if cmd["path"] in ("api/selfie","api/guest-upload") else b""
                        await ws.send_bytes(await asyncio.to_thread(dispatch,server,cmd,body))
            except (aiohttp.ClientError,OSError,ValueError,TimeoutError):
                pass
            finally:
                server.gateway_online = False
                server.gateway_state = "reconnecting"
            await asyncio.sleep(delay)
            delay = min(20, delay*2)


def start_link(server):
    from start_local import qr_svg
    secret = event_secret(server.photos)
    setup_owner(secret)
    server.public_url = GATEWAY+"/e/"+hashlib.sha256(secret.encode()).hexdigest()+"/"
    server.event_qr = qr_svg(server.public_url)
    server.gateway_online = False
    server.gateway_state = "connecting"
    stopped = Event()

    async def run():
        task = asyncio.create_task(relay(server, secret, GATEWAY))
        while not stopped.is_set() and not task.done():
            await asyncio.sleep(.2)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    worker=Thread(target=lambda: asyncio.run(run()),daemon=True)
    def stop():
        stopped.set()
        worker.join()
    server.stop_relay=stop
    worker.start()
