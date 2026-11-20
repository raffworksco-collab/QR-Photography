"use strict";

const form = document.getElementById("batch");
const input = document.getElementById("files");
const summary = document.getElementById("batch-status");
const rows = document.getElementById("batch-list");
const retry = document.getElementById("retry");
const controls = [...form.elements];
let entries = [];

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
        body
      });
      const result = await response.json();
      if (response.ok) return result;
      if (response.status < 500 || attempt === 2) throw new Error(result.error);
    } catch (error) {
      if (!(error instanceof TypeError)) throw error;
      if (attempt === 2) throw new Error("Sambungan terputus. Klik cuba semula selepas sambung balik.");
    }
    await new Promise((resolve) => setTimeout(resolve, 1000 * (attempt + 1)));
  }
}

function updateSummary() {
  const counts = { waiting: 0, working: 0, live: 0, duplicate: 0, failed: 0 };
  for (const entry of entries) counts[entry.status] += 1;
  summary.textContent =
    `${counts.waiting} menunggu · ${counts.working} diproses · ${counts.live} live · ` +
    `${counts.duplicate} sudah ada · ${counts.failed} gagal`;
  retry.hidden = !counts.failed;
}

function updateEntry(entry, status, label) {
  entry.status = status;
  entry.row.textContent = `${entry.file.name} · ${label}`;
  updateSummary();
}

async function runBatch(pending) {
  controls.forEach((control) => { control.disabled = true; });
  try {
    for (const entry of pending) {
      updateEntry(entry, "working", "Sedang diproses");
      try {
        const { code, duplicate } = await sendPhoto(entry);
        updateEntry(entry, duplicate ? "duplicate" : "live", `${code} · ${duplicate ? "Sudah ada" : "Live"}`);
      } catch (error) {
        updateEntry(entry, "failed", error.message);
      }
    }
  } finally {
    controls.forEach((control) => { control.disabled = false; });
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  const data = new FormData(form);
  const metadata = Object.fromEntries(["session", "zone", "fallback"].map((name) => [name, data.get(name)]));
  entries = Array.from(input.files, (file) => ({
    file, metadata, status: "waiting", row: document.createElement("li")
  }));
  for (const entry of entries) entry.row.textContent = `${entry.file.name} · Menunggu`;
  rows.replaceChildren(...entries.map((entry) => entry.row));
  updateSummary();
  runBatch(entries);
});

retry.addEventListener("click", () => {
  const failed = entries.filter((entry) => entry.status === "failed");
  for (const entry of failed) {
    entry.metadata.fallback = document.getElementById("fallback").value;
    updateEntry(entry, "waiting", "Menunggu");
  }
  runBatch(failed);
});
