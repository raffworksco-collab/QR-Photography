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
from photo_store import PhotoStore
from photo_ai import PhotoAI
from setup_ai import MODEL


def main():
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")
    if sys.stdout is None:
        sys.stdout = sys.stderr
    if "--check-build" in sys.argv:
        with TemporaryDirectory() as directory:
            ai = PhotoAI(PhotoStore(directory), MODEL)
            assert (GALLERY / "admin.html").is_file()
            if len(sys.argv) > 2:
                assert len(ai.analyze(ai.read(sys.argv[-1]))[0]) == 1
        return
    root = tk.Tk()
    root.withdraw()
    folder = filedialog.askdirectory(parent=root, title="Pilih folder data galeri event")
    if not folder:
        return
    try:
        edge = next((path for key in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")
                     if (path := Path(os.environ.get(key, "")) / "Microsoft/Edge/Application/msedge.exe").is_file()), None)
        if edge is None:
            raise ValueError("Microsoft Edge diperlukan untuk window operator.")
        with ThreadingHTTPServer((detect_ip(), 0), partial(GalleryHandler, directory=str(GALLERY))) as server:
            ip, port = server.server_address
            server.origin = f"http://{ip}:{port}"
            server.event_qr = qr_svg(server.origin + "/?via=qr")
            server.photos = PhotoStore(folder)
            server.ai = PhotoAI(server.photos, MODEL)
            server.selfie_slot = BoundedSemaphore(1)
            server.ai.start()
            Thread(target=server.serve_forever, daemon=True).start()
            with TemporaryDirectory(ignore_cleanup_errors=True) as profile:
                subprocess.run([str(edge), "--user-data-dir="+profile, "--no-first-run",
                                "--disable-background-mode", "--app="+server.origin+"/admin.html"], check=True)
    except Exception as error:
        messagebox.showerror("QR Photography", str(error), parent=root)
    finally:
        root.destroy()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        if "--check-build" in sys.argv:
            import traceback
            Path("build-error.log").write_text(traceback.format_exc(), encoding="utf-8")
            sys.exit(1)
        raise
