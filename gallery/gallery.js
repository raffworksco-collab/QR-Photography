"use strict";

const PAGE_SIZE = 24;
const SAVED_KEY = location.pathname.startsWith("/e/") ? "qr-photography:"+location.pathname.split("/")[2] : "qr-photography:lan-pilot";
const numberFormat = new Intl.NumberFormat("en-MY");
const zones = { pentas: "Pentas", lobi: "Lobi", laman: "Laman", dewan: "Dewan" };
const sessions = { pagi: "Sesi pagi", petang: "Sesi petang" };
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
  qrLink: get("qr-event-link"),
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
  elements.time.replaceChildren(new Option("Semua", ""));
  for (const hour of available) {
    const from = formatTime(hour * 60);
    const until = formatTime(hour * 60 + 59);
    elements.time.add(new Option(`${from}–${until}`, String(hour)));
  }
  if (available.includes(Number(selected))) elements.time.value = selected;
}

function layoutCard(photo) {
  const code = photo.code;
  const saved = state.saved.has(photo.number);
  return `
    <article class="photo-card">
      <button class="photo-open" type="button" data-preview="${photo.number}" aria-label="Pratonton ${code}">
        <span class="photo-media">
          <img src="./media/${photo.number}/thumb.jpg" alt="" width="320" height="240" loading="lazy" decoding="async">
        </span>
        <span class="zone-tag">${zones[photo.zone]}</span>
        <span class="card-info">
          <span class="photo-code">${code}</span><span class="photo-time">${formatTime(photo.minutes)}</span>
        </span>
      </button>
      <button class="icon-button favorite" type="button" data-save="${photo.number}" aria-label="Simpan ${code}" aria-pressed="${saved}">
        <svg class="icon" aria-hidden="true"><use href="#i-heart"/></svg>
      </button>
    </article>`;
}

async function render() {
  const version = ++renderVersion;
  renderPending = true;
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
    if (!response.ok) throw new Error("Galeri tidak tersedia");
    result = await response.json();
  } catch {
    if (version === renderVersion) {
      elements.summary.textContent = "Galeri tak dapat dimuatkan. Semak sambungan Wi-Fi dan cuba Muat semula.";
      renderPending = false;
    }
    return;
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
      hero.querySelector("#event-title").textContent = result.event_name || "Galeri Perkahwinan";
      hero.querySelector(".hero-kicker").textContent = "Galeri perkahwinan";
      hero.querySelector(".event-meta").hidden = true;
    }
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
    ? `${numberFormat.format(total)} foto · Menunjukkan ${numberFormat.format(offset + 1)}–${numberFormat.format(offset + page.length)}`
    : `${numberFormat.format(total)} foto`;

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
    elements.emptyTitle.textContent = noSaved ? "Belum ada foto disimpan"
      : emptyGallery ? "Belum ada foto dalam galeri" : "Tiada foto dijumpai";
    elements.emptyMessage.textContent = noSaved
      ? "Tekan ikon hati pada foto yang anda mahu simpan."
      : emptyGallery ? "Foto akan muncul selepas operator selesai upload."
      : "Semak kod foto atau pilih sesi, zon dan waktu lain.";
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

get("open-qr").addEventListener("click", () => {
  elements.qrStatus.hidden = true;
  elements.qr.showModal();
});

get("copy-qr").addEventListener("click", async () => {
  const url = elements.qrLink.href;
  try {
    await navigator.clipboard.writeText(url);
    elements.qrStatus.textContent = "Pautan QR disalin.";
  } catch {
    elements.qrStatus.textContent = url;
  }
  elements.qrStatus.hidden = false;
});

renderTimeOptions();
render();

get("filter-toggle").addEventListener("click", (event) => {
  const button = event.currentTarget;
  button.setAttribute("aria-expanded", String(button.getAttribute("aria-expanded") === "false"));
});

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
  get("camera").textContent = "Ambil selfie untuk cari foto";
}
function previewSelfie(blob) {
  stopCamera();
  selfieBlob = blob;
  selfieUrl = URL.createObjectURL(blob);
  get("self-preview").src = selfieUrl;
  get("self-preview").hidden = get("match").hidden = get("cancel-selfie").hidden = false;
  get("camera").textContent = "Ambil semula";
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
    get("match-status").textContent = "Kamera browser tak tersedia. Tekan untuk buka kamera telefon.";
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
  if (!file) {status.textContent = "Pilih selfie dahulu."; return;}
  get("match").disabled = true;
  status.textContent = "Sedang mencari wajah…";
  const url = URL.createObjectURL(file);
  try {
    const image = new Image(); image.src = url; await image.decode();
    const ratio = Math.min(1, 960 / Math.max(image.width,image.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1,Math.round(image.width*ratio));
    canvas.height = Math.max(1,Math.round(image.height*ratio));
    canvas.getContext("2d").drawImage(image,0,0,canvas.width,canvas.height);
    const blob = await new Promise(resolve => canvas.toBlob(resolve,"image/jpeg",.88));
    const response = await fetch("./api/selfie",{method:"POST",headers:{"Content-Type":"image/jpeg"},body:blob});
    const result = await response.json();
    if (!response.ok) throw Error(result.error);
    resetSearch(); state.savedOnly = false; matchedIds = result.ids;
    status.textContent = result.ids.length + " kemungkinan padanan" + (result.pending ? " · "+result.pending+" foto masih menunggu indeks." : ".");
    get("clear-match").hidden = false;
    await render(); if (matchedIds.length) showResults();
  } catch(error) {status.textContent = error.message || "Selfie gagal diproses.";}
  finally {clearSelfie();URL.revokeObjectURL(url);get("match").disabled = false;}
};
get("clear-match").onclick = () => {resetSearch();render();};
