"""Windows operator window and LAN gallery host."""
from functools import partial
from pathlib import Path
from threading import BoundedSemaphore, Thread
from tempfile import TemporaryDirectory
import json
import os
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog

from start_local import GalleryServer, GalleryHandler, GALLERY, detect_ip, qr_svg
from event_link import start_link
from photo_store import PhotoStore
from photo_ai import PhotoAI
from setup_ai import MODEL


def start_gallery(folder, address, port=0, event_name="", hero=None):
    photos = PhotoStore(folder)
    if hero is not None:
        photos.set_hero(hero)
    ai = PhotoAI(photos, MODEL)
    server = GalleryServer((address, port), partial(GalleryHandler, directory=str(GALLERY)))
    try:
        server.origin = f"http://{address}:{server.server_port}"
        server.event_qr = qr_svg(server.origin + "/?via=qr")
        server.photos = photos
        server.event_name = event_name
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
    EventDesk().run()


class EventDesk:
    def __init__(self):
        from tkinter import ttk
        self.root = tk.Tk()
        self.root.title("QR Photography · Event")
        self.root.geometry("920x580")
        self.root.minsize(720, 475)
        if sys.platform == "win32":
            self.root.state("zoomed")
            icon = GALLERY / "assets" / "mark.ico"
            if icon.is_file():
                self.root.iconbitmap(str(icon))
        self.root.configure(bg="#eff4f0")
        self.path = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "QRPhotography" / "events.json"
        if self.path.exists():
            self.events = json.loads(self.path.read_text(encoding="utf-8"))
        else:
            self.events = {}
        self.servers = {}
        self.address = None
        self.status = tk.StringVar(value="Pilih Event baharu untuk mula, atau pilih event sedia ada dan buka panel.")
        banner = tk.Frame(self.root, bg="#123b31", padx=28, pady=20)
        banner.pack(fill="x")
        tk.Label(banner, text="QR PHOTOGRAPHY", fg="#a7d9bd", bg="#123b31",
                 font=("Segoe UI", 10, "bold")).pack(anchor="w")
        tk.Label(banner, text="Senarai event", fg="white", bg="#123b31",
                 font=("Segoe UI", 26, "bold")).pack(anchor="w")
        content = tk.Frame(self.root, bg="#eff4f0", padx=28, pady=16)
        content.pack(fill="both", expand=True)
        self.content = content
        self.theme_path = self.path.with_name("theme.txt")
        self.dark = self.read_theme() == "dark"
        self.theme_text = tk.StringVar()
        ttk.Button(banner, textvariable=self.theme_text, command=self.toggle_theme).place(relx=1, x=-12, y=5, anchor="ne")
        style = ttk.Style(self.root)
        style.theme_use("clam")
        self.style = style
        style.configure("Treeview", rowheight=38, font=("Segoe UI", 10))
        style.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"))
        style.configure("TButton", padding=9, font=("Segoe UI", 10))
        self.table = ttk.Treeview(content, columns=("state", "folder"), show="tree headings", selectmode="browse")
        for column, title, width in (("#0","Event",230),("state","Status",155),("folder","Folder galeri",385)):
            self.table.heading(column, text=title, anchor="w")
            self.table.column(column, width=width)
        self.table.pack(fill="both", expand=True)
        self.table.bind("<Double-1>", lambda _: self.open_selected())
        actions = ttk.Frame(content)
        actions.pack(fill="x", pady=(14, 0))
        for label, action in (("Buka panel event", self.open_selected), ("Event baharu", lambda: self.add(True)),
                              ("Daftar folder lama", lambda: self.add(False)), ("Hentikan event", self.stop_selected)):
            ttk.Button(actions, text=label, command=action).pack(side="left", padx=(0,8))
        self.footer = tk.Label(content, textvariable=self.status, anchor="w", bg="#eff4f0", fg="#124635",
                 font=("Segoe UI",10), wraplength=650, justify="left")
        self.footer.pack(fill="x", pady=(12, 0))
        self.apply_theme()
        self.paint()

    def read_theme(self):
        try:
            return self.theme_path.read_text(encoding="utf-8").strip()
        except OSError:
            return "light"

    def write_theme(self, value):
        self.theme_path.parent.mkdir(parents=True, exist_ok=True)
        self.theme_path.write_text(value, encoding="utf-8")

    def toggle_theme(self):
        self.dark = not self.dark
        self.write_theme("dark" if self.dark else "light")
        self.apply_theme()

    def apply_theme(self):
        bg, panel, ink = ("#161e1b", "#212c27", "#e1eee7") if self.dark else ("#eff4f0", "#ffffff", "#163c30")
        self.root.configure(bg=bg)
        self.content.configure(bg=bg)
        self.footer.configure(bg=bg, fg=ink)
        self.style.configure("Treeview", background=panel, fieldbackground=panel, foreground=ink)
        self.style.configure("Treeview.Heading", background=bg, foreground=ink)
        self.style.configure("TButton", background=panel, foreground=ink)
        self.style.map("TButton", background=[("active", "#b9e8d0")], foreground=[("active", "#143b2e")])
        self.style.configure("TFrame", background=bg)
        self.theme_text.set("Tema Cerah" if self.dark else "Tema Gelap")

    def active_events(self):
        return [{"name":server.event_name, "origin":server.origin, "internet":server.gateway_online}
                for server in self.servers.copy().values()]

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps(self.events, ensure_ascii=False), encoding="utf-8")
        temp.replace(self.path)

    def paint(self):
        for folder, event in self.events.items():
            server = self.servers.get(folder)
            state = "Offline"
            if server:
                state = {
                    "online": "Live · LAN + Internet",
                    "connecting": "Live · LAN, sedang sambung",
                    "reconnecting": "Live · LAN, cuba sambung semula",
                }.get(getattr(server, "gateway_state", "lan"), "Live · LAN")
            if self.table.exists(folder):
                self.table.set(folder, "state", state)
            else:
                self.table.insert("", "end", iid=folder, text=event["name"], values=(state,folder))

    def tick(self):
        dark = self.read_theme() == "dark"
        if dark != self.dark:
            self.dark = dark
            self.apply_theme()
        self.paint()
        self.root.after(1500,self.tick)

    def choose_hero(self):
        from tkinter import ttk
        dialog = tk.Toplevel(self.root)
        dialog.title("Pilih hero galeri tetamu")
        dialog.transient(self.root)
        dialog.resizable(False, False)
        frame = ttk.Frame(dialog, padding=22)
        frame.pack()
        option = tk.StringVar(value="default")
        result = None

        def confirm():
            nonlocal result
            result = option.get()
            dialog.destroy()

        ttk.Label(frame, text="Hero galeri tetamu", style="TLabel",
                  font=("Segoe UI", 14, "bold")).pack(anchor="w", pady=(0, 10))
        for text, value in (("Hero sedia ada", "default"), ("AS Film Studio", "as-film")):
            ttk.Radiobutton(frame, text=text, variable=option, value=value).pack(anchor="w", pady=5)
        ttk.Button(frame, text="Teruskan", command=confirm).pack(anchor="e", pady=(12, 0))
        dialog.bind("<Escape>", lambda _: dialog.destroy())
        dialog.grab_set()
        self.root.wait_window(dialog)
        return result

    def add(self, create):
        name = simpledialog.askstring("Event baharu" if create else "Daftar event",
                                      "Nama event", parent=self.root)
        if not name or not name.strip():
            return
        name = name.strip()[:70]
        chosen = filedialog.askdirectory(parent=self.root, title="Pilih lokasi induk" if create else "Pilih folder galeri lama")
        if not chosen:
            return
        folder = Path(chosen).resolve()
        hero = None
        if create:
            hero = self.choose_hero()
            if hero is None:
                return
            import re
            folder /= re.sub(r'[^\w -]', '', name).strip() or "Event"
            try:
                folder.mkdir()
            except OSError as error:
                self.status.set(f"Gagal cipta folder: {error}")
                return
        key = str(folder)
        if key not in self.events:
            self.events[key] = {"name":name,"port":0,"hero":hero}
            self.save()
        self.paint()
        self.table.selection_set(key)
        self.status.set(f"{self.events[key]['name']} tersedia. Tekan Buka panel event.")

    def open_selected(self):
        selected = self.table.selection()
        if not selected:
            self.status.set("Pilih satu event dahulu.")
            return
        folder = selected[0]
        event = self.events[folder]
        try:
            if folder not in self.servers:
                if not Path(folder).is_dir():
                    raise ValueError("Folder event tidak dijumpai.")
                self.address = self.address if self.servers else detect_ip()
                try:
                    server = start_gallery(folder,self.address,event["port"],event["name"],event.get("hero"))
                except OSError:
                    if not event["port"]:
                        raise
                    server = start_gallery(folder,self.address,0,event["name"],event.get("hero"))
                try:
                    start_link(server)
                except Exception:
                    close_gallery(server)
                    raise
                server.operator_events = self.active_events
                server.read_theme = self.read_theme
                server.write_theme = self.write_theme
                self.servers[folder] = server
                event["port"] = server.server_port
                self.save()
                self.paint()
            server = self.servers[folder]
            edge = next((path for key in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")
                         if (path := Path(os.environ.get(key, "")) / "Microsoft/Edge/Application/msedge.exe").is_file()), None)
            if edge is None:
                import webbrowser
                webbrowser.open(server.origin+"/admin.html")
            else:
                subprocess.Popen([str(edge), "--start-maximized", "--app="+server.origin+"/admin.html"])
            self.status.set(f"{event['name']} · {server.origin}")
        except Exception as error:
            self.status.set(str(error))

    def stop_selected(self):
        selected = self.table.selection()
        if selected and selected[0] in self.servers:
            folder = selected[0]
            if messagebox.askyesno("Hentikan event","Galeri dan upload event ini akan offline. Teruskan?",parent=self.root):
                close_gallery(self.servers.pop(folder))
                self.paint()

    def run(self):
        self.tick()
        try:
            self.root.mainloop()
        finally:
            for server in self.servers.values():
                close_gallery(server)


def close_gallery(server):
    if hasattr(server,"stop_relay"):
        server.stop_relay()
    server.shutdown()
    server.server_close()
    server.ai.stopped.set()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        if "--check-build" in sys.argv:
            import traceback
            Path("build-error.log").write_text(traceback.format_exc(), encoding="utf-8")
            sys.exit(1)
        raise
