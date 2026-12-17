const SECTION_META = {
  overview: ["Overview", "Monitor download activity, queue batches, and inspect history."],
  bulk: ["Bulk Download", "Queue multiple profiles, posts, reels, and hashtags in one batch."],
  profile: ["Profile Download", "Download posts from one or more public Instagram profiles."],
  post: ["Post / Reel Download", "Download individual posts or reels by URL or shortcode."],
  history: ["Download History", "Filter past downloads, verify folder paths, and review errors."],
  settings: ["Settings", "Configure output folders, duplicate protection, and appearance."],
};

let currentSettings = {};
const activePollers = new Map();

async function apiFetch(url, options = {}) {
  const response = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.error || `Request failed (${response.status})`);
  }
  return data;
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function showToast(message, isError = false) {
  const container = document.getElementById("toastContainer");
  const toast = document.createElement("div");
  toast.className = `toast${isError ? " error" : ""}`;
  toast.textContent = message;
  container.appendChild(toast);
  setTimeout(() => toast.remove(), 4000);
}

function applyTheme(theme) {
  const safeTheme = theme === "light" ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", safeTheme);
  const toggleBtn = document.getElementById("themeToggleBtn");
  toggleBtn.textContent = safeTheme === "dark" ? "Switch to Light Theme" : "Switch to Dark Theme";
  const select = document.getElementById("settingTheme");
  if (select) select.value = safeTheme;
}

function switchSection(sectionId) {
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.section === sectionId);
  });
  document.querySelectorAll(".view-section").forEach((panel) => {
    panel.classList.toggle("active", panel.id === `section-${sectionId}`);
  });
  const [title, subtitle] = SECTION_META[sectionId] || SECTION_META.overview;
  document.getElementById("pageTitle").textContent = title;
  document.getElementById("pageSubtitle").textContent = subtitle;
  document.getElementById("sidebar").classList.remove("open");

  if (sectionId === "history") loadHistory();
  if (sectionId === "settings") loadLogs();
  if (sectionId === "overview") refreshOverview();
}

function renderJobCard(job) {
  const rows = (job.items || [])
    .map(
      (item) => `
      <tr>
        <td><code>${escapeHtml(item.kind)}</code></td>
        <td>${escapeHtml(item.canonical_url || item.raw_input)}</td>
        <td><span class="status-pill badge-${escapeHtml(item.status)}">${escapeHtml(item.status)}</span></td>
        <td>${escapeHtml(item.items_downloaded)}</td>
        <td>${escapeHtml(item.output_path || item.error || "—")}</td>
      </tr>`
    )
    .join("");

  return `
    <div class="panel-header" style="margin-bottom: 8px;">
      <div>
        <strong>Job #${escapeHtml(job.job_id)}</strong>
        <span class="status-pill badge-${escapeHtml(job.status)}">${escapeHtml(job.status)}</span>
        <p class="muted">
          ${escapeHtml(job.processed_items)}/${escapeHtml(job.total_items)} targets processed ·
          ${escapeHtml(job.completed_items)} completed ·
          ${escapeHtml(job.skipped_items)} skipped ·
          ${escapeHtml(job.failed_items)} failed ·
          ${escapeHtml(job.media_downloaded)} media item(s)
        </p>
      </div>
      <span><strong>${escapeHtml(job.progress_percent)}%</strong></span>
    </div>
    ${job.current_target ? `<p class="muted">Downloading: <code>${escapeHtml(job.current_target)}</code></p>` : ""}
    <div class="progress-track">
      <div class="progress-fill" style="width: ${Number(job.progress_percent || 0)}%"></div>
    </div>
    <div class="table-wrap">
      <table class="data-table">
        <thead>
          <tr><th>Type</th><th>Target</th><th>Status</th><th>Items</th><th>Output / Error</th></tr>
        </thead>
        <tbody>${rows || '<tr><td colspan="5" class="empty-cell">No items</td></tr>'}</tbody>
      </table>
    </div>
  `;
}

function pollJob(jobId, containerId) {
  const container = document.getElementById(containerId);
  container.classList.remove("hidden");

  if (activePollers.has(containerId)) {
    clearInterval(activePollers.get(containerId));
  }

  const update = async () => {
    try {
      const job = await apiFetch(`/api/jobs/${encodeURIComponent(jobId)}`);
      container.innerHTML = renderJobCard(job);
      if (job.status !== "queued" && job.status !== "running") {
        clearInterval(activePollers.get(containerId));
        activePollers.delete(containerId);
        refreshOverview();
        loadHistory();
      }
    } catch (err) {
      clearInterval(activePollers.get(containerId));
      activePollers.delete(containerId);
      showToast(err.message, true);
    }
  };

  update();
  activePollers.set(containerId, setInterval(update, 1000));
}

async function runStorageCheck(targetContainerId, customPath = null) {
  const box = document.getElementById(targetContainerId);
  if (!box) return;
  box.classList.remove("hidden");
  const query = customPath ? `?path=${encodeURIComponent(customPath)}` : "";
  try {
    const info = await apiFetch(`/api/storage-check${query}`);
    const accessOk = info.readable && info.writable;
    box.innerHTML = `
      <div class="panel-header" style="margin-bottom: 6px;">
        <div>
          <strong>Destination Folder:</strong> <code>${escapeHtml(info.resolved_path)}</code>
        </div>
        <span class="status-pill ${accessOk ? "status-ok" : "status-err"}">
          ${accessOk ? "Read & Write OK" : "Access Restricted"}
        </span>
      </div>
      <p class="muted">
        Readable: <strong>${info.readable ? "Yes" : "No"}</strong> ·
        Writable: <strong>${info.writable ? "Yes" : "No"}</strong> ·
        Subfolder organization: <strong>${info.organized_folders ? "Enabled" : "Flat"}</strong> ·
        Files currently in folder: <strong>${escapeHtml(info.file_count)}</strong>
        ${info.error ? `· Error: <span style="color: var(--danger);">${escapeHtml(info.error)}</span>` : ""}
      </p>
    `;
  } catch (err) {
    box.innerHTML = `<span style="color: var(--danger);">${escapeHtml(err.message)}</span>`;
  }
}

async function refreshOverview() {
  try {
    const [stats, jobsPayload] = await Promise.all([
      apiFetch("/api/stats"),
      apiFetch("/api/jobs?limit=1"),
    ]);
    await runStorageCheck("overviewStorageBox");
    document.getElementById("statMediaItems").textContent = stats.total_media_items ?? 0;
    document.getElementById("statCompleted").textContent = stats.completed_count ?? 0;
    document.getElementById("statSkipped").textContent = stats.skipped_duplicates_count ?? 0;
    document.getElementById("statFailed").textContent = stats.failed_count ?? 0;

    const overviewContainer = document.getElementById("overviewJobContainer");
    const latest = (jobsPayload.jobs || [])[0];
    if (latest) {
      overviewContainer.classList.remove("empty-state");
      overviewContainer.innerHTML = renderJobCard(latest);
    }
    const pill = document.getElementById("serverStatusPill");
    pill.textContent = stats.active_jobs > 0 ? `Running (${stats.active_jobs})` : "Connected";
    pill.className = `status-pill ${stats.active_jobs > 0 ? "badge-running" : "status-ok"}`;
  } catch (err) {
    const pill = document.getElementById("serverStatusPill");
    pill.textContent = "Disconnected";
    pill.className = "status-pill status-err";
  }
}

async function loadSettings() {
  currentSettings = await apiFetch("/api/settings");
  applyTheme(currentSettings.theme);

  document.getElementById("settingOutputDir").value = currentSettings.output_dir || "downloads";
  document.getElementById("settingMaxCount").value = currentSettings.default_max_count ?? "";
  document.getElementById("settingDelay").value = currentSettings.request_delay_seconds ?? 0;
  document.getElementById("settingOrganized").checked = Boolean(currentSettings.organized_folders);
  document.getElementById("settingSkipDuplicates").checked = Boolean(currentSettings.skip_duplicates);

  document.getElementById("bulkSkipDuplicates").checked = Boolean(currentSettings.skip_duplicates);
  document.getElementById("bulkOrganized").checked = Boolean(currentSettings.organized_folders);
}

async function loadHistory() {
  const search = document.getElementById("historySearch").value.trim();
  const status = document.getElementById("historyStatusFilter").value;
  const kind = document.getElementById("historyKindFilter").value;

  const params = new URLSearchParams();
  if (search) params.set("search", search);
  if (status) params.set("status", status);
  if (kind) params.set("kind", kind);

  const payload = await apiFetch(`/api/history?${params.toString()}`);
  const tbody = document.getElementById("historyTableBody");
  const entries = payload.entries || [];
  if (!entries.length) {
    tbody.innerHTML = '<tr><td colspan="6" class="empty-cell">No matching download history records.</td></tr>';
    return;
  }

  tbody.innerHTML = entries
    .map(
      (entry) => `
      <tr>
        <td>${escapeHtml(entry.timestamp)}</td>
        <td><code>${escapeHtml(entry.kind)}</code></td>
        <td>${escapeHtml(entry.canonical_url || entry.raw_input)}</td>
        <td><span class="status-pill badge-${escapeHtml(entry.status)}">${escapeHtml(entry.status)}</span></td>
        <td>${escapeHtml(entry.items_downloaded)}</td>
        <td>${escapeHtml(entry.output_path || entry.error || "—")}</td>
      </tr>`
    )
    .join("");
}

async function loadLogs() {
  const payload = await apiFetch("/api/logs?limit=60");
  const box = document.getElementById("logsBox");
  const logs = payload.logs || [];
  box.textContent = logs.length ? logs.map((l) => l.formatted).join("\n") : "No log entries yet.";
}

async function previewBulkValidation() {
  const inputs = document.getElementById("bulkInputs").value;
  const box = document.getElementById("bulkPreviewBox");
  try {
    const res = await apiFetch("/api/validate", {
      method: "POST",
      body: JSON.stringify({ inputs }),
    });
    const archivedSet = new Set(res.already_downloaded_keys || []);
    const invalidHtml = (res.invalid_items || [])
      .map((i) => `<li><code>${escapeHtml(i.raw_input)}</code> — ${escapeHtml(i.error)}</li>`)
      .join("");
    box.classList.remove("hidden");
    box.innerHTML = `
      <strong>Validation Preview:</strong>
      ${escapeHtml(res.summary.valid_count)} valid target(s),
      ${escapeHtml(res.summary.duplicate_count)} duplicate(s) in batch,
      ${escapeHtml(archivedSet.size)} already in archive,
      ${escapeHtml(res.summary.invalid_count)} invalid line(s).
      ${invalidHtml ? `<ul style="margin:8px 0 0; color: var(--danger);">${invalidHtml}</ul>` : ""}
    `;
  } catch (err) {
    showToast(err.message, true);
  }
}

async function submitJob({ inputs, mode, expectedKind, maxCount, outputDir, skipDuplicates, organizedFolders, containerId }) {
  const body = {
    inputs,
    mode,
    expected_kind: expectedKind || null,
    max_count: maxCount ? Number(maxCount) : null,
    output_dir: outputDir ? outputDir.trim() : null,
    skip_duplicates: skipDuplicates,
    organized_folders: organizedFolders,
  };
  const job = await apiFetch("/api/jobs", {
    method: "POST",
    body: JSON.stringify(body),
  });
  showToast(`Queued job #${job.job_id}`);
  pollJob(job.job_id, containerId);
}

document.addEventListener("DOMContentLoaded", async () => {
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => switchSection(btn.dataset.section));
  });
  document.querySelectorAll("[data-jump]").forEach((btn) => {
    btn.addEventListener("click", () => switchSection(btn.dataset.jump));
  });
  document.getElementById("mobileMenuBtn").addEventListener("click", () => {
    document.getElementById("sidebar").classList.toggle("open");
  });

  document.getElementById("themeToggleBtn").addEventListener("click", async () => {
    const current = document.documentElement.getAttribute("data-theme") || "dark";
    const next = current === "dark" ? "light" : "dark";
    applyTheme(next);
    try {
      currentSettings = await apiFetch("/api/settings", {
        method: "POST",
        body: JSON.stringify({ theme: next }),
      });
    } catch (err) {
      showToast(err.message, true);
    }
  });

  document.getElementById("validateBulkBtn").addEventListener("click", previewBulkValidation);

  document.getElementById("bulkForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await submitJob({
        inputs: document.getElementById("bulkInputs").value,
        mode: "bulk",
        maxCount: document.getElementById("bulkMaxCount").value,
        outputDir: document.getElementById("bulkOutputDir").value,
        skipDuplicates: document.getElementById("bulkSkipDuplicates").checked,
        organizedFolders: document.getElementById("bulkOrganized").checked,
        containerId: "bulkJobBox",
      });
    } catch (err) {
      showToast(err.message, true);
    }
  });

  document.getElementById("profileForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await submitJob({
        inputs: document.getElementById("profileInputs").value,
        mode: "profile",
        expectedKind: "profile",
        maxCount: document.getElementById("profileMaxCount").value,
        outputDir: document.getElementById("profileOutputDir").value,
        containerId: "profileJobBox",
      });
    } catch (err) {
      showToast(err.message, true);
    }
  });

  document.getElementById("postForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await submitJob({
        inputs: document.getElementById("postInputs").value,
        mode: "post",
        expectedKind: "post",
        outputDir: document.getElementById("postOutputDir").value,
        containerId: "postJobBox",
      });
    } catch (err) {
      showToast(err.message, true);
    }
  });

  document.getElementById("settingsForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const maxVal = document.getElementById("settingMaxCount").value.trim();
      currentSettings = await apiFetch("/api/settings", {
        method: "POST",
        body: JSON.stringify({
          output_dir: document.getElementById("settingOutputDir").value.trim(),
          default_max_count: maxVal ? Number(maxVal) : null,
          theme: document.getElementById("settingTheme").value,
          request_delay_seconds: Number(document.getElementById("settingDelay").value || 0),
          organized_folders: document.getElementById("settingOrganized").checked,
          skip_duplicates: document.getElementById("settingSkipDuplicates").checked,
        }),
      });
      applyTheme(currentSettings.theme);
      showToast("Settings saved.");
      await runStorageCheck("settingsStorageBox", currentSettings.output_dir);
      await runStorageCheck("overviewStorageBox");
    } catch (err) {
      showToast(err.message, true);
    }
  });

  document.getElementById("overviewStorageCheckBtn").addEventListener("click", () => {
    runStorageCheck("overviewStorageBox");
  });

  document.getElementById("testStorageBtn").addEventListener("click", () => {
    const customPath = document.getElementById("settingOutputDir").value.trim();
    runStorageCheck("settingsStorageBox", customPath || null);
  });

  document.getElementById("resetSettingsBtn").addEventListener("click", async () => {
    try {
      currentSettings = await apiFetch("/api/settings/reset", { method: "POST", body: "{}" });
      await loadSettings();
      showToast("Settings restored to defaults.");
    } catch (err) {
      showToast(err.message, true);
    }
  });

  document.getElementById("refreshHistoryBtn").addEventListener("click", loadHistory);
  document.getElementById("historySearch").addEventListener("input", loadHistory);
  document.getElementById("historyStatusFilter").addEventListener("change", loadHistory);
  document.getElementById("historyKindFilter").addEventListener("change", loadHistory);

  document.getElementById("clearHistoryBtn").addEventListener("click", async () => {
    if (!confirm("Clear all recorded download history and duplicate archive keys?")) return;
    await apiFetch("/api/history", { method: "DELETE" });
    await loadHistory();
    await refreshOverview();
    showToast("Download history cleared.");
  });

  document.getElementById("refreshLogsBtn").addEventListener("click", loadLogs);

  try {
    await loadSettings();
    await refreshOverview();
    await loadHistory();
  } catch (err) {
    showToast(err.message, true);
  }
});
