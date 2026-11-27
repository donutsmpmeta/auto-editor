const form = document.getElementById("editor-form");
const fileInput = document.getElementById("video");
const dropZone = document.getElementById("drop-zone");
const fileLabel = document.getElementById("file-label");
const fileSub = document.getElementById("file-sub");
const button = document.getElementById("create-button");
const buttonLabel = document.getElementById("button-label");
const progressPanel = document.getElementById("progress-panel");
const progressFill = document.getElementById("progress-fill");
const progressNumber = document.getElementById("progress-number");
const progressMessage = document.getElementById("progress-message");
const progressTitle = document.getElementById("progress-title");
const spinner = document.getElementById("spinner");
const resultActions = document.getElementById("result-actions");
const toast = document.getElementById("toast");
let pollTimer = null;

function showToast(message) {
  toast.textContent = message; toast.classList.add("show");
  setTimeout(() => toast.classList.remove("show"), 3500);
}
function setFile(file) {
  if (!file) return;
  const allowed = /\.(mp4|mov|mkv|avi|webm|m4v)$/i.test(file.name);
  if (!allowed) { showToast("Choose a supported video file."); return; }
  if (file.size > 250 * 1024 * 1024) { showToast("This free server accepts videos up to 250 MB."); return; }
  fileInput.files = (() => { const dt = new DataTransfer(); dt.items.add(file); return dt.files; })();
  fileLabel.textContent = file.name;
  fileSub.textContent = `${(file.size / 1024 / 1024).toFixed(1)} MB · ready to edit`;
  dropZone.classList.add("dragover");
}
document.getElementById("browse").addEventListener("click", () => fileInput.click());
dropZone.addEventListener("click", (event) => { if (event.target.id !== "browse") fileInput.click(); });
fileInput.addEventListener("change", () => setFile(fileInput.files[0]));
["dragenter", "dragover"].forEach(name => dropZone.addEventListener(name, e => { e.preventDefault(); dropZone.classList.add("dragover"); }));
["dragleave", "drop"].forEach(name => dropZone.addEventListener(name, e => { e.preventDefault(); if (name === "drop") setFile(e.dataTransfer.files[0]); else dropZone.classList.remove("dragover"); }));

function setProgress(percent, message) {
  progressFill.style.width = `${percent}%`; progressNumber.textContent = `${percent}%`;
  progressMessage.textContent = message;
}
async function pollJob(jobId) {
  try {
    const response = await fetch(`/api/jobs/${jobId}`);
    const job = await response.json();
    if (!response.ok) throw new Error(job.detail || "Could not check job status.");
    setProgress(job.progress || 0, job.message || "Processing…");
    if (job.status === "complete") {
      clearInterval(pollTimer); spinner.classList.add("done");
      progressTitle.textContent = "Your edit is ready";
      resultActions.classList.remove("hidden");
      document.getElementById("download-link").href = `/api/jobs/${jobId}/download`;
      button.disabled = false; buttonLabel.textContent = "Create another edit";
      showToast("Your video is ready to download.");
    } else if (job.status === "error") {
      clearInterval(pollTimer); spinner.classList.add("done");
      progressTitle.textContent = "We couldn't finish this edit";
      button.disabled = false; buttonLabel.textContent = "Try again";
      showToast(job.message || "Processing failed.");
    }
  } catch (error) {
    clearInterval(pollTimer); spinner.classList.add("done");
    progressMessage.textContent = error.message;
    button.disabled = false; buttonLabel.textContent = "Try again";
  }
}
form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const file = fileInput.files[0];
  if (!file) { showToast("Add a video before creating your edit."); return; }
  const duration = Number(document.getElementById("duration").value);
  if (!Number.isInteger(duration) || duration < 15 || duration > 600) { showToast("Target length must be 15–600 seconds."); return; }
  const data = new FormData();
  data.append("video", file);
  ["duration", "pace", "ratio", "title"].forEach(id => data.append(id, document.getElementById(id).value));
  data.append("intro", document.getElementById("intro").checked);
  data.append("speed", document.getElementById("speed").checked);
  button.disabled = true; buttonLabel.textContent = "Uploading footage…";
  progressPanel.classList.remove("hidden"); resultActions.classList.add("hidden");
  spinner.classList.remove("done"); progressTitle.textContent = "Your edit is in progress"; setProgress(0, "Uploading your footage…");
  try {
    const response = await fetch("/api/jobs", { method: "POST", body: data });
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || "Upload failed.");
    buttonLabel.textContent = "Creating your edit…";
    pollTimer = setInterval(() => pollJob(result.job_id), 1800);
    pollJob(result.job_id);
  } catch (error) {
    button.disabled = false; buttonLabel.textContent = "Create my gaming edit";
    progressTitle.textContent = "Upload failed"; spinner.classList.add("done");
    progressMessage.textContent = error.message; showToast(error.message);
  }
});
document.getElementById("again").addEventListener("click", () => {
  progressPanel.classList.add("hidden"); fileInput.value = "";
  fileLabel.textContent = "Drop your video here"; fileSub.innerHTML = 'or <button type="button" class="text-button" id="browse">browse files</button>';
  document.getElementById("browse").addEventListener("click", () => fileInput.click());
  dropZone.classList.remove("dragover"); buttonLabel.textContent = "Create my gaming edit";
  window.scrollTo({top: document.querySelector(".workspace").offsetTop - 20, behavior: "smooth"});
});
