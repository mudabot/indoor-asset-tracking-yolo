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

const TEAL = "#0e9f86", RED = "#d93b5a", INK = "#10243b";
const TITLES = { map: "Live map", cameras: "Cameras", alerts: "Alerts" };
let lastVideo = null;

function rr(x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

function drawGlyph(cls, px, py, missing) {
  const col = missing ? RED : TEAL;
  const fill = missing ? "#fff7f8" : "#ddf3ee";
  ctx.save();
  ctx.translate(px, py);
  ctx.lineWidth = 2.6;
  ctx.strokeStyle = col;
  ctx.fillStyle = fill;
  ctx.setLineDash(missing ? [6, 5] : []);
  if (cls === "person") {
    ctx.beginPath(); ctx.arc(0, 0, 15, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
  } else if (cls === "laptop") {
    rr(-20, -13, 40, 26, 6); ctx.fill(); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(-20, 5); ctx.lineTo(20, 5); ctx.stroke();
  } else if (cls === "book") {
    rr(-12, -17, 24, 34, 5); ctx.fill(); ctx.stroke();
  } else {
    rr(-26, -22, 52, 52, 11); ctx.fill(); ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = col;
    rr(-26, -34, 52, 13, 6.5); ctx.fill();
  }
  ctx.restore();
}

function drawTag(text, cx, cy, col) {
  ctx.font = "600 13px 'DM Sans', sans-serif";
  const w = ctx.measureText(text).width + 38;
  const x = cx - w / 2;
  rr(x, cy - 13, w, 26, 13);
  ctx.fillStyle = "#fff"; ctx.fill();
  ctx.lineWidth = 1.6; ctx.strokeStyle = col; ctx.stroke();
  ctx.beginPath(); ctx.arc(x + 14, cy, 4.5, 0, Math.PI * 2); ctx.fillStyle = col; ctx.fill();
  ctx.fillStyle = INK; ctx.textAlign = "left";
  ctx.fillText(text, x + 25, cy + 4.5);
}

function drawFloor(assets) {
  const roomW = Math.max(1, parseFloat(document.getElementById("roomW").value) || 8);
  const roomL = Math.max(1, parseFloat(document.getElementById("roomL").value) || 6);
  const W = canvas.width / 2, H = canvas.height / 2;   // logical size (canvas is 2x for sharpness)
  const m = 6, wallL = 22, wallT = 18;
  const x0 = m + wallL, y0 = m + wallT, x1 = W - m - 3, y1 = H - m - 3;
  const dw = x1 - x0, dh = y1 - y0;

  ctx.setTransform(2, 0, 0, 2, 0, 0);
  ctx.clearRect(0, 0, W, H);

  // floor + 1 m grid
  ctx.fillStyle = "#f9fafb"; ctx.fillRect(x0, y0, dw, dh);
  ctx.strokeStyle = "#e4e9ee"; ctx.lineWidth = 1;
  for (let x = 1; x < roomW; x++) { const px = x0 + (x / roomW) * dw; ctx.beginPath(); ctx.moveTo(px, y0); ctx.lineTo(px, y1); ctx.stroke(); }
  for (let y = 1; y < roomL; y++) { const py = y1 - (y / roomL) * dh; ctx.beginPath(); ctx.moveTo(x0, py); ctx.lineTo(x1, py); ctx.stroke(); }

  // window wall (top)
  ctx.fillStyle = "#9cc3e6"; ctx.fillRect(m, m, W - 2 * m, wallT);
  const panes = 6, pw = dw / panes;
  for (let i = 0; i < panes; i++) {
    const g = ctx.createLinearGradient(0, m, 0, m + wallT);
    g.addColorStop(0, "#f2f8ff"); g.addColorStop(1, "#b8d4ee");
    ctx.fillStyle = g; rr(x0 + i * pw + 14, m + 3, pw - 28, wallT - 6, 3); ctx.fill();
  }
  // wood-panelled wall (left)
  const wg = ctx.createLinearGradient(m, 0, m + wallL, 0);
  wg.addColorStop(0, "#b07c52"); wg.addColorStop(1, "#8a5c39");
  ctx.fillStyle = wg; ctx.fillRect(m, m + wallT, wallL, H - 2 * m - wallT);
  ctx.strokeStyle = "#6e4629"; ctx.lineWidth = 1.2;
  for (let y = m + wallT + 6; y < H - m; y += 22) { ctx.beginPath(); ctx.moveTo(m, y); ctx.lineTo(m + wallL, y); ctx.stroke(); }
  // right + bottom walls
  ctx.strokeStyle = "#3a4a5c"; ctx.lineWidth = 6;
  ctx.beginPath(); ctx.moveTo(m, H - m); ctx.lineTo(W - m, H - m); ctx.lineTo(W - m, m); ctx.stroke();

  // scale bar (1 m)
  const mpx = dw / roomW;
  ctx.strokeStyle = INK; ctx.lineWidth = 3;
  ctx.beginPath(); ctx.moveTo(x0 + 14, y1 - 14); ctx.lineTo(x0 + 14 + mpx, y1 - 14); ctx.stroke();
  ctx.fillStyle = INK; ctx.font = "600 12.5px 'DM Sans', sans-serif"; ctx.textAlign = "left";
  ctx.fillText("1 m", x0 + 22 + mpx, y1 - 10);

  // assets
  let drawn = 0;
  for (const a of assets) {
    if (!a.floor_xy || typeof a.floor_xy.x !== "number" || typeof a.floor_xy.y !== "number") continue;
    const px = x0 + (clamp(a.floor_xy.x, 0, roomW) / roomW) * dw;
    const py = y1 - (clamp(a.floor_xy.y, 0, roomL) / roomL) * dh;
    const missing = a.state === "missing";
    drawGlyph(a.class_name, px, py, missing);
    const conf = Number(a.confidence);
    const label = `${a.class_name} #${a.track_id}` + (missing ? "  missing" : (isFinite(conf) ? `  ${conf.toFixed(2)}` : ""));
    drawTag(label, px, py - 50, missing ? RED : TEAL);
    drawn++;
  }
  const unmapped = assets.length - drawn;
  document.getElementById("mapNote").textContent = !assets.length
    ? "No assets yet. Start a feed or replay sample data to see them here."
    : (unmapped ? `${unmapped} asset${unmapped > 1 ? "s" : ""} not on the map yet (no floor position). They are still listed on the right.` : "");
}

const ICONS = {
  chair: '<path d="M7 3h10v7H7zM6 10h12v5H6zM8 15v6M16 15v6"/>',
  laptop: '<rect x="4" y="5" width="16" height="11" rx="2"/><path d="M2 20h20"/>',
  person: '<circle cx="12" cy="8" r="4"/><path d="M4 21c1-5 5-6 8-6s7 1 8 6"/>',
  book: '<path d="M5 4h11a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3zM5 17a3 3 0 0 1 3-3h11"/>',
  _: '<rect x="5" y="5" width="14" height="14" rx="3"/>',
};

function renderLast() {
  const filtered = applyFilters(lastAssets);
  drawFloor(filtered);

  const present = lastAssets.filter(a => a.state !== "missing").length;
  const missing = lastAssets.length - present;
  document.getElementById("sumPresent").textContent = present;
  document.getElementById("sumMissing").textContent = missing;
  document.getElementById("sumTotal").textContent = lastAssets.length;
  document.getElementById("tTracks").textContent = present;
  document.getElementById("kMissing").textContent = missing;
  const confs = lastAssets.map(a => Number(a.confidence)).filter(v => isFinite(v) && v > 0);
  document.getElementById("kConf").textContent = confs.length ? (confs.reduce((s, v) => s + v, 0) / confs.length).toFixed(2) : "–";

  const uList = document.getElementById("unmappedList");
  document.getElementById("assetCount").textContent = `${filtered.length} shown`;
  uList.innerHTML = filtered.length
    ? filtered.map(a => {
        const miss = a.state === "missing";
        const xyText = a.floor_xy ? `${Number(a.floor_xy.x).toFixed(1)}, ${Number(a.floor_xy.y).toFixed(1)} m` : "not mapped";
        return `
          <li class="row ${miss ? "is-missing" : ""}">
            <div class="glyph"><svg viewBox="0 0 24 24">${ICONS[a.class_name] || ICONS._}</svg></div>
            <div class="row-body">
              <div class="row-name">${esc(a.class_name)} #${esc(a.track_id)}</div>
              <div class="row-sub">conf ${esc(a.confidence)} · zone ${esc(a.zone ?? "none")} · ${esc(xyText)}</div>
            </div>
            <span class="chip ${miss ? "bad" : "ok"}">${miss ? "Missing" : "Present"}</span>
          </li>`;
      }).join("")
    : `<li class="empty">No matching assets</li>`;

  const open = lastAlerts.filter(al => !al.acknowledged).length;
  document.getElementById("kOpen").textContent = open;
  document.getElementById("kTotal").textContent = lastAlerts.length;
  const badge = document.getElementById("navAlertBadge");
  badge.textContent = open; badge.hidden = open === 0;

  const aList = document.getElementById("alertsList");
  document.getElementById("alertCount").textContent = `${open} open, ${lastAlerts.length} total`;
  aList.innerHTML = lastAlerts.length
    ? [...lastAlerts].reverse().map(al => `
        <li class="alert sev-${esc(al.severity)} ${al.acknowledged ? "done" : ""}">
          <div class="alert-ico"><i></i></div>
          <div class="alert-body">
            <div class="alert-title">${esc(al.message)}</div>
            <div class="alert-sub">${esc(al.type)} · ${esc(al.severity)} · ${esc(al.elapsed_sec)}s</div>
          </div>
          ${al.acknowledged ? `<span class="resolved">Acknowledged</span>` : `<button type="button" class="btn" data-alert-id="${esc(al.id)}">Acknowledge</button>`}
        </li>`).join("")
    : `<li class="empty">No alerts. Everything is where it should be.</li>`;
}

function setView(name) {
  document.querySelectorAll(".view").forEach(v => v.classList.toggle("active", v.id === `view-${name}`));
  document.querySelectorAll(".nav-item[data-view]").forEach(b => b.classList.toggle("active", b.dataset.view === name));
  document.getElementById("viewTitle").textContent = TITLES[name];
  if (name === "map") renderLast();
}

async function refreshVideoStatus() {
  try {
    const res = await fetch("/video/status");
    if (!res.ok) return;
    const st = await res.json();
    lastVideo = st;
    const tracking = st.tracking_enabled ? " · YOLO active" : "";
    document.getElementById("videoStatus").textContent =
      `mode: ${st.mode} · ${st.running ? "running" : "stopped"}${tracking}`;
    document.getElementById("recDot").classList.toggle("live", !!st.running);
    document.getElementById("feedDot").classList.toggle("live", !!st.running);
    document.getElementById("sideFeed").textContent = st.running ? `Running (${st.mode})` : "Stopped";
    document.getElementById("sideModel").textContent = st.tracking_enabled ? "YOLO detection on" : "YOLO not running";
    document.getElementById("tMode").textContent = st.mode;
    document.getElementById("tRun").textContent = st.running ? "Running" : "Stopped";
    document.getElementById("tYolo").textContent = st.tracking_enabled ? "On" : "Off";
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
  btn.textContent = pollPaused ? "Resume poll" : "Pause poll";
  btn.classList.toggle("on", pollPaused);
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
document.getElementById("nav").addEventListener("click", (e) => {
  const b = e.target.closest(".nav-item[data-view]");
  if (b) setView(b.dataset.view);
});
document.getElementById("alertsList").addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-alert-id]");
  if (btn) ackAlert(btn.dataset.alertId);
});

refreshAll();
setInterval(() => {
  if (!pollPaused) refreshAll();
}, 1500);
