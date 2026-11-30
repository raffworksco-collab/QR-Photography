"""Windows operator window and LAN gallery host."""
from functools import partial
from pathlib import Path
from threading import BoundedSemaphore, Lock, Thread
from tempfile import TemporaryDirectory
import json
import os
import subprocess
import sys
import tkinter as tk


from start_local import GalleryServer, GalleryHandler, GALLERY, detect_ip, qr_svg
from event_link import start_link
from photo_store import PhotoStore
from photo_ai import PhotoAI
from setup_ai import MODEL


def start_gallery(folder, address, port=0, event_name="", hero=None):
    new_store = not (Path(folder)/"gallery.sqlite").exists()
    photos = PhotoStore(folder)
    if hero is not None and new_store:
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
                self.root.bind("<Map>", self.apply_launcher_icon, add="+")
        self.root.configure(bg="#eff4f0")
        self.path = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "QRPhotography" / "events.json"
        if self.path.exists():
            self.events = json.loads(self.path.read_text(encoding="utf-8"))
        else:
            self.events = {}
        self.save_lock = Lock()
        self.servers = {}
        self.address = None
        self.status = tk.StringVar(value="Create an event or select an existing event to open its desk.")
        self.theme_path = self.path.with_name("theme.txt")
        self.dark = self.read_theme() == "dark"
        self.selected_folder = None
        self.render_key = None
        self.frame = tk.Frame(self.root)
        self.frame.pack(fill="both", expand=True)
        self.apply_theme()
        self.paint()

    def select_event(self, folder, action):
        self.selected_folder = folder
        action()

    def button(self, parent, text, action, primary=False):
        return tk.Button(parent, text=text, command=action, relief="flat", bd=0, cursor="hand2",
                         bg="#16665b" if primary else self.panel, fg="white" if primary else self.ink,
                         activebackground="#b7d8c6", activeforeground="#152b28",
                         padx=16, pady=9, font=("Segoe UI", 10, "bold"))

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
        from tkinter import ttk
        from PIL import Image, ImageOps, ImageTk
        for widget in self.frame.winfo_children():
            widget.destroy()
        bg,self.panel,self.ink = ("#101b1c","#20302f","#eff6ed") if self.dark else ("#ebeae5","#fafaf6","#152e2a")
        self.frame.configure(bg=bg)
        bar=tk.Frame(self.frame,bg="#102627",padx=32,pady=8)
        bar.pack(fill="x")
        self.app_icon=ImageTk.PhotoImage(Image.open(GALLERY/"assets/mark.ico").resize((34,34)))
        tk.Label(bar,image=self.app_icon,bg="#102627").pack(side="left")
        tk.Label(bar,text="QR Photography",bg="#102627",fg="white",font=("Segoe UI",13,"bold")).pack(side="left",padx=10)
        switch=tk.Canvas(bar,width=150,height=38,bg="#102627",highlightthickness=0,cursor="hand2",takefocus=True)
        switch.pack(side="right")
        switch.create_text(3,19,text="Appearance",anchor="w",fill="#edf4f0",font=("Segoe UI",10))
        switch.create_line(92,19,135,19,width=27,capstyle="round",fill="#344a48")
        x=134 if self.dark else 94
        switch.create_oval(x-11,8,x+11,30,fill="#c8b7ff" if self.dark else "#fff1be",outline="")
        for pos,icon in ((94,"☀"),(134,"☾")):
            switch.create_text(pos,18,text=icon,fill="#28333a" if pos==x else "#c4d4cf",font=("Segoe UI Symbol",12))
        for binding in ("<Button-1>","<space>","<Return>"):switch.bind(binding,lambda _:self.toggle_theme())
        self.style_window(self.root)
        cover=tk.Canvas(self.frame,height=240,bg="#143b38",highlightthickness=0)
        cover.pack(fill="x",padx=32,pady=(22,0))
        source=Image.open(GALLERY/"assets/convocation.webp").convert("RGB")
        def draw(event):
            w=max(1,event.width)
            photo=ImageOps.fit(source,(w,240))
            mask=Image.linear_gradient("L").rotate(90).resize((w,240)).point(lambda x: int(220-x*.65))
            photo.paste("#0d2927",(0,0,w,240),mask)
            self.hero_image=ImageTk.PhotoImage(photo)
            cover.delete("art")
            cover.create_image(0,0,anchor="nw",image=self.hero_image,tags="art")
            cover.tag_lower("art")
        cover.bind("<Configure>",draw)
        cover.create_text(28,28,text="WINDOWS OPERATOR",anchor="w",fill="#e4efdb",font=("Segoe UI",10,"bold"))
        cover.create_text(26,100,text="Photography\nworkspace.",anchor="w",fill="white",font=("Georgia",32))
        tools=tk.Frame(cover,bg="#173733")
        self.button(tools,"＋ New event",lambda:self.add(True),True).pack(side="left")
        self.button(tools,"Register event folder",lambda:self.add(False)).pack(side="left",padx=(6,0))
        cover.create_window(28,192,anchor="w",window=tools)
        tk.Label(self.frame,text="Events",bg=bg,fg=self.ink,font=("Georgia",21)).pack(anchor="w",padx=32,pady=(12,5))
        area=tk.Frame(self.frame,bg=bg);area.pack(fill="both",expand=True,padx=32)
        canvas=tk.Canvas(area,bg=bg,highlightthickness=0)
        style=ttk.Style(self.root);style.theme_use("clam")
        style.layout("Studio.Vertical.TScrollbar",[("Vertical.Scrollbar.trough",{"sticky":"ns","children":[("Vertical.Scrollbar.thumb",{"sticky":"nswe"})]})])
        style.configure("Studio.Vertical.TScrollbar",width=8,arrowsize=8,background="#768982",troughcolor=bg,lightcolor=bg,darkcolor=bg,borderwidth=0,relief="flat")
        scroll=ttk.Scrollbar(area,orient="vertical",command=canvas.yview,style="Studio.Vertical.TScrollbar")
        self.root.bind("<MouseWheel>",lambda e:canvas.yview_scroll(-int(e.delta/120),"units"))
        scroll.pack(side="right",fill="y");canvas.pack(side="left",fill="both",expand=True)
        canvas.configure(yscrollcommand=scroll.set)
        self.cards=tk.Frame(canvas,bg=bg)
        window=canvas.create_window(0,0,anchor="nw",window=self.cards)
        canvas.bind("<Configure>",lambda e:canvas.itemconfigure(window,width=e.width))
        self.cards.bind("<Configure>",lambda e:canvas.configure(scrollregion=canvas.bbox("all")))
        self.thumbs={}
        for layout,name in (("default","convocation.webp"),("as-film","as-film-studio.jpg")):
            self.thumbs[layout]=ImageTk.PhotoImage(ImageOps.fit(Image.open(GALLERY/"assets"/name),(96,68)))
        tk.Label(self.frame,textvariable=self.status,bg=bg,fg=self.ink,anchor="w").pack(fill="x",padx=32,pady=10)
        self.render_key=None
        self.paint()

    def linked_events(self, folder):
        group = self.events[folder].get("group")
        return [(item["name"], self.servers.get(key))
                for key, item in self.events.copy().items()
                if key == folder or (group and item.get("group") == group)]

    def active_events(self):
        return [{"name":server.event_name, "origin":server.origin, "internet":server.gateway_online}
                for server in self.servers.copy().values()]

    def save(self):
        with self.save_lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp = self.path.with_suffix(".tmp")
            temp.write_text(json.dumps(self.events, ensure_ascii=False), encoding="utf-8")
            temp.replace(self.path)

    def paint(self):
        key=tuple((folder,event["name"],getattr(self.servers.get(folder),"gateway_state",None),folder in self.servers) for folder,event in self.events.items())
        if key==self.render_key:return
        self.render_key=key
        for widget in self.cards.winfo_children():widget.destroy()
        if not key:
            tk.Label(self.cards,text="Create your first event or register an existing gallery folder.",anchor="w",padx=18,pady=20,bg=self.panel,fg=self.ink).pack(fill="x")
        for folder,name,gateway,online in key:
            row=tk.Frame(self.cards,bg=self.panel,padx=14,pady=10);row.pack(fill="x",pady=(0,7))
            thumb=self.thumbs.get(self.events[folder].get("hero"),self.thumbs["default"])
            tk.Label(row,image=thumb,bg=self.panel).pack(side="left")
            detail=tk.Frame(row,bg=self.panel);detail.pack(side="left",padx=14)
            state="●  Live · Internet" if gateway=="online" else "●  Live · Wi-Fi" if online else "○  Offline"
            tk.Label(detail,text=state,bg=self.panel,fg=self.ink,font=("Segoe UI",9)).pack(anchor="w")
            tk.Label(detail,text=name,bg=self.panel,fg=self.ink,font=("Georgia",17)).pack(anchor="w")
            self.button(row,"Open workspace ↗",lambda k=folder:self.select_event(k,self.open_selected),True).pack(side="right")
            self.button(row,"Delete",lambda k=folder:self.remove_event(k)).pack(side="right",padx=5)
            if online:self.button(row,"Stop",lambda k=folder:self.select_event(k,self.stop_selected)).pack(side="right",padx=8)

    def tick(self):
        dark = self.read_theme() == "dark"
        if dark != self.dark:
            self.dark = dark
            self.apply_theme()
        self.paint()
        self.root.after(1500,self.tick)

    def style_window(self, window):
        if sys.platform != "win32": return
        import ctypes
        window.update_idletasks()
        hwnd=ctypes.windll.user32.GetParent(window.winfo_id())
        enabled=ctypes.c_int(int(self.dark))
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd,20,ctypes.byref(enabled),4)
        for attribute,color in ((35,0x0027281c if self.dark else 0x00e5eaeb),(36,0x00f1f4ee if self.dark else 0x00252c19)):
            value=ctypes.c_uint32(color)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd,attribute,ctypes.byref(value),4)
        window.iconbitmap(str(GALLERY/"assets"/"mark.ico"))

    def sheet(self,title,description):
        dlg=tk.Toplevel(self.root)
        dlg.title(title);dlg.transient(self.root);dlg.configure(bg=self.panel,padx=25,pady=22)
        tk.Label(dlg,text=title,font=("Georgia",22),bg=self.panel,fg=self.ink).pack(anchor="w")
        tk.Label(dlg,text=description,wraplength=460,justify="left",bg=self.panel,fg=self.ink,pady=10).pack(anchor="w")
        dlg.bind("<Escape>",lambda _:dlg.destroy())
        self.style_window(dlg);dlg.grab_set()
        return dlg

    def confirm(self,title,detail,action):
        dlg=self.sheet(title,detail)
        row=tk.Frame(dlg,bg=self.panel);row.pack(anchor="e")
        self.button(row,"Cancel",dlg.destroy).pack(side="left",padx=5)
        def accept():
            dlg.destroy();action()
        self.button(row,title,accept,True).pack(side="left")

    def remove_event(self,folder):
        def remove():
            from event_backup import archive_and_delete
            from queue import SimpleQueue
            result=SimpleQueue()
            server=self.servers.pop(folder,None)
            progress=self.sheet("Backing up originals","Keep the app open while the ZIP is created and verified.")
            progress.protocol("WM_DELETE_WINDOW",lambda:None)
            progress.unbind("<Escape>")
            def work():
                try:
                    if server:close_gallery(server)
                    result.put((archive_and_delete(folder),None))
                except Exception as exc:
                    result.put((None,str(exc)))
            def finish():
                if result.empty():
                    self.root.after(150,finish);return
                backup,error=result.get();progress.destroy()
                if error:self.status.set(error)
                else:
                    self.events.pop(folder,None);self.selected_folder=None
                    self.save();self.status.set(f"Event deleted. Originals saved to {backup}")
                self.paint()
            Thread(target=work,daemon=False).start()
            self.root.after(150,finish)
        self.confirm("Delete event",f'Permanently delete {folder}? Originals will be backed up to a verified ZIP beside the event folder first.',remove)

    def folder_sheet(self,parent,start,chosen):
        dlg=self.sheet("Choose folder","Open a folder or enter a path, then select Use this folder.")
        dlg.transient(parent)
        location=tk.StringVar(dlg)
        entry=tk.Entry(dlg,textvariable=location,bg=self.panel,fg=self.ink,insertbackground=self.ink,width=58)
        entry.pack(fill="x",ipady=6)
        folders=tk.Listbox(dlg,height=12,relief="flat",bg=self.panel,fg=self.ink,selectbackground="#6450a3",highlightthickness=1)
        folders.pack(fill="both",expand=True,pady=8)
        note=tk.StringVar(dlg)
        tk.Label(dlg,textvariable=note,bg=self.panel,fg=self.ink).pack(anchor="w")
        def show(target):
            try:
                target=target.expanduser().resolve()
                names=sorted((f.name for f in target.iterdir() if f.is_dir()),key=str.casefold)
            except (ValueError,OSError) as exc:
                note.set(str(exc));return
            location.set(str(target));folders.delete(0,"end")
            for name in names:folders.insert("end",name)
            note.set("")
        def enter(_=None):
            if folders.curselection():show(Path(location.get())/folders.get(folders.curselection()[0]))
        def close():
            dlg.destroy();parent.grab_set()
        def use():
            folder=Path(location.get()).expanduser()
            if not folder.is_dir():note.set("Choose an existing folder.");return
            chosen(str(folder.resolve()));close()
        folders.bind("<Double-1>",enter);folders.bind("<Return>",enter)
        entry.bind("<Return>",lambda _:show(Path(location.get())))
        dlg.protocol("WM_DELETE_WINDOW",close);dlg.bind("<Escape>",lambda _:close())
        row=tk.Frame(dlg,bg=self.panel);row.pack(fill="x")
        self.button(row,"↑ Parent",lambda:show(Path(location.get()).parent)).pack(side="left")
        self.button(row,"Use this folder",use,True).pack(side="right")
        self.button(row,"Cancel",close).pack(side="right",padx=5)
        show(start if start.is_dir() else Path.home())

    def add(self, create):
        title="New event" if create else "Register event folder"
        dlg=self.sheet(title,"Choose where this event’s photos and review queue will be stored." if create else "Choose an existing event folder to reopen its gallery.")
        def field(label):
            tk.Label(dlg,text=label,bg=self.panel,fg=self.ink).pack(anchor="w",pady=(8,3))
            value=tk.StringVar(dlg)
            entry=tk.Entry(dlg,textvariable=value,width=52,bg=self.panel,fg=self.ink,insertbackground=self.ink,relief="solid",bd=1,font=("Segoe UI",11))
            entry.pack(fill="x",ipady=5)
            return value,entry
        name,name_entry=field("Event name")
        path,_=field("Parent folder" if create else "Existing gallery folder")
        def browse():
            start = Path(path.get()).expanduser() if path.get() else Path.home()
            self.folder_sheet(dlg,start,path.set)
        self.button(dlg,"Browse folders…",browse).pack(anchor="e")
        error=tk.StringVar(dlg)
        tk.Label(dlg,textvariable=error,bg=self.panel,fg=self.ink).pack(anchor="w")
        def submit():
            if not name.get().strip() or not path.get() or not Path(path.get()).is_dir():
                error.set("Enter an event name and choose an existing folder.");return
            values=name.get().strip()[:70],Path(path.get()).resolve(),None
            if self.register_event(create,*values):dlg.destroy()
            else:error.set(self.status.get())
        row=tk.Frame(dlg,bg=self.panel);row.pack(anchor="e")
        self.button(row,"Cancel",dlg.destroy).pack(side="left",padx=6)
        self.button(row,"Create event" if create else "Register",submit,True).pack(side="left");name_entry.focus_set()

    def register_event(self,create,name,folder,hero):
        if create:
            import re
            folder /= re.sub(r'[^\w -]', '', name).strip() or "Event"
            try:
                folder.mkdir()
            except OSError as error:
                self.status.set(f"Could not create folder: {error}")
                return
        key = str(folder)
        if key not in self.events:
            self.events[key] = {"name":name,"port":0,"hero":hero}
            self.save()
        self.paint()
        self.selected_folder = key
        self.status.set(f"{self.events[key]['name']} is ready. Select Open event desk.")

        return True

    def open_selected(self):
        selected = [self.selected_folder] if self.selected_folder else []
        if not selected:
            self.status.set("Select an event first.")
            return
        folder = selected[0]
        event = self.events[folder]
        try:
            if folder not in self.servers:
                if not Path(folder).is_dir():
                    raise ValueError("Event folder could not be found.")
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
                from guest_features import preferences
                event["group"]=preferences(server.photos).get("group","")
                def set_group(group):
                    event["group"]=group
                    self.save()
                server.set_group=set_group
                server.search_events = lambda: self.linked_events(folder)
                server.group_names = lambda: sorted({str(v.get(field)) for v in self.events.copy().values() for field in ("name","group") if v.get(field)},key=str.casefold)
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
                self.apply_desk_icon(event["name"])
            self.status.set(f"{event['name']} · {server.origin}")
        except Exception as error:
            self.status.set(str(error))

    def set_window_icon(self, hwnd):
        import ctypes
        from ctypes import wintypes

        user = ctypes.windll.user32
        user.SendMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        user.SendMessageW.restype = ctypes.c_ssize_t
        user.LoadImageW.argtypes = (wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT)
        user.LoadImageW.restype = wintypes.HANDLE
        if not getattr(self, "window_icon", None):
            icon = GALLERY / "assets" / "mark.ico"
            self.window_icon = user.LoadImageW(None, str(icon), 1, 32, 32, 0x10)
        if self.window_icon:
            for size in (0, 1):
                user.SendMessageW(hwnd, 0x80, size, self.window_icon)

    def apply_launcher_icon(self, event):
        if event.widget != self.root:
            return
        import ctypes
        from ctypes import wintypes

        get_parent = ctypes.windll.user32.GetParent
        get_parent.argtypes = (wintypes.HWND,)
        get_parent.restype = wintypes.HWND
        hwnd = get_parent(self.root.winfo_id())
        if hwnd:
            self.set_window_icon(hwnd)

    def apply_desk_icon(self,name):
        import ctypes
        from ctypes import wintypes
        user=ctypes.windll.user32
        def find(attempt):
            found=False
            @ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
            def examine(hwnd,_):
                nonlocal found
                title=ctypes.create_unicode_buffer(512);cls=ctypes.create_unicode_buffer(100)
                user.GetWindowTextW(hwnd,title,512);user.GetClassNameW(hwnd,cls,100)
                if cls.value=="Chrome_WidgetWin_1" and title.value.startswith(name+" · QR Photography"):
                    user.ShowWindow(hwnd,3)
                    self.set_window_icon(hwnd)
                    found=True
                return True
            user.EnumWindows(examine,0)
            if not found and attempt<10:self.root.after(500,lambda:find(attempt+1))
        self.root.after(500,lambda:find(0))

    def stop_selected(self):
        selected = [self.selected_folder] if self.selected_folder else []
        if selected and selected[0] in self.servers:
            folder = selected[0]
            def stop():
                close_gallery(self.servers.pop(folder))
                self.paint()
            self.confirm("Stop event","Guests and crew will lose access until you reopen this event.",stop)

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
    server.ai.worker.join()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        if "--check-build" in sys.argv:
            import traceback
            Path("build-error.log").write_text(traceback.format_exc(), encoding="utf-8")
            sys.exit(1)
        raise
