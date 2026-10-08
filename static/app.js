const form = document.querySelector("#downloadForm");
const startButton = document.querySelector("#startButton");
const output = document.querySelector("#output");
const files = document.querySelector("#files");
const jobTitle = document.querySelector("#jobTitle");
const meterBar = document.querySelector("#meterBar");
const statusStrip = document.querySelector("#statusStrip");
const refreshFiles = document.querySelector("#refreshFiles");

let pollTimer = null;
let activeJobId = null;

function setToolStatus(status) {
  const missing = [];
  if (!status.ytDlp) missing.push("yt-dlp");
  if (!status.ffmpeg) missing.push("ffmpeg");

  if (missing.length) {
    statusStrip.innerHTML = `<span class="dot bad"></span><span>Missing ${missing.join(", ")}</span>`;
    startButton.disabled = true;
    return;
  }

  statusStrip.innerHTML = '<span class="dot"></span><span>Tools ready</span>';
}

function renderEvents(events) {
  output.innerHTML = "";
  if (!events.length) {
    output.innerHTML = '<p class="muted">Logs will appear here while a batch is running.</p>';
    return;
  }
  for (const event of events) {
    const line = document.createElement("p");
    line.textContent = event;
    output.appendChild(line);
  }
  output.scrollTop = output.scrollHeight;
}

function renderFiles(fileList) {
  files.innerHTML = "";
  if (!fileList.length) {
    files.innerHTML = '<p class="muted">No completed downloads yet.</p>';
    return;
  }
  for (const file of fileList) {
    const link = document.createElement("a");
    link.className = "file-link";
    link.href = `/download?file=${encodeURIComponent(file)}`;
    link.innerHTML = `<span>${file}</span><strong>Save</strong>`;
    files.appendChild(link);
  }
}

function progressFromEvents(job) {
  if (job.status === "finished") return 100;
  if (job.status === "failed") return job.files.length ? 100 : 0;
  if (job.total) return Math.max(8, Math.round((job.completed / job.total) * 100));
  const text = job.events.join("\n");
  const matches = [...text.matchAll(/\[download\]\s+([0-9.]+)%/g)];
  if (!matches.length) return job.status === "running" ? 12 : 0;
  return Math.max(12, Number(matches.at(-1)[1]));
}

async function loadStatus() {
  const response = await fetch("/api/status");
  setToolStatus(await response.json());
}

async function loadFiles() {
  const response = await fetch("/api/files");
  const data = await response.json();
  renderFiles(data.files);
}

async function pollJob() {
  if (!activeJobId) return;
  const response = await fetch(`/api/jobs/${activeJobId}`);
  const job = await response.json();

  jobTitle.textContent =
    job.status === "running"
      ? `${job.format.toUpperCase()} batch running`
      : job.status === "finished"
        ? job.errors.length
          ? `Finished: ${job.completed}/${job.total} downloaded`
          : "Finished"
        : job.status === "failed"
          ? "Failed"
          : "Queued";

  meterBar.style.width = `${progressFromEvents(job)}%`;
  renderEvents(job.events);
  renderFiles(job.files);

  if (job.status === "finished" || job.status === "failed") {
    clearInterval(pollTimer);
    pollTimer = null;
    startButton.disabled = false;
    startButton.textContent = "Start Download";
    await loadFiles();
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const formData = new FormData(form);
  const urls = String(formData.get("urls") || "")
    .split(/\n|,/)
    .map((url) => url.trim())
    .filter(Boolean);
  const format = String(formData.get("format") || "mp4");
  const includePlaylists = document.querySelector("#includePlaylists").checked;

  startButton.disabled = true;
  startButton.textContent = "Starting...";
  jobTitle.textContent = "Starting";
  meterBar.style.width = "4%";

  const response = await fetch("/api/download", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ urls, format, includePlaylists }),
  });
  const data = await response.json();

  if (!response.ok) {
    renderEvents([data.error || "Could not start download."]);
    startButton.disabled = false;
    startButton.textContent = "Start Download";
    jobTitle.textContent = "Ready";
    meterBar.style.width = "0%";
    return;
  }

  activeJobId = data.id;
  renderEvents(data.events || []);
  pollTimer = setInterval(pollJob, 1000);
  await pollJob();
});

refreshFiles.addEventListener("click", loadFiles);

loadStatus().catch(() => {
  statusStrip.innerHTML = '<span class="dot bad"></span><span>Server unavailable</span>';
});
loadFiles();
