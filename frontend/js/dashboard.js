/* dashboard.js – Chart.js sensor chart + threat gauge + incident log */

// ── Sensor history chart ──────────────────────────────────────
let sensorChart;
const CHART_MAX_POINTS = 40;
const chartDatasets = {
  motion:      { label: 'Motion %',    color: '#00d4ff', data: [] },
  sound:       { label: 'Sound dB',    color: '#7c3aed', data: [] },
  temperature: { label: 'Temp °C',     color: '#f97316', data: [] },
  smoke:       { label: 'Smoke ppm',   color: '#ef4444', data: [] },
};
const chartLabels = [];

function initSensorChart() {
  const ctx = document.getElementById('sensorChart').getContext('2d');
  sensorChart = new Chart(ctx, {
    type: 'line',
    data: {
      labels: chartLabels,
      datasets: Object.values(chartDatasets).map(d => ({
        label: d.label,
        data: d.data,
        borderColor: d.color,
        backgroundColor: d.color + '18',
        borderWidth: 1.5,
        pointRadius: 0,
        tension: 0.4,
        fill: false,
      }))
    },
    options: {
      responsive: true,
      animation: false,
      plugins: {
        legend: {
          labels: { color: '#64748b', font: { size: 10, family: 'Inter' }, boxWidth: 10 }
        }
      },
      scales: {
        x: { display: false },
        y: {
          ticks: { color: '#64748b', font: { size: 9 } },
          grid:  { color: 'rgba(255,255,255,0.05)' }
        }
      }
    }
  });
}

function updateSensorChart(sensors) {
  const now = new Date().toLocaleTimeString('en-US', { hour12: false });
  chartLabels.push(now);
  if (chartLabels.length > CHART_MAX_POINTS) chartLabels.shift();

  Object.keys(chartDatasets).forEach((key, i) => {
    const val = sensors[key]?.value ?? 0;
    chartDatasets[key].data.push(val);
    if (chartDatasets[key].data.length > CHART_MAX_POINTS) chartDatasets[key].data.shift();
    sensorChart.data.datasets[i].data = chartDatasets[key].data;
  });

  sensorChart.data.labels = chartLabels;
  sensorChart.update('none');
}

// ── Threat gauge (canvas arc) ─────────────────────────────────
const THREAT_LEVELS = ['SAFE', 'LOW', 'MEDIUM', 'HIGH', 'CRITICAL'];
const THREAT_COLORS = {
  SAFE:     '#10b981',
  LOW:      '#84cc16',
  MEDIUM:   '#f59e0b',
  HIGH:     '#f97316',
  CRITICAL: '#ef4444'
};
let currentThreatLevel = 'SAFE';

function drawGauge(level) {
  const canvas = document.getElementById('threatGauge');
  const ctx = canvas.getContext('2d');
  const w = canvas.width, h = canvas.height;
  ctx.clearRect(0, 0, w, h);

  const cx = w / 2, cy = h - 20;
  const r = Math.min(w, h * 2) * 0.42;
  const startAngle = Math.PI;
  const endAngle   = 2 * Math.PI;
  const idx = THREAT_LEVELS.indexOf(level);
  const fillRatio = idx / (THREAT_LEVELS.length - 1);

  // Background arc
  ctx.beginPath();
  ctx.arc(cx, cy, r, startAngle, endAngle);
  ctx.strokeStyle = 'rgba(255,255,255,0.07)';
  ctx.lineWidth = 16;
  ctx.lineCap = 'round';
  ctx.stroke();

  // Colored fill arc
  if (fillRatio > 0) {
    const fillEnd = startAngle + fillRatio * Math.PI;
    const grd = ctx.createLinearGradient(cx - r, cy, cx + r, cy);
    grd.addColorStop(0, '#10b981');
    grd.addColorStop(0.5, '#f59e0b');
    grd.addColorStop(1, '#ef4444');
    ctx.beginPath();
    ctx.arc(cx, cy, r, startAngle, fillEnd);
    ctx.strokeStyle = grd;
    ctx.lineWidth = 16;
    ctx.lineCap = 'round';
    ctx.stroke();
  }

  // Needle
  const needleAngle = startAngle + fillRatio * Math.PI;
  const nx = cx + (r) * Math.cos(needleAngle);
  const ny = cy + (r) * Math.sin(needleAngle);
  ctx.beginPath();
  ctx.moveTo(cx, cy);
  ctx.lineTo(nx, ny);
  ctx.strokeStyle = THREAT_COLORS[level];
  ctx.lineWidth = 2.5;
  ctx.lineCap = 'round';
  ctx.stroke();

  // Center dot
  ctx.beginPath();
  ctx.arc(cx, cy, 5, 0, 2 * Math.PI);
  ctx.fillStyle = THREAT_COLORS[level];
  ctx.fill();
}

function updateThreat(level) {
  if (!THREAT_LEVELS.includes(level)) level = 'SAFE';
  currentThreatLevel = level;
  const color = THREAT_COLORS[level];

  drawGauge(level);

  const label = document.getElementById('threatLevelLabel');
  label.textContent = level;
  label.style.color = color;

  // Header badge
  const badge = document.getElementById('globalThreatBadge');
  badge.dataset.level = level;
  document.getElementById('threatValue').textContent = level;
  document.getElementById('threatDot').style.background = color;

  // Highlight active level pill
  document.querySelectorAll('.tl-item').forEach(el => {
    el.classList.toggle('active', el.classList.contains(`tl-${level.toLowerCase()}`));
  });
}

// ── Sensor tile updater ───────────────────────────────────────
function updateSensorTiles(sensors) {
  const keys = ['motion', 'sound', 'temperature', 'smoke', 'door', 'light'];
  keys.forEach(k => {
    const s = sensors[k];
    if (!s) return;
    const tile = document.getElementById(`sensor-${k}`);
    const val  = document.getElementById(`sv-${k}`);
    if (!tile || !val) return;

    const display = k === 'door'
      ? (s.value ? '🔓 OPEN' : '🔒 Closed')
      : `${s.value} ${s.unit}`;
    val.textContent = display;

    tile.className = 'sensor-tile';
    if (s.status === 'CRITICAL') tile.classList.add('critical');
    else if (s.status === 'WARNING') tile.classList.add('warning');
  });
}

// ── Incident log ──────────────────────────────────────────────
const incidents = [];
const MAX_LOG = 200;

function addIncident(ev) {
  const now = new Date();
  incidents.unshift({
    severity: ev.severity,
    type:     ev.type,
    message:  ev.message,
    time:     now.toLocaleTimeString()
  });
  if (incidents.length > MAX_LOG) incidents.pop();
  renderLog();
}

function renderLog(filter = '') {
  const list = document.getElementById('logList');
  const filtered = filter
    ? incidents.filter(i => (i.message + i.type).toLowerCase().includes(filter.toLowerCase()))
    : incidents;

  if (!filtered.length) {
    list.innerHTML = '<div class="log-empty">No incidents recorded yet</div>';
    return;
  }

  list.innerHTML = filtered.slice(0, 100).map(i => `
    <div class="log-item">
      <span class="log-sev sev-${i.severity}">${i.severity}</span>
      <span class="log-msg">${i.message}</span>
      <span class="log-time">${i.time}</span>
    </div>
  `).join('');
}

// ── Clock ─────────────────────────────────────────────────────
function updateClock() {
  document.getElementById('clock').textContent =
    new Date().toLocaleTimeString('en-US', { hour12: false });
}

// ── Initialize ────────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
  initSensorChart();
  drawGauge('SAFE');
  setInterval(updateClock, 1000);
  updateClock();

  document.getElementById('logSearch').addEventListener('input', e => {
    renderLog(e.target.value);
  });
  document.getElementById('clearLogBtn').addEventListener('click', () => {
    fetch('/api/incidents', { method: 'DELETE' });
    incidents.length = 0;
    renderLog();
  });
});

// Exports for app.js
window.Dashboard = {
  updateThreat,
  updateSensorTiles,
  updateSensorChart,
  addIncident,
};
