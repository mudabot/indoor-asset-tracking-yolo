const canvas = document.getElementById("floorCanvas");
const ctx = canvas.getContext("2d");

let pollPaused = false;
let lastAssets = [];
let lastAlerts = [];

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, ch => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '\"': "&quot;",
    "'": "&#39;",
  }[ch]));
}

function showError(msg) {
  const el = document.getElementById("errorBanner");
  if (!msg) {
    el.style.display = "none";
    el.textContent = "";
    return;
  }
  el.textContent = msg;
  el.style.display = "block";
}

function clamp(val, min, max) {
  return Math.min(max, Math.max(min, val));
}

function applyFilters(assets) {
  const cls = document.getElementById("filterClass").value;
  const state = document.getElementById("filterState").value;
  const q = document.getElementById("filterSearch").value.trim().toLowerCase();

  return assets.filter(a => {
    if (cls && a.class_name !== cls) return false;
    if (state && a.state !== state) return false;
    if (q) {
      const hay = `#${a.track_id} ${a.class_name ?? ""} ${a.zone ?? ""}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

function drawFloor(assets) {
  const roomW = Math.max(1, parseFloat(document.getElementById("roomW").value) || 8);
  const roomL = Math.max(1, parseFloat(document.getElementById("roomL").value) || 6);
  const pad = 40;
  const drawW = canvas.width - pad * 2;
  const drawH = canvas.height - pad * 2;

  ctx.clearRect(0, 0, canvas.width, canvas.height);

  ctx.strokeStyle = "#1e293b";
  ctx.lineWidth = 1;
  for (let x = 0; x <= roomW; x++) {
    const px = pad + (x / roomW) * drawW;
    ctx.beginPath(); ctx.moveTo(px, pad); ctx.lineTo(px, pad + drawH); ctx.stroke();
  }
  for (let y = 0; y <= roomL; y++) {
    const py = pad + drawH - (y / roomL) * drawH;
    ctx.beginPath(); ctx.moveTo(pad, py); ctx.lineTo(pad + drawW, py); ctx.stroke();
  }

  ctx.strokeStyle = "#64748b";
  ctx.lineWidth = 2;
  ctx.strokeRect(pad, pad, drawW, drawH);

  for (const a of assets) {
    if (!a.floor_xy || typeof a.floor_xy.x !== "number" || typeof a.floor_xy.y !== "number") continue;
    const fx = clamp(a.floor_xy.x, 0, roomW);
    const fy = clamp(a.floor_xy.y, 0, roomL);
    const px = pad + (fx / roomW) * drawW;
    const py = pad + drawH - (fy / roomL) * drawH;

    ctx.beginPath();
    ctx.arc(px, py, 9, 0, Math.PI * 2);
    ctx.fillStyle = a.state === "missing" ? "#f59e0b" : "#38bdf8";
    ctx.fill();

    ctx.fillStyle = "#e2e8f0";
    ctx.font = "12px sans-serif";
    ctx.fillText(`#${a.track_id} ${a.class_name}`, px + 12, py + 4);
  }
}

function renderLast() {
  const filtered = applyFilters(lastAssets);
  drawFloor(filtered);

  const uList = document.getElementById("unmappedList");
  document.getElementById("assetCount").textContent = `${filtered.length} shown`;
  uList.innerHTML = filtered.length
    ? filtered.map(a => {
        const stateClass = a.state === "missing" ? "missing" : "present";
        const xyText = a.floor_xy
          ? `(${Number(a.floor_xy.x).toFixed(2)}, ${Number(a.floor_xy.y).toFixed(2)})`
          : "unmapped";
        return `
          <li>
            <div class="item-body">
              <strong>#${esc(a.track_id)} ${esc(a.class_name)}</strong>
              <span class="badge ${stateClass}">${esc(a.state)}</span>
              <div class="meta">conf ${esc(a.confidence)} · frame ${esc(a.frame_id)} · zone ${esc(a.zone ?? "none")} · ${esc(xyText)}</div>
            </div>
          </li>
        `;
      }).join("")
    : `<li><span class="meta">No matching assets</span></li>`;

  const aList = document.getElementById("alertsList");
  document.getElementById("alertCount").textContent = `${lastAlerts.length} total`;
  aList.innerHTML = lastAlerts.length
    ? [...lastAlerts].reverse().map(al => `
        <li>
          <div class="item-body">
            <strong>${esc(al.message)}</strong>
            ${al.acknowledged ? `<span class="badge acked">acked</span>` : ""}
            <div class="meta">${esc(al.type)} · ${esc(al.severity)} · ${esc(al.elapsed_sec)}s</div>
          </div>
          ${al.acknowledged ? "" : `<button type="button" data-alert-id="${esc(al.id)}">Ack</button>`}
        </li>
      `).join("")
    : `<li><span class="meta">No alerts</span></li>`;
}

async function refreshVideoStatus() {
  try {
    const res = await fetch("/video/status");
    if (!res.ok) return;
    const st = await res.json();
    const tracking = st.tracking_enabled ? " · YOLO active" : "";
    document.getElementById("videoStatus").textContent =
      `mode: ${st.mode} · ${st.running ? "running" : "stopped"}${tracking}`;
  } catch (_) {}
}

async function refreshAll() {
  try {
    const [assetsRes, alertsRes] = await Promise.all([
      fetch("/assets"),
      fetch("/alerts"),
    ]);
    if (!assetsRes.ok || !alertsRes.ok) {
      throw new Error(`API returned ${assetsRes.status}/${alertsRes.status}`);
    }
    lastAssets = await assetsRes.json();
    lastAlerts = await alertsRes.json();
    renderLast();
    await refreshVideoStatus();
    showError("");
    document.getElementById("status").textContent =
      `${pollPaused ? "Paused · " : ""}Last update: ${new Date().toLocaleTimeString()} · ${lastAssets.length} assets · ${lastAlerts.length} alerts`;
  } catch (err) {
    showError(`Error polling API: ${err.message || err}`);
    document.getElementById("status").textContent = "Error polling API";
  }
}

function togglePoll() {
  pollPaused = !pollPaused;
  const btn = document.getElementById("pauseBtn");
  btn.textContent = pollPaused ? "Resume Poll" : "Pause Poll";
  btn.classList.toggle("primary", pollPaused);
  document.getElementById("status").textContent = pollPaused
    ? "Polling paused"
    : "Resuming poll…";
}

async function startWebcam() {
  await setVideoSource({ mode: "webcam", source: "0" });
}

async function loadVideo() {
  const path = document.getElementById("videoPath").value.trim();
  if (!path) {
    showError("Enter a video path inside data/raw_videos/ first.");
    return;
  }
  await setVideoSource({ mode: "video", source: path });
}

async function setVideoSource(payload) {
  try {
    const res = await fetch("/video/source", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.detail || `Failed (${res.status})`);
    }
    showError("");
    await refreshVideoStatus();
  } catch (err) {
    showError(`Video source error: ${err.message || err}`);
  }
}

async function stopFeed() {
  try {
    const res = await fetch("/video/stop", { method: "POST" });
    if (!res.ok) throw new Error(`Failed (${res.status})`);
    showError("");
    await refreshVideoStatus();
  } catch (err) {
    showError(`Stop feed error: ${err.message || err}`);
  }
}

async function ackAlert(alertId) {
  try {
    const res = await fetch(`/alerts/${encodeURIComponent(alertId)}/ack`, { method: "POST" });
    if (!res.ok) throw new Error(`Ack failed (${res.status})`);
    showError("");
    await refreshAll();
  } catch (err) {
    showError(`Ack error: ${err.message || err}`);
  }
}

async function resetApi() {
  try {
    const res = await fetch("/reset", { method: "DELETE" });
    if (!res.ok) throw new Error(`Reset failed (${res.status})`);
    showError("");
    await refreshAll();
  } catch (err) {
    showError(`Reset error: ${err.message || err}`);
  }
}

document.getElementById("pauseBtn").addEventListener("click", togglePoll);
document.getElementById("refreshBtn").addEventListener("click", refreshAll);
document.getElementById("exportBtn").addEventListener("click", () => {
  window.location.href = "/export/assets.csv";
});
document.getElementById("resetBtn").addEventListener("click", resetApi);
document.getElementById("webcamBtn").addEventListener("click", startWebcam);
document.getElementById("loadVideoBtn").addEventListener("click", loadVideo);
document.getElementById("stopFeedBtn").addEventListener("click", stopFeed);
document.getElementById("filterClass").addEventListener("change", renderLast);
document.getElementById("filterState").addEventListener("change", renderLast);
document.getElementById("filterSearch").addEventListener("input", renderLast);
document.getElementById("alertsList").addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-alert-id]");
  if (btn) ackAlert(btn.dataset.alertId);
});

refreshAll();
setInterval(() => {
  if (!pollPaused) refreshAll();
}, 1500);
