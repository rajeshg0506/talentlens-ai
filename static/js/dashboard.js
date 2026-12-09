/**
 * Frontend interactions for AI Resume Screening Dashboard:
 * - Chart.js initialization
 * - Drag-and-drop multi-file upload with XHR progress bar
 * - Inline status updates & candidate comparison selection
 */

document.addEventListener("DOMContentLoaded", () => {
  initDashboardCharts();
  initResumeUploader();
  initInlineStatusSelects();
  initCompareCheckboxes();
  initWeightCalculator();
});

function initDashboardCharts() {
  const statusCanvas = document.getElementById("statusChart");
  if (statusCanvas && window.DASHBOARD_DATA && typeof Chart !== "undefined") {
    const statusMap = window.DASHBOARD_DATA.statusCounts || {};
    const labels = Object.keys(statusMap);
    const values = Object.values(statusMap);

    new Chart(statusCanvas, {
      type: "doughnut",
      data: {
        labels,
        datasets: [
          {
            data: values,
            backgroundColor: [
              "#6366f1",
              "#3b82f6",
              "#8b5cf6",
              "#f59e0b",
              "#10b981",
              "#ef4444",
            ],
            borderWidth: 2,
            borderColor: "#ffffff",
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { position: "bottom", labels: { boxWidth: 12, padding: 14 } },
        },
        cutout: "62%",
      },
    });
  }

  const scoreCanvas = document.getElementById("scoreDistributionChart");
  if (scoreCanvas && window.DASHBOARD_DATA && typeof Chart !== "undefined") {
    const bucketMap = window.DASHBOARD_DATA.scoreBuckets || {};
    new Chart(scoreCanvas, {
      type: "bar",
      data: {
        labels: Object.keys(bucketMap),
        datasets: [
          {
            label: "Candidates",
            data: Object.values(bucketMap),
            backgroundColor: ["#ef4444", "#f59e0b", "#3b82f6", "#4f46e5"],
            borderRadius: 8,
            maxBarThickness: 48,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          y: { beginAtZero: true, ticks: { precision: 0 } },
          x: { grid: { display: false } },
        },
      },
    });
  }
}

function initResumeUploader() {
  const form = document.getElementById("resumeUploadForm");
  const dropZone = document.getElementById("dropZone");
  const fileInput = document.getElementById("resumeFileInput");
  const fileListEl = document.getElementById("selectedFileList");
  const uploadBtn = document.getElementById("uploadSubmitBtn");
  const progressBox = document.getElementById("uploadProgressBox");
  const progressBar = document.getElementById("uploadProgressBar");
  const progressText = document.getElementById("uploadProgressText");
  const resultsBox = document.getElementById("uploadResultsBox");

  if (!form || !dropZone || !fileInput) return;

  let stagedFiles = [];

  function renderFileList() {
    fileListEl.innerHTML = "";
    if (stagedFiles.length === 0) {
      uploadBtn.disabled = true;
      return;
    }
    uploadBtn.disabled = false;
    stagedFiles.forEach((file, idx) => {
      const sizeKb = (file.size / 1024).toFixed(1);
      const item = document.createElement("div");
      item.className = "list-group-item d-flex justify-content-between align-items-center";
      item.innerHTML = `
        <div class="d-flex align-items-center gap-2 text-truncate">
          <i class="bi bi-file-earmark-text text-primary"></i>
          <span class="fw-medium text-truncate">${escapeHtml(file.name)}</span>
          <span class="badge bg-light text-secondary border">${sizeKb} KB</span>
        </div>
        <button type="button" class="btn btn-sm btn-outline-danger remove-file-btn" data-index="${idx}">
          <i class="bi bi-x-lg"></i>
        </button>
      `;
      fileListEl.appendChild(item);
    });

    fileListEl.querySelectorAll(".remove-file-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const idx = parseInt(btn.getAttribute("data-index"), 10);
        stagedFiles.splice(idx, 1);
        renderFileList();
      });
    });
  }

  function addFiles(files) {
    for (const file of files) {
      const exists = stagedFiles.some(
        (f) => f.name === file.name && f.size === file.size
      );
      if (!exists) stagedFiles.push(file);
    }
    renderFileList();
  }

  dropZone.addEventListener("click", () => fileInput.click());

  dropZone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropZone.classList.add("dragover");
  });

  dropZone.addEventListener("dragleave", () => {
    dropZone.classList.remove("dragover");
  });

  dropZone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropZone.classList.remove("dragover");
    if (e.dataTransfer && e.dataTransfer.files.length) {
      addFiles(e.dataTransfer.files);
    }
  });

  fileInput.addEventListener("change", () => {
    if (fileInput.files.length) {
      addFiles(fileInput.files);
      fileInput.value = "";
    }
  });

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const jobSelect = document.getElementById("jobSelect");
    if (!jobSelect || !jobSelect.value) {
      alert("Please select a job opening first.");
      return;
    }
    if (stagedFiles.length === 0) {
      alert("Please select at least one PDF or DOCX resume.");
      return;
    }

    const formData = new FormData();
    formData.append("job_id", jobSelect.value);
    stagedFiles.forEach((f) => formData.append("resumes", f));

    uploadBtn.disabled = true;
    uploadBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Screening Resumes...';
    progressBox.classList.remove("d-none");
    progressBar.style.width = "0%";
    progressText.textContent = "Uploading files...";
    resultsBox.innerHTML = "";

    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/upload-resumes", true);
    xhr.setRequestHeader("X-Requested-With", "XMLHttpRequest");

    xhr.upload.onprogress = (ev) => {
      if (ev.lengthComputable) {
        const pct = Math.round((ev.loaded / ev.total) * 100);
        progressBar.style.width = `${pct}%`;
        progressBar.textContent = `${pct}%`;
        progressText.textContent =
          pct < 100 ? `Uploading (${pct}%)...` : "Extracting text & running ML matching pipeline...";
      }
    };

    xhr.onload = () => {
      uploadBtn.disabled = false;
      uploadBtn.innerHTML = '<i class="bi bi-cpu me-1"></i> Upload & Screen Resumes';

      let payload = null;
      try {
        payload = JSON.parse(xhr.responseText);
      } catch (_) {
        resultsBox.innerHTML = `<div class="alert alert-danger">Unexpected server response (${xhr.status}).</div>`;
        return;
      }

      if (xhr.status >= 400 || !payload.ok) {
        resultsBox.innerHTML = `<div class="alert alert-danger">${escapeHtml(payload.error || "Upload failed.")}</div>`;
        return;
      }

      progressBar.style.width = "100%";
      progressBar.classList.remove("progress-bar-animated");
      progressText.textContent = "Screening complete!";

      const badgeMap = {
        success: '<span class="badge bg-success">Screened</span>',
        duplicate: '<span class="badge bg-warning text-dark">Duplicate</span>',
        error: '<span class="badge bg-danger">Failed</span>',
      };

      const rowsHtml = (payload.results || [])
        .map(
          (r) => `
          <div class="list-group-item d-flex justify-content-between align-items-start gap-2">
            <div>
              <div class="fw-semibold">${escapeHtml(r.filename)}</div>
              <small class="text-muted">${escapeHtml(r.message)}</small>
            </div>
            ${badgeMap[r.status] || ""}
          </div>`
        )
        .join("");

      const s = payload.summary || { success: 0, duplicate: 0, error: 0 };
      resultsBox.innerHTML = `
        <div class="alert alert-info d-flex flex-wrap justify-content-between align-items-center gap-2 mt-3">
          <div>
            <strong>Upload Summary:</strong>
            ${s.success} screened, ${s.duplicate} duplicate(s), ${s.error} failed.
          </div>
          <a href="${escapeHtml(payload.redirect_url)}" class="btn btn-sm btn-gradient">
            View Ranked Candidates <i class="bi bi-arrow-right ms-1"></i>
          </a>
        </div>
        <div class="list-group">${rowsHtml}</div>
      `;

      if (s.success > 0) {
        stagedFiles = [];
        renderFileList();
      }
    };

    xhr.onerror = () => {
      uploadBtn.disabled = false;
      uploadBtn.innerHTML = '<i class="bi bi-cpu me-1"></i> Upload & Screen Resumes';
      resultsBox.innerHTML = `<div class="alert alert-danger">Network error during upload.</div>`;
    };

    xhr.send(formData);
  });
}

function initInlineStatusSelects() {
  document.querySelectorAll(".inline-status-select").forEach((sel) => {
    sel.addEventListener("change", async () => {
      const appId = sel.getAttribute("data-application-id");
      const newStatus = sel.value;
      sel.disabled = true;
      try {
        const resp = await fetch(`/candidates/${appId}/status`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-Requested-With": "XMLHttpRequest",
          },
          body: JSON.stringify({ status: newStatus }),
        });
        const data = await resp.json();
        if (!resp.ok || !data.ok) {
          alert(data.error || "Failed to update status.");
        }
      } catch (err) {
        alert("Could not reach server to update status.");
      } finally {
        sel.disabled = false;
      }
    });
  });
}

function initCompareCheckboxes() {
  const checkboxes = document.querySelectorAll(".compare-candidate-cb");
  const compareBtn = document.getElementById("compareSelectedBtn");
  if (!checkboxes.length || !compareBtn) return;

  function updateBtn() {
    const selected = Array.from(checkboxes)
      .filter((cb) => cb.checked)
      .map((cb) => cb.value);
    const jobId = compareBtn.getAttribute("data-job-id");
    if (selected.length >= 2) {
      compareBtn.classList.remove("disabled");
      compareBtn.href = `/compare?job_id=${encodeURIComponent(jobId)}&ids=${encodeURIComponent(selected.join(","))}`;
      compareBtn.innerHTML = `<i class="bi bi-layout-split me-1"></i> Compare Selected (${selected.length})`;
    } else {
      compareBtn.classList.add("disabled");
      compareBtn.href = "#";
      compareBtn.innerHTML = `<i class="bi bi-layout-split me-1"></i> Select 2+ to Compare`;
    }
  }

  checkboxes.forEach((cb) => cb.addEventListener("change", updateBtn));
  updateBtn();
}

function initWeightCalculator() {
  const inputs = document.querySelectorAll(".weight-input");
  const totalBadge = document.getElementById("weightTotalBadge");
  if (!inputs.length || !totalBadge) return;

  function recalc() {
    let total = 0;
    inputs.forEach((inp) => {
      const val = parseFloat(inp.value);
      if (!isNaN(val)) total += val;
    });
    const rounded = Math.round(total * 100) / 100;
    totalBadge.textContent = `Total: ${rounded}%`;
    if (Math.abs(rounded - 100) <= 0.01) {
      totalBadge.className = "badge bg-success fs-6";
    } else {
      totalBadge.className = "badge bg-danger fs-6";
    }
  }

  inputs.forEach((inp) => inp.addEventListener("input", recalc));
  recalc();
}

function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}
