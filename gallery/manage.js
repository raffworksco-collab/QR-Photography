(() => {
  const el = id => document.getElementById(id);
  function updateEventQRName(name) {
    const filename = name.replace(/[<>:"/\\|?*]/g, "-");
    setText("qr-event-name", name);
    el("download-qr").download = "QR-" + filename + ".png";
  }
  el("show-event-qr").onclick = () => {
    updateEventQRName(el("event-name").textContent.trim());
    el("operator-qr").showModal();
    updateWorkspace();
  };
  const msg = el("manage-message");
  const autoPublish = el("auto-publish");
  let savingAutoPublish = false;
  autoPublish.onchange = async () => {
    const enabled = autoPublish.checked;
    savingAutoPublish = true;
    autoPublish.disabled = true;
    ++revision;
    const status = el("auto-publish-status");
    try {
      const data = await post({action:"auto_publish",enabled});
      autoPublish.checked = data.auto_publish;
      status.textContent = data.auto_publish ? "Auto-publish dihidupkan." : "Gambar baharu akan ditahan untuk semakan.";
    } catch (err) {
      status.textContent = "Tetapan belum disahkan. Muat semula untuk semak.";
      return;
    } finally {
      savingAutoPublish = false;
    }
    autoPublish.disabled = false;
  };
  let page = 1, compareId, revision = 0;
  const selections = () => [...el("manage-list").querySelectorAll("input:checked")].map(x => Number(x.value));
  const countSelection = () => {el("selection-count").textContent = selections().length + " dipilih";};
  el("manage-list").addEventListener("change",countSelection);
  async function post(data) {
    const r = await fetch("./api/manage", {method:"POST",headers:{"X-QR-Upload":"1","Content-Type":"application/json"},body:JSON.stringify(data)});
    const result = await r.json();
    if (!r.ok) throw Error(result.error);
    return result;
  }
  async function refresh() {
    const current = ++revision;
    const params = new URLSearchParams({page,q:el("mq").value,review:el("review").value,photographer:el("photographer-filter").value});
    const r = await fetch("./api/operator?" + params);
    if (!r.ok) throw Error("Senarai gagal dimuatkan.");
    const data = await r.json();
    if (current !== revision) return;
    if (!savingAutoPublish) {
      autoPublish.checked = data.auto_publish === true;
      autoPublish.disabled = false;
    }
    page = data.page;
    if (data.event_name) {
      el("event-name").textContent = data.event_name;
      document.title = data.event_name + " · QR Photography";
    }
    const filter = el("photographer-filter");
    const selected = filter.value;
    const names = data.photographers || [];
    filter.replaceChildren(new Option("Semua jurugambar",""), ...names.map(name => new Option(name,name)));
    filter.value = names.includes(selected) ? selected : "";
    el("all-page").checked = false;
    el("ai-status").textContent = data.ai ? "AI lokal aktif" : "AI belum aktif · Jalankan Setup-AI.bat kemudian restart server.";
    el("page-info").textContent = "Halaman " + page + " · " + data.total + " gambar";
    el("prev-page").disabled = page === 1;
    el("next-page").disabled = page * 24 >= data.total;
    el("manage-list").replaceChildren(...data.photos.map(photo => {
      const row = document.createElement("article"), check = document.createElement("input");
      check.type = "checkbox"; check.value = photo.number; check.setAttribute("aria-label",photo.code);
      const image = new Image(); image.loading = "lazy"; image.alt = ""; image.src = "./operator-media/"+photo.number+"/thumb.jpg";
      const detail = document.createElement("span");
      detail.textContent = [photo.code,photo.photographer,photo.session,photo.zone,photo.captured.replace("T"," "),photo.visible ? "Live":"Ditahan",photo.retouched ? "Retouch":"Asal","AI "+photo.analysis,photo.flags].filter(Boolean).join(" · ");
      const button = document.createElement("button"); button.textContent = "Semak retouch"; button.disabled = !data.ai;
      button.onclick = safely(async () => {
        button.disabled = true;
        try {
          msg.textContent = "Menjana retouch…";
          await post({action:"generate",number:photo.number});
          compareId = photo.number;
          for (const [id,v] of [["before","original"],["after","retouch"]]) el(id).src = "./operator-media/"+compareId+"/preview.jpg?version="+v;
          el("compare").showModal(); msg.textContent = "";
        } finally {button.disabled = false;}
      });
      row.append(check,image,detail,button); return row;
    }));
    countSelection();
  }
  function safely(fn) {return async () => {try {await fn();} catch(e) {msg.textContent = e.message;}};}
  for (const id of ["reload","review","photographer-filter"]) el(id)[id==="reload"?"onclick":"onchange"] = safely(async () => {page=1;await refresh();});
  el("prev-page").onclick = safely(async () => {page--;await refresh();});
  el("next-page").onclick = safely(async () => {page++;await refresh();});
  el("all-page").onchange = () => {
    el("manage-list").querySelectorAll("input").forEach(x => x.checked = el("all-page").checked);
    countSelection();
  };
  document.querySelectorAll("[data-action]").forEach(b => b.onclick = safely(async () => {
    const ids = selections(), action = b.dataset.action;
    if (!ids.length) throw Error("Pilih gambar dahulu.");
    const data = {action,ids};
    if (action==="edit") {
      for (const name of ["prefix","session","zone","captured"]) data[name]=el("edit-"+name).value;
      data.codes = (await post({...data,action:"preview"})).codes;
      if (!confirm("Simpan perubahan untuk "+ids.length+" gambar?\n"+data.codes.join(", "))) return;
    }
    if (action==="delete" && !confirm("Padam "+ids.length+" gambar, salinan galeri dan indeks wajahnya?")) return;
    if (action === "publish") {
      const labels = new Map([...el("manage-list").querySelectorAll("input:checked")].map(input => [input.value,input.getAttribute("aria-label")]));
      b.disabled = true;
      msg.textContent = "Sedang menerbitkan " + ids.length + " gambar…";
      try {
        const result = await post(data);
        const failed = Object.entries(result.failures);
        msg.textContent = result.codes.length + " daripada " + ids.length + " gambar berjaya diterbitkan." +
          (result.codes.length ? " Live · " + result.codes.join(", ") : "") +
          failed.map(([id,reason]) => " " + labels.get(id) + " · " + reason).join("");
        try {
          await refresh();
          el("manage-list").querySelectorAll("input").forEach(input => input.checked = Object.hasOwn(result.failures,input.value));
          countSelection();
        } catch {msg.textContent += " Senarai belum dimuat semula.";}
      } catch (err) {
        msg.textContent = "Keputusan publish belum disahkan. " + err.message + " Semak senarai atau cuba lagi.";
      } finally {b.disabled = false;}
      return;
    }
    await post(data); msg.textContent = "Dikemaskini · "+ids.length+" gambar"; await refresh();
  }));
  for (const action of ["original","retouch"]) el("use-"+action).onclick = safely(async () => {
    await post({action,ids:[compareId]}); el("compare").close();await refresh();
  });
  el("close-compare").onclick = () => el("compare").close();
  for (const [id, review] of [["tab-upload",false],["tab-review",true]]) {
    el(id).onclick = () => {
      el("manage").hidden = !review;
      el("upload-panel").hidden = review;
      el("upload-content").hidden = review;
      for (const tab of ["tab-upload","tab-review"]) {
        el(tab).setAttribute("aria-pressed",String(tab === id));
        el(tab).className = "button " + (tab === id ? "button-dark" : "button-outline");
      }
      if (review) safely(refresh)();
    };
  }
  const themeButton = el("theme-toggle");
  function applyTheme(theme) {
    const dark = theme === "dark";
    document.body.dataset.theme = dark ? "dark" : "light";
    themeButton.setAttribute("aria-pressed", String(dark));
    themeButton.textContent = dark ? "Tema Cerah" : "Tema Gelap";
  }
  applyTheme(localStorage.getItem("qr-operator-theme"));
  function setText(id, text) {
    if (el(id).textContent !== text) el(id).textContent = text;
  }
  async function workspace() {
    const response = await fetch("./api/operator/workspace", {signal: AbortSignal.timeout(4000)});
    if (!response.ok) throw Error("Status server tidak tersedia.");
    const {events, theme, event_name, gateway, lan_url, public_url, ai} = await response.json();
    if (event_name) {
      setText("event-name", event_name);
      updateEventQRName(event_name);
    }
    const gatewayLabel = {
      online: "Gateway tersambung · Galeri internet aktif",
      connecting: "Gateway sedang menyambung",
      reconnecting: "Gateway terputus · Sedang cuba sambung semula",
      lan: "Mod Wi-Fi setempat"
    };
    setText("connection-status", "Server laptop aktif · " + gatewayLabel[gateway]);
    setText("connection-help", gateway === "reconnecting"
      ? "Semak internet laptop. Sementara menunggu, buka pautan Wi-Fi pada telefon yang menggunakan rangkaian sama."
      : "Uji pautan Wi-Fi dari telefon pada rangkaian sama. Jika gagal, semak rangkaian, IP laptop dan Windows Firewall.");
    setText("qr-event-status", !public_url ? "Imbas pada Wi-Fi yang sama dengan laptop event."
      : gateway === "online" ? "Pautan internet untuk event ini aktif."
      : "Pautan internet belum tersedia. Guna pautan galeri Wi-Fi sementara menunggu.");
    el("guest-preview").href = lan_url;
    el("qr-lan-fallback").hidden = !public_url || gateway === "online";
    el("qr-lan-link").href = lan_url;
    setText("qr-lan-link", lan_url);
    el("public-preview").hidden = gateway !== "online";
    if (public_url) el("public-preview").href = public_url;
    setText("setup-ai-status", ai ? "AI lokal aktif. Carian selfie dan retouch tersedia."
      : "AI belum aktif. Jika guna Start-Local.bat, jalankan Setup-AI.bat dengan Python 3.12 x64 dan internet, kemudian buka semula event.");
    if (events.length) applyTheme(theme);
    const list = el("active-events");
    const key = JSON.stringify(events);
    if (list.dataset.events === key) return;
    list.dataset.events = key;
    list.replaceChildren(...events.map(event => {
      const link = document.createElement("a");
      link.href = event.origin + "/admin.html";
      if (event.origin === location.origin) link.setAttribute("aria-current","page");
      const name = document.createElement("span");
      name.textContent = event.name;
      const state = document.createElement("small");
      state.textContent = event.internet ? "Live · Internet" : "Live · LAN";
      link.append(name,state);
      return link;
    }));
    el("active-events").parentElement.hidden = !events.length;
  }
  themeButton.onclick = async () => {
    const theme = document.body.dataset.theme === "dark" ? "light" : "dark";
    applyTheme(theme);
    localStorage.setItem("qr-operator-theme",theme);
    try {
      await fetch("./api/operator/theme",{method:"POST",headers:{"X-QR-Upload":"1"},body:theme});
    } catch {}
  };
  let checking = false;
  async function updateWorkspace() {
    if (checking) return;
    checking = true;
    el("check-connection").disabled = true;
    try {
      await workspace();
    } catch {
      setText("connection-status", "Server laptop tidak dapat dicapai");
      setText("connection-help", "Buka semula panel event dari app Windows atau jalankan semula Start-Local.bat. Semak IP jika Wi-Fi bertukar.");
      setText("qr-event-status", "Sambungan event tidak dapat disahkan.");
      el("public-preview").hidden = true;
    } finally {
      checking = false;
      el("check-connection").disabled = false;
    }
  }
  el("check-connection").onclick = updateWorkspace;
  updateWorkspace();
  setInterval(updateWorkspace,3000);
  window.addEventListener("batch-done",safely(refresh)); safely(refresh)();
})();
