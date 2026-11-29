"""Public event relay. Only guest operations are dispatched to event hosts."""
import asyncio
import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from primary import is_owner
from aiohttp import web, WSMsgType

ROOT = Path(__file__).resolve().parent / "gallery"
HOSTS = {}
TRANSFER = asyncio.Semaphore(2)
MAX_REPLY = 45 * 1024 * 1024
STATIC = {"": "index.html", "index.html":"index.html", "styles.css":"styles.css", "gallery.js":"gallery.js"}
STATIC.update({name:name for name in ("identity.js","edition.css","studio.css","guest.css","submission.js")})
MEDIA = re.compile(r"media/[0-9]{1,12}/(?:thumb|preview|original)\.jpg")


@dataclass
class Host:
    socket: web.WebSocketResponse
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    reply: object = None


async def health(req):
    event = req.match_info.get("event") or req.query.get("event")
    online = event in HOSTS if event else bool(HOSTS)
    return web.json_response({"version":"0.1.12","revision":os.environ.get("RENDER_GIT_COMMIT","local")[:8],"gateway":"online","gallery":"online" if online else "offline"},
                             headers={"Cache-Control":"no-store"})


async def root(req):
    event = req.app["primary"]["event"]
    if event and event in HOSTS:
        raise web.HTTPFound("/e/"+event+"/", headers={"Cache-Control":"no-store"})
    return web.Response(text="Galeri utama belum tersedia. Cuba semula sebentar lagi.",
                        headers={"Cache-Control":"no-store","Retry-After":"10"}, status=503)


async def choose_primary(req):
    auth = req.headers.get("Authorization","")
    if not auth.startswith("Bearer ") or not is_owner(auth[7:]):
        raise web.HTTPForbidden()
    event = req.match_info["event"]
    if event not in HOSTS:
        raise web.HTTPConflict()
    req.app["primary"]["event"] = event
    return web.Response(status=204)


async def connect(req):
    secret = req.headers.get("Authorization","").removeprefix("Bearer ")
    if not re.fullmatch("[0-9a-f]{64}",secret):
        raise web.HTTPUnauthorized()
    event = hashlib.sha256(secret.encode()).hexdigest()
    if event not in HOSTS and len(HOSTS) >= 32:
        raise web.HTTPServiceUnavailable()
    ws = web.WebSocketResponse(heartbeat=20,max_msg_size=MAX_REPLY+2048,compress=False)
    await ws.prepare(req)
    host = Host(ws)
    previous = HOSTS.get(event)
    HOSTS[event] = host
    if is_owner(req.headers.get("X-Primary-Owner","")):
        req.app["primary"]["event"] = event
    if previous:
        await previous.socket.close()
    try:
        async for msg in ws:
            if msg.type == WSMsgType.BINARY and host.reply and not host.reply.done():
                host.reply.set_result(msg.data)
            else:
                break
    finally:
        if HOSTS.get(event) is host:
            HOSTS.pop(event)
        if host.reply and not host.reply.done():
            host.reply.set_exception(ConnectionError())
        await ws.close()
    return ws


async def gallery(req):
    event, path = req.match_info["event"], req.match_info["path"]
    host = HOSTS.get(event)
    if not host:
        return web.Response(status=503,text="Event offline. Try again when the host reconnects.",
                            headers={"Cache-Control":"no-store","Retry-After":"10"})
    if req.method == "GET":
        if path in STATIC:
            return web.FileResponse(ROOT / STATIC[path])
        if re.fullmatch(r"assets/[\w.-]+",path) and (ROOT/path).is_file():
            return web.FileResponse(ROOT/path)
        if path not in ("api/photos","event-qr.svg","guest-cover.jpg") and not MEDIA.fullmatch(path):
            raise web.HTTPNotFound()
    elif not (req.method=="POST" and path in ("api/selfie","api/guest-upload") and req.content_type=="image/jpeg"):
        raise web.HTTPNotFound()
    body = await req.read()
    query = req.query_string if path=="api/photos" else ""
    try:
        async with asyncio.timeout(100), TRANSFER, host.lock:
            if HOSTS.get(event) is not host:
                raise ConnectionError()
            host.reply = asyncio.get_running_loop().create_future()
            try:
                await host.socket.send_str(json.dumps({"path":path,"query":query,"retry":req.headers.get("X-Retry-Event","")[:160]}))
                if path in ("api/selfie","api/guest-upload"):
                    await host.socket.send_bytes(body)
                raw = await asyncio.wait_for(host.reply,80)
            except BaseException:
                await host.socket.close()
                raise
            finally:
                host.reply = None
        header, payload = raw.split(b"\n",1)
        meta = json.loads(header)
        mime = {"api/photos":"application/json","api/guest-upload":"application/json","api/selfie":"application/json","event-qr.svg":"image/svg+xml"}.get(path,"image/jpeg")
        headers = {"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"}
        if path.endswith("/original.jpg") and re.fullmatch(r'[A-Z0-9-]+\.jpg',meta.get("filename","")):
            headers["Content-Disposition"] = 'attachment; filename="'+meta["filename"]+'"'
        return web.Response(body=payload,content_type=mime,status=int(meta["status"]),headers=headers)
    except (TimeoutError,ConnectionError,ValueError):
        raise web.HTTPServiceUnavailable(text="Event host unavailable. Try again.") from None


def app():
    service = web.Application(client_max_size=4_000_000)
    service["primary"] = {"event":None}
    service.router.add_get("/",root)
    service.router.add_post("/primary/{event:[0-9a-f]{64}}",choose_primary)
    service.router.add_get("/health", health)
    service.router.add_get("/host", connect)
    service.router.add_get("/e/{event:[0-9a-f]{64}}/health",health)
    service.router.add_route("*","/e/{event:[0-9a-f]{64}}/{path:.*}",gallery)
    return service


if __name__=="__main__":
    web.run_app(app(),port=int(os.environ.get("PORT",10000)),access_log=None)
