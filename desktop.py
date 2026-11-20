"""Windows operator window and LAN gallery host."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import BoundedSemaphore, Thread
from tempfile import TemporaryDirectory
import os
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, messagebox

from start_local import GalleryHandler, GALLERY, detect_ip, qr_svg
from event_link import start_link
from photo_store import PhotoStore
from photo_ai import PhotoAI
from setup_ai import MODEL


def start_gallery(folder, address):
    photos = PhotoStore(folder)
    ai = PhotoAI(photos, MODEL)
    server = ThreadingHTTPServer((address, 0), partial(GalleryHandler, directory=str(GALLERY)))
    try:
        server.origin = f"http://{address}:{server.server_port}"
        server.event_qr = qr_svg(server.origin + "/?via=qr")
        server.photos = photos
        server.ai = ai
        server.selfie_slot = BoundedSemaphore(1)
        ai.start()
        Thread(target=server.serve_forever, daemon=True).start()
        return server
    except Exception:
        server.server_close()
        raise


def main():
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")
    if sys.stdout is None:
        sys.stdout = sys.stderr
    if "--check-build" in sys.argv:
        with TemporaryDirectory() as directory:
            from urllib.request import urlopen
            server = start_gallery(directory, "127.0.0.1")
            try:
                for route in ("/admin.html", "/api/photos", "/event-qr.svg"):
                    with urlopen(server.origin + route, timeout=5) as response:
                        assert response.status == 200
                if len(sys.argv) > 2:
                    assert len(server.ai.analyze(server.ai.read(sys.argv[-1]))[0]) == 1
            finally:
                server.shutdown()
                server.server_close()
        return
    root = tk.Tk()
    from tkinter import ttk
    root.title("QR Photography")
    root.minsize(520, 210)
    panel = ttk.Frame(root, padding=20)
    panel.pack(fill="both", expand=True)
    panel.columnconfigure(0, weight=1)
    folder = tk.StringVar()
    status = tk.StringVar(value="Pilih folder data untuk acara ini.")
    server = None

    def browse():
        selected = filedialog.askdirectory(parent=root, title="Folder data galeri")
        if selected:
            folder.set(selected)

    def show_status():
        connected = server.gateway_online
        status.set(("Gateway tersambung" if connected else "Gateway sedang menyambung…")+"\nLAN · "+server.origin)
        root.after(2000, show_status)

    def launch():
        nonlocal server
        try:
            edge = next((path for key in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")
                         if (path := Path(os.environ.get(key, "")) / "Microsoft/Edge/Application/msedge.exe").is_file()), None)
            if edge is None:
                raise ValueError("Microsoft Edge diperlukan untuk panel operator.")
            if server is None:
                path = Path(folder.get().strip())
                if not folder.get().strip() or not path.is_absolute() or not path.is_dir():
                    raise ValueError("Pilih folder sedia ada atau masukkan path penuh.")
                status.set("Memulakan galeri dan AI…")
                root.update_idletasks()
                server = start_gallery(path, detect_ip())
                start_link(server)
                show_status()
                entry.configure(state="readonly")
                picker.configure(state="disabled")
                action.configure(text="Buka panel operator")
            subprocess.Popen([str(edge), "--app="+server.origin+"/admin.html"])
            root.iconify()
            status.set("Galeri aktif · "+server.origin+"\nBiarkan aplikasi ini terbuka sepanjang event.")
        except Exception as error:
            status.set(str(error))

    ttk.Label(panel,text="Folder galeri event").grid(row=0,column=0,sticky="w")
    entry = ttk.Entry(panel,textvariable=folder,width=48)
    entry.grid(row=1,column=0,sticky="ew",pady=8)
    picker = ttk.Button(panel,text="Pilih folder…",command=browse)
    picker.grid(row=1,column=1,padx=(8,0))
    action = ttk.Button(panel,text="Mulakan galeri",command=launch)
    action.grid(row=2,column=0,sticky="w")
    ttk.Label(panel,textvariable=status,wraplength=470).grid(row=3,column=0,columnspan=2,sticky="w",pady=12)
    entry.focus()
    try:
        root.mainloop()
    finally:
        if server:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        if "--check-build" in sys.argv:
            import traceback
            Path("build-error.log").write_text(traceback.format_exc(), encoding="utf-8")
            sys.exit(1)
        raise
