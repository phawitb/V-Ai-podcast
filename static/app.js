'use strict';

// ── Pixel art sprites ────────────────────────────────────────────────────────
const PALETTE = {
  skin: '#ffcba4', skinD: '#d4956a',
  hair: '#2233aa', hairS: '#cc44aa',
  shirt: '#2255cc', shirtS: '#993388',
  pants: '#1a1a44', eye: '#00ffff', mouth: '#cc6655',
};

function drawCharacter(canvas, isFemale, mouthOpen) {
  const ctx = canvas.getContext('2d');
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  const S = 2;
  function px(x, y, color) {
    if (!color) return;
    ctx.fillStyle = color;
    ctx.fillRect(x * S, y * S, S, S);
  }
  const hair  = isFemale ? PALETTE.hairS  : PALETTE.hair;
  const shirt = isFemale ? PALETTE.shirtS : PALETTE.shirt;

  for (let r = 2; r <= 12; r++) for (let c = 12; c <= 20; c++) px(c, r, PALETTE.skin);
  for (let c = 11; c <= 21; c++) { px(c, 2, hair); px(c, 1, hair); }
  for (let c = 12; c <= 20; c++) px(c, 0, hair);
  if (isFemale) {
    for (let r = 3; r <= 16; r++) { px(11, r, hair); px(21, r, hair); px(10, r, hair); px(22, r, hair); }
  }
  px(14, 6, PALETTE.eye); px(18, 6, PALETTE.eye);
  px(14, 5, '#ffffff');   px(18, 5, '#ffffff');
  px(13, 4, hair); px(14, 4, hair); px(15, 4, hair);
  px(17, 4, hair); px(18, 4, hair); px(19, 4, hair);
  px(16, 8, PALETTE.skinD);
  if (mouthOpen) {
    px(14, 10, PALETTE.mouth); px(15, 10, '#cc0000'); px(16, 10, '#cc0000');
    px(17, 10, '#cc0000');     px(18, 10, PALETTE.mouth);
    px(15, 11, '#440000'); px(16, 11, '#440000'); px(17, 11, '#440000');
  } else {
    px(15, 10, PALETTE.mouth); px(16, 10, PALETTE.mouth); px(17, 10, PALETTE.mouth);
  }
  for (let r = 13; r <= 15; r++) { px(15, r, PALETTE.skinD); px(16, r, PALETTE.skinD); }
  for (let r = 16; r <= 30; r++) for (let c = 10; c <= 22; c++) px(c, r, shirt);
  px(15, 16, PALETTE.skinD); px(16, 16, PALETTE.skinD); px(17, 16, PALETTE.skinD);
  for (let r = 16; r <= 28; r++) {
    px(8, r, shirt); px(9, r, shirt); px(23, r, shirt); px(24, r, shirt);
  }
  for (let r = 29; r <= 32; r++) {
    px(8, r, PALETTE.skin); px(9, r, PALETTE.skin);
    px(23, r, PALETTE.skin); px(24, r, PALETTE.skin);
  }
  for (let r = 31; r <= 48; r++) {
    for (let c = 10; c <= 15; c++) px(c, r, PALETTE.pants);
    for (let c = 17; c <= 22; c++) px(c, r, PALETTE.pants);
  }
  for (let r = 46; r <= 49; r++) {
    for (let c = 9;  c <= 16; c++) px(c, r, '#111111');
    for (let c = 16; c <= 23; c++) px(c, r, '#111111');
  }
  px(11,3,'#444'); px(11,4,'#444'); px(11,5,'#444'); px(11,6,'#888');
  px(21,3,'#444'); px(21,4,'#444'); px(21,5,'#444'); px(21,6,'#888');
  for (let c = 11; c <= 21; c++) px(c, 3, '#333');
}

let waveSpeaker = null; // kept for compatibility with speaker_start/end handlers

// ── Glow + bubble refs ────────────────────────────────────────────────────────
const bubbleAlex = document.getElementById('bubble-alex');
const bubbleSara = document.getElementById('bubble-sara');
const glowAlex   = document.getElementById('glow-alex');
const glowSara   = document.getElementById('glow-sara');

// kept stubs so speaker_start/end handlers still work
function animateMouth() {}
function stopMouth()    {}
const alexCanvas = { classList: { toggle: ()=>{}, remove: ()=>{} } };
const saraCanvas = { classList: { toggle: ()=>{}, remove: ()=>{} } };

// ── Stats ─────────────────────────────────────────────────────────────────────
const statSpeaker    = document.getElementById('stat-speaker');
const statTurns      = document.getElementById('stat-turns');
const connBadge      = document.getElementById('conn-badge');
const connStat       = document.getElementById('conn-stat');
const currentTopicEl = document.getElementById('current-topic-text');

let currentSpeaker  = null;
let turnCount       = 0;
let bubbleMaxChars  = 160;   // updated from /api/config on boot

async function loadAppConfig() {
  try {
    const res  = await fetch('/api/config');
    const data = await res.json();
    if (typeof data.bubble_max_chars === 'number') {
      bubbleMaxChars = data.bubble_max_chars;
    }
  } catch { /* ignore — use default */ }
}
loadAppConfig();

// ── WebSocket ─────────────────────────────────────────────────────────────────
let ws = null;
let reconnectDelay = 1500;

function connect() {
  const proto = location.protocol === 'https:' ? 'wss' : 'ws';
  ws = new WebSocket(`${proto}://${location.host}/ws`);

  ws.onopen = () => {
    connBadge.textContent = 'LIVE';
    connBadge.classList.add('connected');
    if (connStat) { connStat.textContent = 'LIVE'; connStat.style.color = 'var(--green)'; }
    reconnectDelay = 1500;
  };

  ws.onclose = () => {
    connBadge.textContent = 'OFFLINE';
    connBadge.classList.remove('connected');
    waveSpeaker = null;
    setTimeout(connect, reconnectDelay);
    reconnectDelay = Math.min(reconnectDelay * 1.5, 10000);
  };

  ws.onerror = () => ws.close();
  ws.onmessage = ({ data }) => {
    let msg; try { msg = JSON.parse(data); } catch { return; }
    handleMsg(msg);
  };
}

function handleMsg(msg) {
  switch (msg.type) {

    case 'speaker_start': {
      currentSpeaker = msg.speaker.toLowerCase();
      statSpeaker.textContent = msg.speaker.toUpperCase();
      waveSpeaker = currentSpeaker;

      glowAlex.classList.toggle('active', currentSpeaker === 'alex');
      glowSara.classList.toggle('active', currentSpeaker === 'sara');

      // Clear this speaker's bubble
      (currentSpeaker === 'alex' ? bubbleAlex : bubbleSara).textContent = '';
      break;
    }

    case 'word_boundary': {
      // Word fires at exact audio offset — append to bubble word by word
      const bubble = msg.speaker === 'Alex' ? bubbleAlex : bubbleSara;
      const sep = bubble.textContent.length > 0 ? ' ' : '';
      const next = bubble.textContent + sep + msg.word;
      if (bubbleMaxChars > 0 && next.length > bubbleMaxChars) {
        // Trim to last word-boundary within limit
        bubble.textContent = next.slice(-bubbleMaxChars).replace(/^\S+\s?/, '');
      } else {
        bubble.textContent = next;
      }
      break;
    }

    case 'sentence_end': {
      // Sentence finished playing — clear bubble
      const bubble = msg.speaker === 'Alex' ? bubbleAlex : bubbleSara;
      bubble.textContent = '';
      break;
    }

    case 'speaker_end': {
      glowAlex.classList.remove('active');
      glowSara.classList.remove('active');
      waveSpeaker = null;
      turnCount++;
      statTurns.textContent = turnCount;
      break;
    }

    case 'interrupt_ack': {
      bubbleAlex.textContent = '';
      bubbleSara.textContent = '';
      if (msg.message) currentTopicEl.textContent = msg.message;
      break;
    }

    case 'settings_updated': {
      loadAppConfig();
      break;
    }

    case 'restarted': {
      bubbleAlex.textContent = '';
      bubbleSara.textContent = '';
      waveSpeaker = null;
      glowAlex.classList.remove('active');
      glowSara.classList.remove('active');
      statSpeaker.textContent = '—';
      currentTopicEl.textContent = '—';
      break;
    }
  }
}

// ── Controls ──────────────────────────────────────────────────────────────────
const topicInput = document.getElementById('topic-input');
const btnSend    = document.getElementById('btn-send');

function sendInterrupt() {
  const msg = topicInput.value.trim();
  if (!msg || !ws || ws.readyState !== WebSocket.OPEN) return;
  ws.send(JSON.stringify({ type: 'interrupt', message: msg }));
  topicInput.value = '';
}

btnSend.addEventListener('click', sendInterrupt);
topicInput.addEventListener('keydown', e => { if (e.key === 'Enter') sendInterrupt(); });

// ── Boot ──────────────────────────────────────────────────────────────────────
connect();
