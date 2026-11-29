(() => {
  const el = id => document.getElementById(id);
  const labels = {pagi:"Morning",petang:"Afternoon",pentas:"Stage",lobi:"Lobby",laman:"Courtyard",dewan:"Hall",siap:"ready",gagal:"failed"};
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
      status.textContent = data.auto_publish ? "Auto-publish enabled." : "New imports will wait for review.";
    } catch (err) {
      autoPublish.checked = !enabled;
      status.textContent = "Save failed. Check the connection and try again.";
    } finally {
      savingAutoPublish = false;
    }
    autoPublish.disabled = false;
  };
  el("banner-form").onsubmit = async event => {
    event.preventDefault(); const form=event.currentTarget, output=form.querySelector("output");
    try {await post({action:"banner",...Object.fromEntries(new FormData(form))});output.textContent="Settings saved.";}
    catch(error){output.textContent=error.message;}
  };
  el("pass-mode").onchange = () => {
    const lan = el("pass-mode").value === "lan";
    el("qr-display").src = lan ? "./lan-qr.svg" : "./event-qr.svg";
    el("download-qr").href = "./operator-qr.png" + (lan ? "?lan":"");
    updateWorkspace();
  };
  let page = 1, compareId, revision = 0;
  const selections = () => [...el("manage-list").querySelectorAll("input:checked")].map(x => Number(x.value));
  const countSelection = () => {el("selection-count").textContent = selections().length + " selected";};
  el("manage-list").addEventListener("change",countSelection);
  async function post(data) {
    const r = await fetch("./api/manage", {method:"POST",headers:{"X-QR-Upload":"1","Content-Type":"application/json"},body:JSON.stringify(data)});
    const result = await r.json();
    if (!r.ok) throw Error(result.error);
    return result;
  }
  function updateZones(zones) {
    for (const id of ["zone","edit-zone"]) {
      const select=el(id), previous=select.value;
      select.replaceChildren(...(id==="edit-zone"?[new Option("Keep","")]:[]),
        ...Object.entries(zones).map(([key,label])=>new Option(label,key)));
      if ([...select.options].some(option=>option.value===previous)) select.value=previous;
    }
    el("zones-list").replaceChildren(...Object.entries(zones).map(([key,label])=>{
      const row=document.createElement("div"), remove=document.createElement("button");
      row.append(document.createTextNode(label+"　"));remove.textContent="Remove";row.append(remove);
      remove.onclick=async()=>{try{updateZones(await post({action:"zone",remove:key}));el("zone-note").textContent="Zone removed.";}catch(e){el("zone-note").textContent=e.message;}};
      return row;
    }));
  }
  el("zone-form").onsubmit=async e=>{
    e.preventDefault();const form=e.currentTarget;
    try{updateZones(await post({action:"zone",label:form.elements.label.value}));form.reset();el("zone-note").textContent="Zone saved.";}
    catch(err){el("zone-note").textContent=err.message;}
  };
  async function refresh() {
    const current = ++revision;
    const params = new URLSearchParams({page,q:el("mq").value,review:el("review").value,photographer:el("photographer-filter").value});
    const r = await fetch("./api/operator?" + params);
    if (!r.ok) throw Error("Could not load photos.");
    const data = await r.json();
    if (current !== revision) return;
    if (!savingAutoPublish) {
      autoPublish.checked = data.auto_publish === true;
      autoPublish.disabled = false;
    }
    const banner = el("banner-form");
    if (!banner.dataset.loaded) {
      for (const key of ["heading","eyebrow","caption","group"]) banner.elements[key].value = data.banner?.[key] || "";
      banner.dataset.loaded = "yes";
    }
    Object.assign(labels,data.zones);updateZones(data.active_zones);
    page = data.page;
    if (data.event_name) {
      el("event-name").textContent = data.event_name;
      document.title = data.event_name + " · QR Photography";
    }
    const filter = el("photographer-filter");
    const selected = filter.value;
    const names = data.photographers || [];
    filter.replaceChildren(new Option("All photographers",""), ...names.map(name => new Option(name,name)));
    filter.value = names.includes(selected) ? selected : "";
    el("all-page").checked = false;
    el("ai-status").textContent = data.ai ? "On-device AI ready" : "AI unavailable. Run Setup-AI.bat and restart the server.";
    el("page-info").textContent = "Page " + page + " · " + data.total + " photos";
    el("prev-page").disabled = page === 1;
    el("next-page").disabled = page * 24 >= data.total;
    el("manage-list").replaceChildren(...data.photos.map(photo => {
      const row = document.createElement("article"), check = document.createElement("input");
      check.type = "checkbox"; check.value = photo.number; check.setAttribute("aria-label",photo.code);
      const image = new Image(); image.loading = "lazy"; image.alt = ""; image.src = "./operator-media/"+photo.number+"/thumb.jpg";
      const detail = document.createElement("span");
      detail.textContent = [photo.code,photo.photographer,labels[photo.session],labels[photo.zone],photo.captured.replace("T"," "),photo.visible ? "Live":"Held",photo.retouched ? "Retouch":"Original","AI "+(labels[photo.analysis] || photo.analysis),(photo.flags || "").replace("Semak mata","Check eyes").replace("Mungkin kabur","Possibly blurred")].filter(Boolean).join(" · ");
      const button = document.createElement("button"); button.textContent = "Review retouch"; button.disabled = !data.ai;
      button.onclick = safely(async () => {
        button.disabled = true;
        try {
          msg.textContent = "Generating retouch…";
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
    if (!ids.length) throw Error("Select photos first.");
    const data = {action,ids};
    if (action==="edit") {
      for (const name of ["prefix","session","zone","captured"]) data[name]=el("edit-"+name).value;
      data.codes = (await post({...data,action:"preview"})).codes;
      if (!await deskConfirm("Save changes for "+ids.length+" photos?\n"+data.codes.join(", "))) return;
    }
    if (action==="delete" && !await deskConfirm("Delete "+ids.length+" photos, their gallery copies and face indexes?")) return;
    if (action === "publish") {
      const labels = new Map([...el("manage-list").querySelectorAll("input:checked")].map(input => [input.value,input.getAttribute("aria-label")]));
      b.disabled = true;
      msg.textContent = "Publishing " + ids.length + " photos…";
      try {
        const result = await post(data);
        const failed = Object.entries(result.failures);
        msg.textContent = result.codes.length + " of " + ids.length + " photos published." +
          (result.codes.length ? " Live · " + result.codes.join(", ") : "") +
          failed.map(([id,reason]) => " " + labels.get(id) + " · " + reason).join("");
        try {
          await refresh();
          el("manage-list").querySelectorAll("input").forEach(input => input.checked = Object.hasOwn(result.failures,input.value));
          countSelection();
        } catch {msg.textContent += " Refresh the photo list.";}
      } catch (err) {
        msg.textContent = "Publish unconfirmed. " + err.message + " Refresh or retry.";
      } finally {b.disabled = false;}
      return;
    }
    await post(data); msg.textContent = "Updated · "+ids.length+" photos"; await refresh();
  }));
  for (const action of ["original","retouch"]) el("use-"+action).onclick = safely(async () => {
    await post({action,ids:[compareId]}); el("compare").close();await refresh();
  });
  el("close-compare").onclick = () => el("compare").close();
  const views = {"settings":"event-settings","tab-overview":"overview","tab-upload":"upload-panel","tab-review":"manage","tab-connection":"connection"};
  async function overview() {
    const response=await fetch("./api/operator?page=1");
    if (!response.ok) throw Error("Collection unavailable");
    const data=await response.json();
    el("collection-count").textContent=data.total+" studio photo"+(data.total===1?"":"s");
    el("recent").replaceChildren(...data.photos.slice(0,3).map(photo=>{
      const row=document.createElement("article"), image=new Image(), title=document.createElement("b"), state=document.createElement("span");
      image.className="thumb"; image.src="./operator-media/"+photo.number+"/thumb.jpg";
      title.textContent=photo.code; state.textContent=photo.visible?"● Published":"○ In review";
      row.append(image,title,state);return row;
    }));
    if(!data.total) el("recent").textContent="Imported photos and guest submissions will appear here.";
  }
  for (const [id,view] of Object.entries(views)) el(id).onclick=()=>{
    for(const [tab,panel] of Object.entries(views)){
      el(panel).hidden=tab!==id;el(tab).setAttribute("aria-current",String(tab===id));
    }
    if(view==="overview")overview().catch(()=>el("recent").textContent="Could not load the collection. Reopen Overview to retry.");
    if(view==="manage")safely(refresh)();
  };
  document.querySelectorAll("[data-open]").forEach(button=>button.onclick=()=>el(button.dataset.open).click());

  el("tab-overview").click();
  const themeButton = el("theme-toggle");
  function applyTheme(theme) {
    const dark = theme === "dark";
    document.documentElement.dataset.tone=dark?"dark":"light";
    document.body.dataset.theme = dark ? "dark" : "light";
    themeButton.setAttribute("aria-pressed", String(dark));
    themeButton.setAttribute("aria-checked",String(dark));
  }
  applyTheme(localStorage.getItem("qr-operator-theme"));
  function setText(id, text) {
    if (el(id).textContent !== text) el(id).textContent = text;
  }
  async function workspace() {
    const response = await fetch("./api/operator/workspace", {signal: AbortSignal.timeout(4000)});
    if (!response.ok) throw Error("Server status unavailable.");
    const {events, theme, event_name, gateway, lan_url, public_url, ai} = await response.json();
    if (event_name) {
      setText("event-name", event_name);
      updateEventQRName(event_name);
    }
    const gatewayLabel = {
      online: "Gateway online",
      connecting: "Gateway connecting",
      reconnecting: "Gateway reconnecting",
      lan: "Local Wi-Fi"
    };
    setText("desk-status","●　Event online");
    setText("connection-status", "Host online · " + gatewayLabel[gateway]);
    setText("connection-help", gateway === "reconnecting"
      ? "Check the host connection or open the Wi-Fi link on the same network."
      : "Open the Wi-Fi link from a phone on the same network.");
    setText("qr-event-status", el("pass-mode").value === "lan" || !public_url ? "Scan from the same Wi-Fi as the event laptop."
      : gateway === "online" ? "Guests can use mobile data or any Wi-Fi. Keep the event laptop online."
      : "Internet pass offline. Select Event Wi-Fi.");
    el("guest-preview").href = lan_url;
    el("qr-lan-fallback").hidden = !public_url || gateway === "online";
    el("qr-lan-link").href = lan_url;
    setText("qr-lan-link", lan_url);
    el("public-preview").hidden = gateway !== "online";
    if (public_url) el("public-preview").href = public_url;
    setText("setup-ai-status", ai ? "On-device AI ready. Selfie search and retouch are available."
      : "AI unavailable. Run Setup-AI.bat and reopen the event.");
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
      setText("desk-status","○　Host unreachable");
      setText("connection-status", "Host unreachable");
      setText("connection-help", "Reopen the event desk and check the host Wi-Fi address.");
      setText("qr-event-status", "Event connection unconfirmed.");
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
