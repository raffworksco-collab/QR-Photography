"use strict";

const form = document.getElementById("batch");
const singleInput = document.getElementById("files");
const folderInput = document.getElementById("folder");
const singlePicker = document.getElementById("single-picker");
const bulkPicker = document.getElementById("bulk-picker");
const selectionStatus = document.getElementById("selection-status");
const progress = document.getElementById("batch-progress");
const upload = document.getElementById("upload");
const summary = document.getElementById("batch-status");
const rows = document.getElementById("batch-list");
const retry = document.getElementById("retry");
const pause = document.getElementById("pause-batch");
const resume = document.getElementById("resume-batch");
const batchMessage = document.getElementById("batch-message");
const controls = [...form.elements];
const batchStates = ["waiting", "working", "live", "held", "duplicate", "failed"];
let entries = [];
let selectedFiles = [];
let counts = Object.fromEntries(batchStates.map((state) => [state, 0]));
let running = false;
let pauseRequested = false;

class UploadInterrupted extends Error {}

function refreshSelection() {
  const bulk = form.elements.mode.value === "bulk";
  const input = bulk ? folderInput : singleInput;
  singlePicker.hidden = bulk;
  bulkPicker.hidden = !bulk;
  singleInput.disabled = bulk;
  folderInput.disabled = !bulk;
  singleInput.required = !bulk;
  folderInput.required = bulk;

  selectedFiles = Array.from(input.files).filter((file) => /\.jpe?g$/i.test(file.name));
  selectionStatus.hidden = input.files.length === 0;
  const ignored = input.files.length - selectedFiles.length;
  selectionStatus.textContent = `${selectedFiles.length} JPG dipilih` +
    (ignored ? ` · ${ignored} fail lain dilangkau` : "");
  upload.disabled = selectedFiles.length === 0;
  upload.textContent = bulk ? "Upload folder" : "Upload JPG";
}

function resizedJpeg(image, limit, quality) {
  const scale = Math.min(1, limit / Math.max(image.naturalWidth, image.naturalHeight));
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(image.naturalWidth * scale));
  canvas.height = Math.max(1, Math.round(image.naturalHeight * scale));
  canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
  return new Promise((resolve, reject) => {
    canvas.toBlob((blob) => {
      if (blob) resolve(blob);
      else reject(new Error("Browser gagal menghasilkan preview."));
    }, "image/jpeg", quality);
  });
}

async function variants(file) {
  const source = URL.createObjectURL(file);
  try {
    const image = new Image();
    image.src = source;
    await image.decode();
    return {
      thumb: await resizedJpeg(image, 480, .76),
      preview: await resizedJpeg(image, 1440, .84)
    };
  } catch {
    throw new Error("JPG tak dapat dibuka atau diproses.");
  } finally {
    URL.revokeObjectURL(source);
  }
}

async function sendPhoto(entry) {
  if (!/\.jpe?g$/i.test(entry.file.name) || entry.file.size > 40 * 1024 * 1024) {
    throw new Error("Pilih JPG sehingga 40 MB.");
  }

  const body = new FormData();
  body.append("original", entry.file);
  for (const [name, blob] of Object.entries(await variants(entry.file))) {
    body.append(name, blob, name + ".jpg");
  }
  for (const [name, value] of Object.entries(entry.metadata)) body.append(name, value);

  for (let attempt = 0; attempt < 3; attempt += 1) {
    try {
      const response = await fetch("./api/import", {
        method: "POST",
        headers: { "X-QR-Upload": "1" },
        signal: AbortSignal.timeout(120000),
        body
      });
      const result = await response.json().catch(() => null);
      if (response.ok && !result) throw new TypeError("Respons upload tidak lengkap.");
      if (response.ok) return result;
      if (!result && response.status >= 500) throw new TypeError("Server belum tersedia.");
      if (response.status < 500) throw new Error(result?.error || "Server menolak fail ini.");
      if (attempt === 2 || pauseRequested) {
        throw new UploadInterrupted(result?.error || "Server belum tersedia.");
      }
    } catch (error) {
      if (!(error instanceof TypeError) && error.name !== "TimeoutError") throw error;
      if (attempt === 2 || error.name === "TimeoutError" || pauseRequested) {
        throw new UploadInterrupted("Upload belum disahkan. Semak sambungan dan cuba semula.");
      }
    }
    await new Promise((resolve) => setTimeout(resolve, 1000 * (attempt + 1)));
  }
}

function updateSummary() {
  const finished = entries.length - counts.waiting - counts.working;
  progress.hidden = !entries.length;
  progress.max = Math.max(1, entries.length);
  progress.value = finished;
  summary.textContent =
    `${finished}/${entries.length} diproses · ${counts.live} Live · ${counts.held} ditahan · ` +
    `${counts.duplicate} sudah ada · ${counts.failed} gagal · ${counts.working} sedang diproses · ${counts.waiting} menunggu`;
  retry.hidden = !counts.failed;
  retry.disabled = running;
  resume.hidden = running || !counts.waiting;
  resume.disabled = running;
  pause.hidden = !running;
  pause.disabled = pauseRequested;
}

function updateEntry(entry, status, label) {
  counts[entry.status] -= 1;
  counts[status] += 1;
  entry.status = status;
  entry.row.textContent = `${entry.path} · ${label}`;
  updateSummary();
}

async function runBatch(pending) {
  if (running || !pending.length) return;
  running = true;
  pauseRequested = false;
  batchMessage.textContent = "";
  controls.forEach((control) => { control.disabled = true; });
  updateSummary();
  try {
    for (const entry of pending) {
      if (pauseRequested) break;
      updateEntry(entry, "working", "Sedang diproses");
      try {
        const { code, duplicate, visible } = await sendPhoto(entry);
        const status = duplicate ? "duplicate" : visible ? "live" : "held";
        updateEntry(entry, status, `${code} · ${duplicate ? "Sudah ada" : visible ? "Live" : "Ditahan"}`);
      } catch (error) {
        updateEntry(entry, "failed", error.message);
        if (error instanceof UploadInterrupted) {
          batchMessage.textContent = "Batch dijeda. Semak mesej pada fail yang gagal, cuba semula, kemudian sambung fail menunggu.";
          break;
        }
      }
    }
    if (pauseRequested && batchMessage.textContent === "Menunggu fail semasa selesai…") {
      batchMessage.textContent = counts.waiting ? "Batch dijeda. Tekan Sambung fail menunggu untuk teruskan." : "";
    }
  } finally {
    running = false;
    pauseRequested = false;
    controls.forEach((control) => { control.disabled = false; });
    refreshSelection();
    updateSummary();
    window.dispatchEvent(new Event("batch-done"));
  }
}

form.addEventListener("change", (event) => {
  if (event.target.name === "mode" || event.target.type === "file") refreshSelection();
});

form.addEventListener("submit", (event) => {
  event.preventDefault();
  if (running || !selectedFiles.length) return;
  if ((counts.waiting || counts.failed) &&
      !confirm("Batch ini masih ada fail menunggu atau gagal. Gantikan dengan batch baharu?")) return;
  const data = new FormData(form);
  const metadata = Object.fromEntries(["session", "zone", "fallback", "prefix"].map((name) => [name, data.get(name)]));
  metadata.hold = "event";
  entries = selectedFiles.map((file) => ({
    file, metadata, path: file.webkitRelativePath || file.name,
    status: "waiting", row: document.createElement("li")
  }));
  counts = Object.fromEntries(batchStates.map((state) => [state, 0]));
  counts.waiting = entries.length;
  const list = document.createDocumentFragment();
  for (const entry of entries) {
    entry.row.textContent = `${entry.path} · Menunggu`;
    list.appendChild(entry.row);
  }
  rows.replaceChildren(list);
  updateSummary();
  runBatch(entries);
});

retry.addEventListener("click", () => {
  if (running) return;
  const failed = entries.filter((entry) => entry.status === "failed");
  for (const entry of failed) {
    entry.metadata.fallback = document.getElementById("fallback").value;
    updateEntry(entry, "waiting", "Menunggu");
  }
  runBatch(failed);
});

pause.addEventListener("click", () => {
  pauseRequested = true;
  pause.disabled = true;
  batchMessage.textContent = "Menunggu fail semasa selesai…";
});
resume.addEventListener("click", () => runBatch(entries.filter((entry) => entry.status === "waiting")));
window.addEventListener("beforeunload", (event) => {
  if (running || counts.waiting || counts.failed) event.preventDefault();
});

refreshSelection();

const phoneDialog = document.getElementById("phone-dialog");
const phoneQR = document.getElementById("phone-qr");
document.getElementById("pair-phone").onclick = async () => {
  const status = document.getElementById("phone-status");
  const fields = form.elements;
  const settings = {prefix:fields.prefix.value, session:fields.session.value, zone:fields.zone.value};
  status.textContent = "Menyediakan pairing…";
  phoneQR.hidden = true;
  phoneDialog.showModal();
  try {
    const response = await fetch("./api/photographer/pair", {method:"POST",
      headers:{"Content-Type":"application/json","X-QR-Upload":"1"},body:JSON.stringify(settings)});
    if (!response.ok) throw Error((await response.json()).error);
    if (phoneQR.src.startsWith("blob:")) URL.revokeObjectURL(phoneQR.src);
    phoneQR.src = URL.createObjectURL(await response.blob());
    phoneQR.hidden = false;
    status.textContent = settings.prefix+" · "+settings.session+" · "+settings.zone+
      ". Dalam app jurugambar, tekan Imbas QR Operator pada Wi-Fi event.";
  } catch (err) { status.textContent = err.message; }
};
