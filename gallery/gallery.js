"use strict";

const PAGE_SIZE = 24;
const SAVED_KEY = location.pathname.startsWith("/e/") ? "qr-photography:"+location.pathname.split("/")[2] : "qr-photography:lan-pilot";
const numberFormat = new Intl.NumberFormat("en-MY");
const zones = { pentas: "Stage", lobi: "Lobby", laman: "Courtyard", dewan: "Hall" };
const sessions = { pagi: "Morning session", petang: "Afternoon session" };
let matchedIds = null;
let pagePhotos = new Map();
let renderVersion = 0;
let renderPending = false;

function formatTime(minutes) {
  const hour = String(Math.floor(minutes / 60)).padStart(2, "0");
  const minute = String(minutes % 60).padStart(2, "0");
  return `${hour}:${minute}`;
}

const get = (id) => document.getElementById(id);
const elements = {
  form: get("find-form"),
  query: get("search-input"),
  session: get("session"),
  zone: get("zone"),
  time: get("time"),
  sort: get("sort"),
  gallery: get("galeri"),
  galleryTitle: get("gallery-title"),
  grid: get("photo-grid"),
  summary: get("result-summary"),
  all: get("view-all"),
  saved: get("view-saved"),
  savedCount: get("saved-count"),
  reset: get("reset-filters"),
  empty: get("empty-state"),
  emptyTitle: get("empty-title"),
  emptyMessage: get("empty-message"),
  pagination: get("pagination"),
  previous: get("previous-page"),
  next: get("next-page"),
  pageLabel: get("page-label"),
  preview: get("photo-dialog"),
  previewImage: get("preview-image"),
  previewTitle: get("preview-title"),
  previewDetails: get("preview-details"),
  download: get("download-link"),
  qr: get("qr-dialog"),

  qrStatus: get("qr-status")
};

function loadSaved() {
  try {
    const values = JSON.parse(localStorage.getItem(SAVED_KEY) || "[]");
    return new Set(values.filter((number) => Number.isInteger(number) && number > 0));
  } catch {
    return new Set();
  }
}

const state = { query: "", savedOnly: false, saved: loadSaved(), page: 1 };

function renderTimeOptions() {
  const selected = elements.time.value;
  const available = Array.from({ length: 24 }, (_, hour) => hour);
  elements.time.replaceChildren(new Option("All", ""));
  for (const hour of available) {
    const from = formatTime(hour * 60);
    const until = formatTime(hour * 60 + 59);
    elements.time.add(new Option(`${from}–${until}`, String(hour)));
  }
  if (available.includes(Number(selected))) elements.time.value = selected;
}

elements.grid.addEventListener('load', event=>{
  if(event.target.matches('.photo-media img')) event.target.parentElement.dataset.ready='yes';
},true);
elements.grid.addEventListener('error', event=>{
  if(event.target.matches('.photo-media img')) {
    event.target.parentElement.dataset.ready='yes';
    event.target.alt='Preview unavailable';
  }
},true);
function layoutCard(photo) {
  const code = photo.code;
  const saved = state.saved.has(photo.number);
  return `
    <article class="photo-card">
      <button class="photo-open" type="button" data-preview="${photo.number}" aria-label="Preview ${code}">
        <span class="photo-media">
          <img src="./media/${photo.number}/thumb.jpg" alt="" width="320" height="240" loading="lazy" decoding="async">
        </span>
        <span class="zone-tag">${(zones[photo.zone] || "").replaceAll("&","&amp;").replaceAll("<","&lt;")}</span>
        <span class="card-info">
          <span class="photo-code">${code}</span><span class="photo-time">${formatTime(photo.minutes)}</span>
        </span>
      </button>
      <button class="icon-button favorite" type="button" data-save="${photo.number}" aria-label="Save ${code}" aria-pressed="${saved}">
        <svg class="icon" aria-hidden="true"><use href="#i-heart"/></svg>
      </button>
    </article>`;
}

async function render() {
  const version = ++renderVersion;
  renderPending = true;
  elements.grid.setAttribute('aria-busy','true');
  const slow = setTimeout(()=>{
    if(version!==renderVersion || elements.grid.querySelector('.photo-card')) return;
    elements.summary.textContent='Loading photos…';
    elements.grid.innerHTML='<div aria-hidden="true" class="ghost"></div>'.repeat(4);
  },220);
  const params = new URLSearchParams({
    q: state.query,
    session: elements.session.value,
    zone: elements.zone.value,
    hour: elements.time.value,
    sort: elements.sort.value,
    page: String(state.page)
  });
  if (matchedIds !== null || state.savedOnly) {
    const ids = matchedIds === null ? [...state.saved] : matchedIds.filter(id => !state.savedOnly || state.saved.has(id));
    params.set("saved", ids.join(","));
  }

  let result;
  try {
    const response = await fetch(`./api/photos?${params}`, { cache: "no-store" });
    if (!response.ok) throw new Error("Gallery unavailable");
    result = await response.json();
  } catch {
    if (version === renderVersion) {
      elements.summary.textContent = "Couldn’t load the gallery. Check your connection and tap Refresh.";
      renderPending = false;
    }
    return;
  } finally {
    clearTimeout(slow);
    if(version===renderVersion){elements.grid.setAttribute("aria-busy","false");elements.grid.querySelectorAll(".ghost").forEach(node=>node.remove())}
  }
  if (version !== renderVersion) return;
  renderPending = false;
  if (result.hero === "as-film") {
    const hero = document.querySelector(".hero");
    if (!hero.classList.contains("hero-studio")) {
      hero.classList.add("hero-studio");
      const brand = hero.querySelector(".hero-studio-logo");
      brand.hidden = false;
      const logo = brand.querySelector("img");
      logo.src = logo.dataset.src;
      hero.querySelector("#event-title").textContent = result.event_name || "Wedding gallery";
      hero.querySelector(".hero-kicker").textContent = "Wedding gallery";
      hero.querySelector(".event-meta").hidden = true;
    }
  }
  const banner = result.banner || {};
  const cover=document.querySelector(".hero-photo");
  const src=banner.cover_version?"./guest-cover.jpg?v="+banner.cover_version:"./assets/convocation.webp";
  if(cover.getAttribute("src")!==src)cover.src=src;
  if(result.hero!=="as-film" || banner.cover_version){
    document.querySelector(".hero").classList.remove("hero-studio");
    document.querySelector(".hero-studio-logo").hidden=true;
  }
  get("event-title").textContent = banner.heading || result.event_name || "Event gallery";
  document.querySelector(".hero-kicker").textContent = banner.eyebrow || "Live event collection";
  document.querySelector(".event-meta").hidden = false;
  document.querySelector(".event-meta").firstElementChild.hidden = true;
  document.querySelector(".event-meta").lastElementChild.textContent = banner.caption || "Official photos";
  if(result.zones){
    Object.assign(zones,result.zones);
    const select=elements.zone, previous=select.value;
    select.replaceChildren(new Option("All zones",""),...Object.entries(result.zones).map(([key,label])=>new Option(label,key)));
    select.value=previous;
  }
  const { photos: page, total } = result;
  state.page = result.page;
  pagePhotos = new Map(page.map((photo) => [photo.number, photo]));
  const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const offset = (state.page - 1) * PAGE_SIZE;
  const filtering = Boolean(matchedIds !== null || state.query || elements.session.value || elements.zone.value || elements.time.value);

  const cards = page.map(layoutCard).join("");
  if (elements.grid.dataset.cards !== cards) {
    elements.grid.innerHTML = cards;
    elements.grid.dataset.cards = cards;
  }
  elements.summary.textContent = total > page.length
    ? `${numberFormat.format(total)} photos · Showing ${numberFormat.format(offset + 1)}–${numberFormat.format(offset + page.length)}`
    : `${numberFormat.format(total)} photos`;

  elements.all.setAttribute("aria-pressed", String(!state.savedOnly));
  elements.saved.setAttribute("aria-pressed", String(state.savedOnly));
  elements.savedCount.textContent = numberFormat.format(state.saved.size);
  elements.reset.hidden = !filtering;

  elements.pagination.hidden = pageCount === 1;
  elements.previous.disabled = state.page === 1;
  elements.next.disabled = state.page === pageCount;
  elements.pageLabel.textContent = `${state.page} / ${pageCount}`;

  elements.empty.hidden = total !== 0;
  if (total === 0) {
    const noSaved = state.savedOnly && state.saved.size === 0 && !filtering;
    const emptyGallery = !state.savedOnly && !filtering;
    elements.emptyTitle.textContent = noSaved ? "No saved photos yet"
      : emptyGallery ? "No photos yet" : "No photos found";
    elements.emptyMessage.textContent = noSaved
      ? "Tap the heart on a photo to save it."
      : emptyGallery ? "Photos will appear here when they are published."
      : "Check the photo code or try different filters.";
    get("empty-action").hidden = emptyGallery;
  }
}

function resetSearch() {
  matchedIds = null;
  get("clear-match").hidden = true;
  get("match-status").textContent = "";
  get("selfie").value = "";
  state.query = "";
  state.page = 1;
  elements.form.reset();
  renderTimeOptions();
}

function showResults() {
  elements.galleryTitle.focus({ preventScroll: true });
  elements.gallery.scrollIntoView({ block: "start" });
}

function applySearch() {
  state.query = elements.query.value.trim();
  state.page = 1;
  render();
  showResults();
}

function showPreview(number) {
  const photo = pagePhotos.get(number);
  if (!photo) return;
  const code = photo.code;
  const imagePath = `./media/${number}/preview.jpg`;

  elements.previewImage.src = imagePath;
  elements.previewImage.alt = `Foto ${code}`;
  elements.previewTitle.textContent = code;
  elements.previewDetails.textContent = `${zones[photo.zone]} · ${sessions[photo.session]} · ${formatTime(photo.minutes)}`;
  elements.download.href = `./media/${number}/original.jpg`;
  elements.download.download = `${code}.jpg`;
  elements.preview.showModal();
}

async function toggleSaved(number, button) {
  if (state.saved.has(number)) state.saved.delete(number);
  else state.saved.add(number);

  try {
    localStorage.setItem(SAVED_KEY, JSON.stringify([...state.saved]));
  } catch {
    // The current tab can still retain selections when storage is unavailable.
  }

  if (state.savedOnly) {
    await render();
    (elements.grid.querySelector(".favorite") || elements.saved).focus({ preventScroll: true });
  } else {
    button.setAttribute("aria-pressed", String(state.saved.has(number)));
    elements.grid.dataset.cards = elements.grid.innerHTML;
    elements.savedCount.textContent = numberFormat.format(state.saved.size);
  }
}

elements.form.addEventListener("submit", (event) => {
  event.preventDefault();
  applySearch();
});

get("refresh-gallery").addEventListener("click", render);
document.addEventListener("visibilitychange", () => {
  if (!document.hidden && !renderPending) render();
});
setInterval(() => {
  if (!document.hidden && !renderPending) render();
}, 15000);

elements.query.addEventListener("input", () => {
  if (elements.query.value || !state.query) return;
  state.query = "";
  state.page = 1;
  render();
});

for (const filter of [elements.session, elements.zone, elements.time, elements.sort]) {
  filter.addEventListener("change", () => {
    if (filter === elements.session) renderTimeOptions();
    state.page = 1;
    render();
  });
}

elements.reset.addEventListener("click", () => {
  resetSearch();
  render();
  elements.query.focus();
});

get("empty-action").addEventListener("click", () => {
  resetSearch();
  state.savedOnly = false;
  render();
  showResults();
});

for (const view of [elements.all, elements.saved]) {
  view.addEventListener("click", () => {
    state.savedOnly = view === elements.saved;
    state.page = 1;
    render();
  });
}

for (const pageButton of [elements.previous, elements.next]) {
  pageButton.addEventListener("click", () => {
    state.page += pageButton === elements.next ? 1 : -1;
    render();
    showResults();
  });
}

elements.grid.addEventListener("click", (event) => {
  const button = event.target.closest("button");
  if (!button) return;
  if (button.dataset.preview) showPreview(Number(button.dataset.preview));
  if (button.dataset.save) toggleSaved(Number(button.dataset.save), button);
});

for (const dialog of [elements.preview, elements.qr]) {
  dialog.addEventListener("click", (event) => {
    if (event.target !== dialog) return;
    const bounds = dialog.getBoundingClientRect();
    if (event.clientX < bounds.left || event.clientX > bounds.right ||
        event.clientY < bounds.top || event.clientY > bounds.bottom) dialog.close();
  });
}

let shareImage, imageURL;
get("open-qr").addEventListener("click", async () => {
  const share=get("share-qr"), save=get("save-shared-qr"), image=elements.qr.querySelector(".qr-image");
  elements.qrStatus.hidden=true;save.hidden=true;shareImage=null;share.disabled=true;
  if(imageURL){URL.revokeObjectURL(imageURL);imageURL=null;}
  if (!location.pathname.startsWith("/e/")) image.src="./lan-qr.svg";
  elements.qr.showModal();
  try {
    await image.decode();
    const canvas=document.createElement("canvas");canvas.width=canvas.height=1024;
    const ctx=canvas.getContext("2d");ctx.fillStyle="white";ctx.fillRect(0,0,1024,1024);ctx.drawImage(image,0,0,1024,1024);
    const blob=await new Promise(resolve=>canvas.toBlob(resolve,"image/png"));
    if(blob){shareImage=new File([blob],"Guest-gallery-QR.png",{type:"image/png"});imageURL=URL.createObjectURL(blob);save.href=imageURL;}
  } finally {share.disabled=false;}
});
get("share-qr").onclick=async()=>{
  const url=new URL("./?via=qr",location.href).href;
  try{
    if(shareImage && navigator.canShare?.({files:[shareImage]})){await navigator.share({files:[shareImage],title:"Guest gallery"});return;}
    if(navigator.share){await navigator.share({url,title:"Guest gallery"});return;}
    window.open("https://wa.me/?text="+encodeURIComponent("Join the event gallery: "+url),"_blank","noopener");
    get("save-shared-qr").hidden=!imageURL;
    elements.qrStatus.textContent="Share the gallery link on WhatsApp, or save the QR image to attach it.";
    elements.qrStatus.hidden=false;
  }catch(e){if(e.name!=="AbortError"){get("save-shared-qr").hidden=!imageURL;elements.qrStatus.textContent="Sharing unavailable. Save the QR image to send it.";elements.qrStatus.hidden=false;}}
};
renderTimeOptions();
render();

get("filter-toggle").onclick = event => {
  const form = get("find-form");
  form.hidden = !form.hidden;
  event.currentTarget.setAttribute("aria-expanded", String(!form.hidden));
};

let selfieBlob, selfieUrl, cameraRequest = 0;
const video = get("camera-view");
function stopCamera() {
  video.srcObject?.getTracks().forEach(track => track.stop());
  video.srcObject = null;
  video.hidden = get("snap").hidden = true;
}
function clearSelfie() {
  cameraRequest++;
  stopCamera();
  if (selfieUrl) URL.revokeObjectURL(selfieUrl);
  selfieUrl = selfieBlob = null;
  get("self-preview").removeAttribute("src");
  get("self-preview").hidden = get("match").hidden = get("cancel-selfie").hidden = true;
  get("selfie").value = "";
  get("camera").textContent = "Find photos with a selfie";
}
function previewSelfie(blob) {
  stopCamera();
  selfieBlob = blob;
  selfieUrl = URL.createObjectURL(blob);
  get("self-preview").src = selfieUrl;
  get("self-preview").hidden = get("match").hidden = get("cancel-selfie").hidden = false;
  get("camera").textContent = "Retake selfie";
}
get("camera").onclick = async () => {
  clearSelfie();
  const request = cameraRequest;
  if (!navigator.mediaDevices?.getUserMedia) {get("selfie").click(); return;}
  try {
    const stream = await navigator.mediaDevices.getUserMedia({video:{facingMode:"user"},audio:false});
    if (request !== cameraRequest) {stream.getTracks().forEach(track => track.stop()); return;}
    video.srcObject = stream; video.hidden = false;
    await video.play();
    get("snap").hidden = get("cancel-selfie").hidden = false;
  } catch {
    if (request !== cameraRequest) return;
    stopCamera();
    get("match-status").textContent = "Camera unavailable. Tap to use your phone camera.";
    get("camera").hidden = true;
    get("selfie").hidden = false;
  }
};
get("snap").onclick = () => {
  if (!video.videoWidth) return;
  const canvas = document.createElement("canvas");
  canvas.width = video.videoWidth; canvas.height = video.videoHeight;
  canvas.getContext("2d").drawImage(video,0,0);
  const request = cameraRequest;
  canvas.toBlob(blob => {if (blob && request === cameraRequest) previewSelfie(blob);},"image/jpeg",.9);
};
get("selfie").onchange = () => {
  const file = get("selfie").files[0];
  clearSelfie();
  get("selfie").hidden = true;
  get("camera").hidden = false;
  if (file) previewSelfie(file);
};
get("cancel-selfie").onclick = clearSelfie;
window.addEventListener("pagehide", clearSelfie);
document.addEventListener("visibilitychange", () => {if (document.hidden && video.srcObject) clearSelfie();});
get("match").onclick = async () => {
  const file = selfieBlob, status = get("match-status");
  if (!file) {status.textContent = "Choose a selfie first."; return;}
  get("match").disabled = true;
  get("event-matches").replaceChildren(); status.textContent = "Searching linked events…";
  const url = URL.createObjectURL(file);
  try {
    const image = new Image(); image.src = url; await image.decode();
    const ratio = Math.min(1, 960 / Math.max(image.width,image.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1,Math.round(image.width*ratio));
    canvas.height = Math.max(1,Math.round(image.height*ratio));
    canvas.getContext("2d").drawImage(image,0,0,canvas.width,canvas.height);
    const blob = await new Promise(resolve => canvas.toBlob(resolve,"image/jpeg",.88));
    const response = await fetch("./api/selfie",{method:"POST",headers:{"Content-Type":"image/jpeg"},body:blob,signal:AbortSignal.timeout(90000)});
    const result = await response.json();
    if (file !== selfieBlob) return;
    if (!response.ok) throw Error(result.error);
    const list = get("event-matches");
    list.replaceChildren();
    for (const match of result.matches) {
      const link = document.createElement("a"), image = new Image(), label = document.createElement("span");
      link.href = match.download; image.src = match.url; image.loading = "lazy";
      label.textContent = match.event + " · Photo " + match.number;
      link.append(image,label); list.append(link);
    }
    status.textContent = result.matches.length + " possible matches across " + (result.total-result.offline.length) + " of " + result.total + " events." +
      (result.offline.length ? " Offline: "+result.offline.join(", ")+". Tap Find my photos to retry." : "") +
      (result.pending ? " Still indexing "+result.pending+" photos. Try again shortly." : "");
    get("clear-match").hidden = false;
  } catch(error) {
    status.textContent = error.name === "TimeoutError" ? "Search timed out. Tap Find my photos to retry." :
      error instanceof TypeError || error instanceof SyntaxError ? "The event host is unreachable. Check your connection and retry." :
      error.message || "Could not process this selfie.";
  }
  finally {URL.revokeObjectURL(url);get("match").disabled = false;}
};
get("clear-match").onclick = () => {get("event-matches").replaceChildren();clearSelfie();resetSearch();render();};


