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

APP = "co.raffworks.qrphoto"


def adb(*args):
    return subprocess.check_output(["adb",*args],text=True).strip()


def screen():
    adb("shell","uiautomator","dump","/sdcard/window.xml")
    return ET.fromstring(adb("shell","cat","/sdcard/window.xml"))


def wait_for(check):
    for _ in range(35):
        result = check()
        if result:
            return result
        time.sleep(1)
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
    dest="files/"+event
    adb("push","tests/fixture.jpg","/data/local/tmp/sender.jpg")
    adb("shell",f"run-as {APP} mkdir -p {dest}")
    for i in range(2):
        subprocess.run(["adb","shell",f"cat /data/local/tmp/sender.jpg | run-as {APP} sh -c 'cat > {dest}/{i}.jpg'"],check=True)
    adb("shell","am","force-stop",APP)
    Thread(target=server.serve_forever,daemon=True).start()
    try:
        pair(server.server_port)
        wait_for(lambda: photos.search({},operator=True)["total"]==1)
        wait_for(lambda: not adb("shell",f"run-as {APP} ls {dest}"))
        assert photos.search({})["total"]==0
        assert any("UTHM-00001" in n.get("text","") for n in screen().iter("node"))
    finally:
        server.shutdown()
        server.server_close()
