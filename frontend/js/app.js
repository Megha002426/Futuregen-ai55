/* app.js – WebSocket client, camera control, toasts, face registration */

(function () {
  'use strict';

  // ── State ──────────────────────────────────────────────────
  let ws = null;
  let cameraOn = false;
  let soundEnabled = true;
  let highestThreat = 'SAFE';

  const SEVERITY_RANK = { SAFE: 0, LOW: 1, MEDIUM: 2, HIGH: 3, CRITICAL: 4 };
  const TOAST_ICONS = {
    INTRUDER_DETECTED: '🚨',
    LOITERING:         '👁️',
    MOTION_DETECTED:   '🏃',
    IOT_FIRE:          '🔥',
    IOT_SOUND:         '🔊',
    IOT_MOTION:        '📡',
    IOT_DOOR:          '🚪',
  };

  // ── Elements ───────────────────────────────────────────────
  const camFeed      = document.getElementById('camFeed');
  const camOverlay   = document.getElementById('camOverlay');
  const scanLine     = document.getElementById('scanLine');
  const alertFlash   = document.getElementById('alertFlash');
  const startCamBtn  = document.getElementById('startCamBtn');
  const stopCamBtn   = document.getElementById('stopCamBtn');
  const camDot       = document.getElementById('camDot');
  const camStatus    = document.getElementById('camStatus');
  const motionBar    = document.getElementById('motionBar');
  const motionVal    = document.getElementById('motionVal');
  const faceCount    = document.getElementById('faceCount');
  const eventTicker  = document.getElementById('eventTicker');
  const toastContainer = document.getElementById('toastContainer');
  const soundBtn     = document.getElementById('alertSoundBtn');
  const clientCount  = document.getElementById('clientCount');
  const panicBtn     = document.getElementById('panicBtn');

  // ── WebSocket ──────────────────────────────────────────────
  function connectWS() {
    const proto = location.protocol === 'https:' ? 'wss' : 'ws';
    ws = new WebSocket(`${proto}://${location.host}/ws`);

    ws.onopen = () => { console.log('[WS] Connected'); };

    ws.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data);
        handleMessage(msg);
      } catch (e) { console.error('[WS] Parse error', e); }
    };

    ws.onclose = () => {
      console.log('[WS] Disconnected – reconnecting in 3s…');
      setTimeout(connectWS, 3000);
    };
  }

  function sendWS(obj) {
    if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(obj));
  }

  // ── Message handler ────────────────────────────────────────
  function handleMessage(msg) {
    if (msg.type === 'CAMERA_FRAME') {
      updateCameraFrame(msg);
      if (msg.faces.length) logToTerminal(`[AI] Detected ${msg.faces.length} face(s)`);
    } else if (msg.type === 'SENSOR_UPDATE') {
      updateSensors(msg);
      logToTerminal(`[IOT] Sync: M:${msg.sensors.motion.value}% S:${msg.sensors.sound.value}dB T:${msg.sensors.temperature.value}°C`);
    } else if (msg.type === 'PANIC_EVENT') {
      processEvents([msg.event], 'CRITICAL');
      triggerAlertFlash();
      logToTerminal(`[PANIC] ALERT TRIGGERED MANUALLY!`, 'alert');
      if (soundEnabled) playAlarmLoop();
    }

    const events = msg.events || [];
    events.forEach(ev => logToTerminal(`[EVENT] ${ev.type}: ${ev.message}`, ev.severity === 'CRITICAL' ? 'alert' : 'info'));
    if (events.length) processEvents(events, msg.threat_level);
  }

  const termBody = document.getElementById('terminalStream');
  function logToTerminal(msg, type = '') {
    const line = document.createElement('div');
    line.className = `term-line ${type}`;
    line.textContent = `> ${new Date().toLocaleTimeString()} ${msg}`;
    termBody.appendChild(line);
    termBody.scrollTop = termBody.scrollHeight;
    if (termBody.children.length > 50) termBody.removeChild(termBody.firstChild);
  }

  function updateCameraFrame(msg) {
    if (msg.frame) camFeed.src = 'data:image/jpeg;base64,' + msg.frame;
    const ms = msg.motion_score || 0;
    motionBar.style.width = Math.min(ms * 2, 100) + '%';
    motionVal.textContent = ms + '%';
    const faces = msg.faces || [];
    faceCount.textContent = faces.length;
  }

  function updateSensors(msg) {
    if (msg.sensors) {
      Dashboard.updateSensorTiles(msg.sensors);
      Dashboard.updateSensorChart(msg.sensors);
    }
  }

  function processEvents(events, threatLevel) {
    events.forEach(ev => {
      Dashboard.addIncident(ev);
      showToast(ev);
      if (['INTRUDER_DETECTED', 'LOITERING', 'PANIC_ALERT'].includes(ev.type)) {
        triggerAlertFlash();
        if (soundEnabled) playBeep(ev.severity);
      }
    });

    if (threatLevel && SEVERITY_RANK[threatLevel] > SEVERITY_RANK[highestThreat]) {
      highestThreat = threatLevel;
    }
    Dashboard.updateThreat(highestThreat);
    events.forEach(ev => addToTicker(ev));

    clearTimeout(window._threatDecayTimer);
    window._threatDecayTimer = setTimeout(() => {
      highestThreat = 'SAFE';
      Dashboard.updateThreat('SAFE');
    }, 10000);
  }

  // ── Panic Button Handler ──────────────────────────────────
  panicBtn.addEventListener('click', () => {
    sendWS({ action: 'trigger_panic' });
    panicBtn.style.transform = 'scale(0.95)';
    setTimeout(() => panicBtn.style.transform = '', 100);
  });

  // ── Settings Toggles ─────────────────────────────────────
  ['smsToggle', 'faceRecogToggle', 'archiveToggle'].forEach(id => {
    const el = document.getElementById(id);
    const keyMap = { smsToggle: 'sms_enabled', faceRecogToggle: 'face_recog', archiveToggle: 'archive' };
    el.addEventListener('change', () => {
      sendWS({ action: 'update_setting', key: keyMap[id], value: el.checked });
    });
  });

  // ── Sound Functions ──────────────────────────────────────
  let audioCtx;
  function playBeep(severity) {
    try {
      if (!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)();
      const osc = audioCtx.createOscillator();
      const gain = audioCtx.createGain();
      osc.connect(gain);
      gain.connect(audioCtx.destination);
      osc.frequency.value = severity === 'CRITICAL' ? 880 : 440;
      gain.gain.setValueAtTime(0.2, audioCtx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, audioCtx.currentTime + 0.5);
      osc.start();
      osc.stop(audioCtx.currentTime + 0.5);
    } catch (e) {}
  }

  function playAlarmLoop() {
    // Optional: add a more persistent alarm here if needed
    console.log("[AUDIO] Alarm sequence triggered");
  }

  // ── Camera controls ────────────────────────────────────────
  startCamBtn.addEventListener('click', () => {
    sendWS({ action: 'start_camera' });
    cameraOn = true;
    camFeed.classList.add('active');
    camOverlay.classList.add('hidden');
    scanLine.classList.add('active');
    camDot.classList.add('active');
    camStatus.textContent = 'Online';
    camStatus.classList.add('online');
    startCamBtn.disabled = true;
    stopCamBtn.disabled = false;
  });

  stopCamBtn.addEventListener('click', () => {
    sendWS({ action: 'stop_camera' });
    cameraOn = false;
    camFeed.classList.remove('active');
    camOverlay.classList.remove('hidden');
    scanLine.classList.remove('active');
    camDot.classList.remove('active');
    camStatus.textContent = 'Offline';
    camStatus.classList.remove('online');
    startCamBtn.disabled = false;
    stopCamBtn.disabled = true;
    motionBar.style.width = '0%';
    motionVal.textContent = '0%';
    faceCount.textContent = '0';
  });

  // ── Sound toggle ───────────────────────────────────────────
  soundBtn.addEventListener('click', () => {
    soundEnabled = !soundEnabled;
    soundBtn.textContent = soundEnabled ? '🔔' : '🔕';
    soundBtn.title = soundEnabled ? 'Mute alerts' : 'Unmute alerts';
  });

  // ── Face Registration ──────────────────────────────────────
  const regName   = document.getElementById('regName');
  const regFile   = document.getElementById('regFile');
  const regBtn    = document.getElementById('regBtn');
  const regStatus = document.getElementById('regStatus');
  const regFileText = document.getElementById('regFileText');

  regFile.addEventListener('change', () => {
    regFileText.textContent = regFile.files[0]?.name || '📁 Choose photo';
  });

  regBtn.addEventListener('click', async () => {
    const name = regName.value.trim();
    const file = regFile.files[0];
    if (!name) { showRegStatus('Please enter a name', false); return; }
    if (!file)  { showRegStatus('Please select a photo', false); return; }

    const fd = new FormData();
    fd.append('name', name);
    fd.append('file', file);

    regBtn.disabled = true;
    regBtn.textContent = '⏳ Processing…';
    try {
      const res = await fetch('/api/authorize-face', { method: 'POST', body: fd });
      const data = await res.json();
      if (data.status === 'ok') {
        showRegStatus(`✅ ${data.message}`, true);
        regName.value = '';
        regFile.value = '';
        regFileText.textContent = '📁 Choose photo (JPG/PNG)';
        loadAuthorizedList();
      } else {
        showRegStatus(`❌ ${data.message}`, false);
      }
    } catch (e) {
      showRegStatus('❌ Connection error', false);
    }
    regBtn.disabled = false;
    regBtn.textContent = '✅ Register Face';
  });

  function showRegStatus(msg, ok) {
    regStatus.textContent = msg;
    regStatus.className = 'reg-status ' + (ok ? 'ok' : 'err');
    setTimeout(() => { regStatus.textContent = ''; }, 4000);
  }

  async function loadAuthorizedList() {
    try {
      const res = await fetch('/api/status');
      const data = await res.json();
      const list = document.getElementById('authList');
      const names = data.known_faces || [];
      clientCount.textContent = data.clients_connected || 0;
      if (!names.length) {
        list.innerHTML = '<li class="auth-empty">No authorized faces registered</li>';
      } else {
        list.innerHTML = names.map(n =>
          `<li class="auth-chip">👤 ${n}</li>`
        ).join('');
      }
    } catch (e) {}
  }

  // ── Load past incidents ────────────────────────────────────
  async function loadPastIncidents() {
    try {
      const res = await fetch('/api/incidents?limit=50');
      const data = await res.json();
      (data.incidents || []).reverse().forEach(inc => {
        Dashboard.addIncident({
          severity: inc.severity,
          type:     inc.type,
          message:  inc.message,
        });
      });
    } catch (e) {}
  }

  // ── Init ───────────────────────────────────────────────────
  connectWS();
  loadAuthorizedList();
  loadPastIncidents();
  setInterval(loadAuthorizedList, 15000);

})();
