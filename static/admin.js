'use strict';

// ── Nav tabs ─────────────────────────────────────────────────────────────────
document.querySelectorAll('.nav-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('.nav-btn').forEach(b => b.classList.remove('active'));
    document.querySelectorAll('.cfg-section').forEach(s => s.classList.remove('active'));
    btn.classList.add('active');
    document.getElementById(`section-${btn.dataset.section}`).classList.add('active');
  });
});

// ── Helpers ───────────────────────────────────────────────────────────────────
const status   = document.getElementById('footer-status');
const saveStatus = document.getElementById('save-status');

function setStatus(msg, color = 'var(--dim)') {
  status.textContent = msg;
  status.style.color = color;
}
function setSaveStatus(msg, color = 'var(--green)') {
  saveStatus.textContent = msg;
  saveStatus.style.color = color;
  setTimeout(() => { saveStatus.textContent = ''; }, 3000);
}

// ── Load config ───────────────────────────────────────────────────────────────
async function loadConfig() {
  setStatus('Loading settings…');
  const res  = await fetch('/api/config');
  const data = await res.json();

  document.getElementById('llm_host').value           = data.llm_host           || '';
  document.getElementById('alex_name').value          = data.alex_name          || '';
  document.getElementById('sara_name').value          = data.sara_name          || '';
  document.getElementById('alex_system_prompt').value = data.alex_system_prompt || '';
  document.getElementById('sara_system_prompt').value = data.sara_system_prompt || '';
  document.getElementById('initial_topic').value      = data.initial_topic      || '';
  document.getElementById('bubble_max_chars').value  = data.bubble_max_chars ?? 160;
  document.getElementById('podcast_language').value  = data.podcast_language   || 'en';

  await Promise.all([loadModels(data.llm_model), loadVoices(data.male_voice, data.female_voice, data.podcast_language)]);
  setStatus('Settings loaded.', 'var(--green)');
}

// ── Models ────────────────────────────────────────────────────────────────────
async function loadModels(currentModel) {
  const sel = document.getElementById('llm_model');
  sel.innerHTML = '<option value="">Loading…</option>';
  try {
    const res  = await fetch('/api/models');
    const data = await res.json();
    sel.innerHTML = '';
    if (data.error) {
      sel.innerHTML = `<option value="${currentModel || ''}">${currentModel || 'Unknown'}</option>`;
      return;
    }
    const models = data.models || [];
    if (!models.includes(currentModel) && currentModel) models.unshift(currentModel);
    models.forEach(m => {
      const opt = document.createElement('option');
      opt.value = m; opt.textContent = m;
      if (m === currentModel) opt.selected = true;
      sel.appendChild(opt);
    });
  } catch {
    sel.innerHTML = `<option value="${currentModel || ''}">${currentModel || 'error'}</option>`;
  }
}

document.getElementById('refresh-models').addEventListener('click', () => {
  loadModels(document.getElementById('llm_model').value);
});

// ── Voices ────────────────────────────────────────────────────────────────────
async function loadVoices(currentMale, currentFemale, lang) {
  const mSel = document.getElementById('male_voice');
  const fSel = document.getElementById('female_voice');
  mSel.innerHTML = fSel.innerHTML = '<option>Loading…</option>';

  const langParam = lang || document.getElementById('podcast_language').value;
  try {
    const res    = await fetch(`/api/voices?lang=${langParam}`);
    const voices = await res.json();

    [mSel, fSel].forEach((sel, i) => {
      const current = i === 0 ? currentMale : currentFemale;
      sel.innerHTML = '';
      voices.forEach(v => {
        const opt = document.createElement('option');
        opt.value = v.id;
        opt.textContent = `${v.id}  (${v.gender})`;
        if (v.id === current) opt.selected = true;
        sel.appendChild(opt);
      });
    });
  } catch {
    mSel.innerHTML = `<option value="${currentMale}">${currentMale}</option>`;
    fSel.innerHTML = `<option value="${currentFemale}">${currentFemale}</option>`;
  }
}

// ── Voice preview ─────────────────────────────────────────────────────────────
async function previewVoice(voiceId) {
  const text = document.getElementById('preview_text').value.trim()
    || "Hey there! Welcome to Neural Waves.";
  try {
    const res = await fetch(`/api/preview_voice`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ voice: voiceId, text }),
    });
    if (res.ok) {
      const blob = await res.blob();
      const url  = URL.createObjectURL(blob);
      const audio = new Audio(url);
      audio.play();
    }
  } catch (e) {
    setStatus('Preview failed: ' + e, 'var(--red)');
  }
}

document.getElementById('podcast_language').addEventListener('change', () => {
  loadVoices(null, null);
});

document.getElementById('preview-alex').addEventListener('click', () =>
  previewVoice(document.getElementById('male_voice').value));
document.getElementById('preview-sara').addEventListener('click', () =>
  previewVoice(document.getElementById('female_voice').value));

// ── Save ──────────────────────────────────────────────────────────────────────
document.getElementById('btn-save').addEventListener('click', async () => {
  setStatus('Saving…', 'var(--yellow)');
  const payload = {
    llm_model:          document.getElementById('llm_model').value,
    llm_host:           document.getElementById('llm_host').value,
    male_voice:         document.getElementById('male_voice').value,
    female_voice:       document.getElementById('female_voice').value,
    alex_name:          document.getElementById('alex_name').value,
    sara_name:          document.getElementById('sara_name').value,
    alex_system_prompt: document.getElementById('alex_system_prompt').value,
    sara_system_prompt: document.getElementById('sara_system_prompt').value,
    initial_topic:      document.getElementById('initial_topic').value,
    bubble_max_chars:   parseInt(document.getElementById('bubble_max_chars').value) ?? 160,
    podcast_language:   document.getElementById('podcast_language').value,
  };

  try {
    const res  = await fetch('/api/config', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (data.status === 'ok') {
      setStatus('Saved & applied ✓', 'var(--green)');
      setSaveStatus('✓ SAVED');
    } else {
      setStatus('Save failed', 'var(--red)');
    }
  } catch (e) {
    setStatus('Error: ' + e, 'var(--red)');
  }
});

// ── Reset defaults ────────────────────────────────────────────────────────────
document.getElementById('btn-reset').addEventListener('click', async () => {
  if (!confirm('Reset all settings to defaults?')) return;
  try {
    await fetch('/api/config/reset', { method: 'POST' });
    await loadConfig();
    setSaveStatus('✓ RESET');
  } catch (e) {
    setStatus('Reset failed: ' + e, 'var(--red)');
  }
});

// ── Broadcast Controls (WebSocket) ───────────────────────────────────────────
const ctrlConnBadge  = document.getElementById('ctrl-conn-badge');
const ctrlBtnPause   = document.getElementById('ctrl-btn-pause');
const ctrlBtnRestart = document.getElementById('ctrl-btn-restart');
let adminWs = null;
let adminPaused = false;
let adminWsDelay = 1500;

function adminConnect() {
  const proto = location.protocol === 'https:' ? 'wss' : 'ws';
  adminWs = new WebSocket(`${proto}://${location.host}/ws`);

  adminWs.onopen = () => {
    ctrlConnBadge.textContent = 'LIVE';
    ctrlConnBadge.classList.add('connected');
    adminWsDelay = 1500;
  };

  adminWs.onclose = () => {
    ctrlConnBadge.textContent = 'OFFLINE';
    ctrlConnBadge.classList.remove('connected');
    setTimeout(adminConnect, adminWsDelay);
    adminWsDelay = Math.min(adminWsDelay * 1.5, 10000);
  };

  adminWs.onerror = () => adminWs.close();

  adminWs.onmessage = ({ data }) => {
    let msg; try { msg = JSON.parse(data); } catch { return; }
    if (msg.type === 'paused') {
      adminPaused = true;
      ctrlBtnPause.textContent = '▶ RESUME';
      ctrlBtnPause.classList.add('paused');
    } else if (msg.type === 'resumed') {
      adminPaused = false;
      ctrlBtnPause.textContent = '⏸ PAUSE';
      ctrlBtnPause.classList.remove('paused');
    } else if (msg.type === 'restarted') {
      adminPaused = false;
      ctrlBtnPause.textContent = '⏸ PAUSE';
      ctrlBtnPause.classList.remove('paused');
    }
  };
}

ctrlBtnPause.addEventListener('click', () => {
  if (!adminWs || adminWs.readyState !== WebSocket.OPEN) return;
  adminWs.send(JSON.stringify({ type: adminPaused ? 'resume' : 'pause' }));
});

ctrlBtnRestart.addEventListener('click', () => {
  if (!adminWs || adminWs.readyState !== WebSocket.OPEN) return;
  if (!confirm('Restart the broadcast? This will wipe conversation history.')) return;
  adminWs.send(JSON.stringify({ type: 'restart' }));
});

adminConnect();

// ── Boot ──────────────────────────────────────────────────────────────────────
loadConfig();
