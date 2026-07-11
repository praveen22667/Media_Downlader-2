const form = document.getElementById("linkForm");
const urlInput = document.getElementById("urlInput");
const fetchBtn = document.getElementById("fetchBtn");
const statusEl = document.getElementById("status");
const resultEl = document.getElementById("result");
const thumbEl = document.getElementById("thumb");
const titleEl = document.getElementById("title");
const uploaderEl = document.getElementById("uploader");
const durationEl = document.getElementById("duration");
const formatSelect = document.getElementById("formatSelect");
const downloadBtn = document.getElementById("downloadBtn");
const progressEl = document.getElementById("progress");

let currentUrl = "";

function showStatus(message, type) {
  statusEl.textContent = message;
  statusEl.className = `status ${type}`;
  statusEl.hidden = false;
}

function hideStatus() {
  statusEl.hidden = true;
}

function formatDuration(seconds) {
  if (!seconds && seconds !== 0) return "";
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60).toString().padStart(2, "0");
  return `${m}:${s}`;
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const url = urlInput.value.trim();
  if (!url) return;

  currentUrl = url;
  resultEl.hidden = true;
  resultEl.classList.remove("ready");
  hideStatus();
  fetchBtn.disabled = true;
  fetchBtn.querySelector(".btn-label").textContent = "Reading…";
  showStatus("Reading the link…", "loading");

  try {
    const res = await fetch("/api/info", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url }),
    });
    const data = await res.json();

    if (!res.ok) {
      showStatus(data.error || "Something went wrong.", "error");
      return;
    }

    hideStatus();
    populateResult(data);
  } catch (err) {
    showStatus("Couldn't reach the server. Try again.", "error");
  } finally {
    fetchBtn.disabled = false;
    fetchBtn.querySelector(".btn-label").textContent = "Read link";
  }
});

function populateResult(data) {
  titleEl.textContent = data.title || "Untitled";
  uploaderEl.textContent = data.uploader || "Unknown source";
  durationEl.textContent = data.duration ? formatDuration(data.duration) : "";
  thumbEl.src = data.thumbnail || "";
  thumbEl.alt = data.title || "";

  formatSelect.innerHTML = "";
  (data.formats || []).forEach((f) => {
    const opt = document.createElement("option");
    opt.value = f.format_id;
    opt.textContent = f.label;
    formatSelect.appendChild(opt);
  });

  resultEl.hidden = false;
  requestAnimationFrame(() => resultEl.classList.add("ready"));
}

downloadBtn.addEventListener("click", async () => {
  if (!currentUrl) return;
  const format_id = formatSelect.value;

  downloadBtn.disabled = true;
  progressEl.hidden = false;
  hideStatus();

  try {
    const res = await fetch("/api/download", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url: currentUrl, format_id }),
    });

    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      showStatus(data.error || "Download failed.", "error");
      return;
    }

    const blob = await res.blob();
    const disposition = res.headers.get("Content-Disposition") || "";
    const match = disposition.match(/filename="?([^"]+)"?/);
    const filename = match ? match[1] : "download";

    const link = document.createElement("a");
    const objectUrl = URL.createObjectURL(blob);
    link.href = objectUrl;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(objectUrl);
  } catch (err) {
    showStatus("Download failed. Try again.", "error");
  } finally {
    downloadBtn.disabled = false;
    progressEl.hidden = true;
  }
});
