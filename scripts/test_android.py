"""Verify event pairing and durable retry with the installed APK on a Wi-Fi emulator."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from photo_store import PhotoStore
from start_local import GalleryHandler, GALLERY

APP = "co.raffworks.qrphoto.pilot"


def adb(*args):
    return subprocess.check_output(["adb",*args],text=True).strip()


def screen():
    for _ in range(6):
        adb("shell","rm","-f","/sdcard/window.xml")
        adb("shell","uiautomator","dump","/sdcard/window.xml")
        try:
            return ET.fromstring(adb("shell","cat","/sdcard/window.xml"))
        except (subprocess.CalledProcessError,ET.ParseError):
            time.sleep(.4)
    raise AssertionError("Android accessibility tree unavailable")


def wait_for(check):
    for _ in range(35):
        result = check()
        if result:
            return result
        time.sleep(1)
    print("Visible UI",[(n.get("text"),n.get("content-desc")) for n in screen().iter("node") if n.get("text") or n.get("content-desc")],flush=True)
    print(adb("logcat","-d","-s","AndroidRuntime:E","ActivityTaskManager:I","CameraInstance:D")[-7000:],flush=True)
    raise AssertionError("Android transfer did not reach expected state")


with TemporaryDirectory() as folder:
    photos = PhotoStore(folder)
    event, key = "a"*32, "b"*64
    with photos.connect() as db:
        db.execute("CREATE TABLE photographer(id INTEGER PRIMARY KEY,event TEXT,token TEXT,prefix TEXT,session TEXT,zone TEXT)")
        db.execute("INSERT INTO photographer VALUES(1,?,?,?,?,?)",(event,key,"UTHM","pagi","lobi"))
    server = ThreadingHTTPServer(("127.0.0.1",0),partial(GalleryHandler,directory=str(GALLERY)))
    server.photos=photos
    # Start with an unreachable address, then re-pair the same gallery on its live port.
    def pair(port):
        link=f"qrphoto://pair/{event}?host=http%3A%2F%2F10.0.2.2%3A{port}&key={key}"
        adb("shell",f"am start -a android.intent.action.VIEW -d '{link}' {APP}")
        def button():
            return next((n.get("bounds") for n in screen().iter("node") if n.get("resource-id")=="android:id/button1"),None)
        x,y,r,b=map(int,re.findall(r"\d+",wait_for(button)))
        adb("shell","input","tap",str((x+r)//2),str((y+b)//2))
        time.sleep(1)
    pair(1)
    def find_node(label):
        return next((n.get("bounds") for n in screen().iter("node")
                     if label in (n.get("text"), n.get("content-desc")) or (n.get("content-desc") or "").startswith(label+",")),None)

    def tap(label):
        x,y,r,b=map(int,re.findall(r"\d+",wait_for(lambda: find_node(label))))
        adb("shell","input","tap",str((x+r)//2),str((y+b)//2))

    adb("shell","pm","grant",APP,"android.permission.CAMERA")
    tap("Scan QR / tukar event")
    wait_for(lambda: "CaptureActivity" in adb("shell","dumpsys","activity","activities"))
    adb("shell","input","keyevent","4")
    # Insert through MediaStore so DocumentsUI has an openable, indexed image.
    adb("shell","content","insert","--uri","content://media/external/images/media",
                  "--bind","_display_name:s:qr-pilot.jpg","--bind","mime_type:s:image/jpeg",
                  "--bind","relative_path:s:Pictures/QRTest/")
    # The content CLI on older Android does not print the URI after insertion.
    row=adb("shell","content","query","--uri","content://media/external/images/media",
            "--projection","_id:_display_name")
    photo_id=re.search(r"_id=(\d+), _display_name=qr-pilot.jpg",row).group(1)
    photo_uri="content://media/external/images/media/"+photo_id
    subprocess.run(["adb","shell","content","write","--uri",photo_uri],
                   input=Path("tests/fixture.jpg").read_bytes(),check=True)
    tap("Pilih JPG telefon")
    if not find_node("qr-pilot.jpg"):
        tap("Show roots")
        tap("Images")
        if find_node("List view"):
            tap("List view")
        for attempt in range(4):
            if find_node("qr-pilot.jpg"):break
            tap("QRTest")
    if find_node("List view"):
        tap("List view")
    bounds=wait_for(lambda: find_node("qr-pilot.jpg"))
    print("JPG tile",bounds,flush=True)
    tap("qr-pilot.jpg")
    for attempt in range(4):
        tree=screen()
        if any("QR Photographer" in n.get("text","") for n in tree.iter("node")):break
        for node in tree.iter("node"):
            if (node.get("text") or node.get("content-desc") or "").lower() in ("open","select","done"):
                x,y,r,b=map(int,re.findall(r"\d+",node.get("bounds")))
                adb("shell","input","tap",str((x+r)//2),str((y+b)//2))
                break
        else:
            print("Picker",[(n.get("resource-id"),n.get("bounds"),n.get("enabled"),n.get("text"),n.get("content-desc")) for n in tree.iter("node") if n.get("clickable")=="true" or n.get("text")=="qr-pilot.jpg"],flush=True)
            bounds=find_node("qr-pilot.jpg")
            if bounds:
                x,y,r,b=map(int,re.findall(r"\d+",bounds))
                adb("shell","input","tap",str(x+3),str((y+b)//2))
                adb("shell","input","keyevent","66")
    def shown(text):
        return any(text in n.get("text","") for n in screen().iter("node"))
    wait_for(lambda: shown("qr-pilot.jpg") and shown("Menunggu sambungan laptop"))
    dest="files/"+event
    adb("shell","am","force-stop",APP)
    Thread(target=server.serve_forever,daemon=True).start()
    try:
        pair(server.server_port)
        wait_for(lambda: photos.search({},operator=True)["total"]==1)
        wait_for(lambda: not adb("shell",f"run-as {APP} ls {dest}"))
        assert photos.search({})["total"]==0
        wait_for(lambda: shown("Diterima laptop · UTHM-00001") and shown("qr-pilot.jpg"))
    finally:
        server.shutdown()
        server.server_close()
