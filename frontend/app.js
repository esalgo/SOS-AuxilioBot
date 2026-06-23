// ============================================================
// SOS-AUXILIOBOT — FRONTEND
// ============================================================

const API_URL       = 'http://localhost:8000/api/chat';
const TRANSCRIBE_URL= 'http://localhost:8000/api/transcribe';

// Per-tool display config: icon, gradient colors, human label, parameter description
const TOOL_CONFIG = {
  'calculate_bmi': {
    icon: '⚖️', colorA: '#7c3aed', colorB: '#5b21b6',
    label: 'Calcular IMC',
    desc:  'IMC = peso(kg) / altura(m)²  ·  params: weight_kg (number), height_cm (number)'
  },
  'respiratory_rate_evaluator': {
    icon: '🫁', colorA: '#0284c7', colorB: '#0369a1',
    label: 'Frecuencia Respiratoria',
    desc:  'Evalúa bradipnea / normal / taquipnea  ·  params: breaths_per_minute (integer), age_group ("adult"|"child"|"infant")'
  },
  'fever_converter': {
    icon: '🌡️', colorA: '#ea580c', colorB: '#c2410c',
    label: 'Escala de Fiebre',
    desc:  'Convierte °C / °F / K y clasifica fiebre  ·  params: temperature (number), from_scale ("C"|"F"|"K")'
  },
  'pulse_evaluator': {
    icon: '❤️', colorA: '#db2777', colorB: '#9d174d',
    label: 'Evaluar Pulso',
    desc:  'Normal / taquicardia / bradicardia  ·  params: heart_rate (integer), age_group ("adult"|"child"|"infant")'
  },
  'Conocimiento Médico': {
    icon: '📚', colorA: '#059669', colorB: '#047857',
    label: 'Base de Conocimiento',
    desc:  'RAG sobre MSD Manuals — primeros auxilios, emergencias, lesiones'
  },
  'imagen': {
    icon: '📸', colorA: '#4f46e5', colorB: '#3730a3',
    label: 'Análisis Visual',
    desc:  'Análisis de imagen médica con visión computacional (gpt-4o-mini)'
  },
  '_default': {
    icon: '🔧', colorA: '#3b82f6', colorB: '#1d4ed8',
    label: 'Herramienta', desc: 'Herramienta médica'
  }
};

// HTTP error messages shown directly to the user
const HTTP_ERRORS = {
  408: 'La consulta tardó demasiado. Intenta con una pregunta más corta.',
  422: 'Error en el formato del mensaje.',
  500: 'Error interno del servidor. Intenta en unos momentos.',
  502: 'El agente no está disponible. Verifica la URL del webhook de n8n.',
  503: 'Servicio temporalmente no disponible.',
  504: 'El agente no respondió a tiempo. Intenta de nuevo.'
};

// --- STATE ---
let inputMode    = 'text';
let responseMode = 'text';
let currentImage = null;
let conversationHistory = [];
let mediaRecorder    = null;
let audioChunks      = [];
let isRecording      = false;
let loadingPhaseTimer= null;

// --- DOM ---
const messagesContainer   = document.getElementById('messages');
const loadingIndicator    = document.getElementById('loading');
const loadingText         = loadingIndicator.querySelector('p');
const chatForm            = document.getElementById('chat-form');
const messageInput        = document.getElementById('message-input');
const sendButton          = document.getElementById('send-btn');
const imageInput          = document.getElementById('image-upload');
const imagePreview        = document.getElementById('image-preview');
const inputModeButtons    = document.querySelectorAll('.input-mode-btn');
const responseModeButtons = document.querySelectorAll('.response-mode-btn');
const recordButton        = document.getElementById('record-btn');
const recordingStatus     = document.getElementById('recording-status');
const voiceSection        = document.getElementById('voice-section');
const imageSection        = document.getElementById('image-section');
const audioUploadSection  = document.getElementById('audio-section-upload');
const audioUpload         = document.getElementById('audio-upload');
const audioFilePreview    = document.getElementById('audio-file-preview');

// ============================================================
// EVENTS
// ============================================================

chatForm.addEventListener('submit', e => { e.preventDefault(); handleMessageSubmit(); });

inputModeButtons.forEach(btn => btn.addEventListener('click', () => {
  inputModeButtons.forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  inputMode = btn.dataset.inputMode;
  updateInputSections();
}));

responseModeButtons.forEach(btn => btn.addEventListener('click', () => {
  responseModeButtons.forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  responseMode = btn.dataset.responseMode;
}));

function updateInputSections() {
  voiceSection.classList.toggle('hidden', inputMode !== 'voice');
  imageSection.classList.toggle('hidden', inputMode !== 'image');
  audioUploadSection.classList.toggle('hidden', inputMode !== 'voice');
}

// Resize and compress image before sending — max 800px, 70% JPEG quality
imageInput.addEventListener('change', e => {
  const file = e.target.files[0];
  if (!file) return;
  const img = new Image();
  const reader = new FileReader();
  reader.onload = ev => {
    img.onload = () => {
      const canvas = document.createElement('canvas');
      const max = 800;
      let w = img.width, h = img.height;
      if (w > h && w > max) { h = Math.round(h * max / w); w = max; }
      else if (h > max)     { w = Math.round(w * max / h); h = max; }
      canvas.width = w; canvas.height = h;
      canvas.getContext('2d').drawImage(img, 0, 0, w, h);
      currentImage = canvas.toDataURL('image/jpeg', 0.7);
      imagePreview.textContent = '📎 ' + file.name;
      imagePreview.classList.remove('hidden');
    };
    img.src = ev.target.result;
  };
  reader.readAsDataURL(file);
});

recordButton.addEventListener('click', () => isRecording ? stopRecording() : startRecording());

audioUpload.addEventListener('change', async e => {
  const file = e.target.files[0];
  if (!file) return;
  audioFilePreview.textContent = '🎵 ' + file.name;
  audioFilePreview.classList.remove('hidden');
  messageInput.value = 'Transcribiendo audio...';
  messageInput.disabled = true;
  setInputsDisabled(true);
  try {
    const fd = new FormData();
    fd.append('audio', file);
    const res = await fetch(TRANSCRIBE_URL, { method: 'POST', body: fd });
    if (!res.ok) throw new Error('HTTP ' + res.status);
    const data = await res.json();
    messageInput.value = data.text;
    messageInput.focus();
  } catch (err) {
    console.error('Audio file transcription error:', err);
    messageInput.value = '';
    alert('Error al transcribir el archivo. Verifica que sea un formato de audio válido.');
  } finally {
    messageInput.disabled = false;
    setInputsDisabled(false);
    audioUpload.value = '';
    audioFilePreview.classList.add('hidden');
  }
});

// ============================================================
// RECORDING
// ============================================================

async function startRecording() {
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    mediaRecorder = new MediaRecorder(stream);
    audioChunks = [];
    mediaRecorder.ondataavailable = e => audioChunks.push(e.data);
    mediaRecorder.onstop = () => transcribeAudio(new Blob(audioChunks, { type: 'audio/webm' }));
    mediaRecorder.start();
    isRecording = true;
    recordButton.textContent = '⏹️ Detener';
    recordButton.classList.add('recording');
    recordingStatus.classList.remove('hidden');
  } catch (err) {
    console.error('Microphone access error:', err);
    alert('No se pudo acceder al micrófono. Verifica los permisos del navegador.');
  }
}

function stopRecording() {
  if (mediaRecorder && mediaRecorder.state !== 'inactive') {
    mediaRecorder.stop();
    mediaRecorder.stream.getTracks().forEach(t => t.stop());
    isRecording = false;
    recordButton.textContent = '🎤 Grabar voz';
    recordButton.classList.remove('recording');
    recordingStatus.classList.add('hidden');
  }
}

async function transcribeAudio(blob) {
  messageInput.value = 'Transcribiendo audio...';
  messageInput.disabled = true;
  try {
    const fd = new FormData();
    fd.append('audio', blob, 'recording.webm');
    const res = await fetch(TRANSCRIBE_URL, { method: 'POST', body: fd });
    if (!res.ok) throw new Error('HTTP ' + res.status);
    const data = await res.json();
    messageInput.value = data.text;
    messageInput.disabled = false;
    messageInput.focus();
  } catch (err) {
    console.error('Microphone transcription error:', err);
    messageInput.value = '';
    messageInput.disabled = false;
    alert('Error al transcribir. Intenta de nuevo.');
  }
}

// Read from in-memory array — never from DOM (DOM has badge text mixed in)
function buildHistory() { return conversationHistory.slice(-8); }

// ============================================================
// CHAT
// ============================================================

async function handleMessageSubmit() {
  const text = messageInput.value.trim();
  if (!text && !currentImage) return;

  // Capture image BEFORE any reset — prevents null arriving in fetch body
  const imageToSend = currentImage;

  addMessage({ role: 'user', content: text, image: imageToSend });
  messageInput.value = '';
  currentImage = null;
  imageInput.value = '';
  imagePreview.classList.add('hidden');

  showLoading(true);
  setInputsDisabled(true);

  const history = buildHistory();
  conversationHistory.push({ role: 'user', content: text });

  try {
    const res = await fetch(API_URL, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: text, messages: history, image: imageToSend, mode: responseMode })
    });

    if (!res.ok) {
      throw Object.assign(new Error(HTTP_ERRORS[res.status] || `Error ${res.status}. Intenta de nuevo.`), { httpStatus: res.status });
    }

    const data = await res.json();
    // Normalize tool_used: agent sometimes returns the string "null"
    const toolUsed = data.tool_used && data.tool_used !== 'null' ? data.tool_used : null;

    conversationHistory.push({ role: 'assistant', content: data.response });

    addMessage({
      role:        'assistant',
      content:     data.response,
      fromCache:   data.from_cache,
      toolUsed:    toolUsed,
      toolSummary: data.tool_summary  || null,
      toolLatency: data.tool_latency  || null,
      latency:     data.latency
    });

    if (data.audio_url && responseMode === 'audio') playAudio(data.audio_url);

  } catch (err) {
    console.error('Chat request error:', err);
    const isNetwork = err instanceof TypeError;
    const msg = isNetwork
      ? 'Sin conexión. Verifica tu red e intenta de nuevo.'
      : (err.message || 'Error inesperado. Intenta de nuevo.');
    addMessage({ role: 'assistant', content: msg, isError: true });
  } finally {
    showLoading(false);
    setInputsDisabled(false);
    messageInput.focus();
  }
}

// ============================================================
// TOOL CARD
// ============================================================

function createToolCard(toolName, toolLatency, toolSummary) {
  const cfg = TOOL_CONFIG[toolName] || TOOL_CONFIG['_default'];

  const card = document.createElement('div');
  card.className = 'tool-card';

  // Header — always visible, colored by tool type
  const header = document.createElement('div');
  header.className = 'tool-header';
  header.style.background = `linear-gradient(135deg, ${cfg.colorA}, ${cfg.colorB})`;

  const icon = document.createElement('span');
  icon.className = 'tool-icon';
  icon.textContent = cfg.icon;

  const name = document.createElement('span');
  name.className = 'tool-name';
  name.textContent = cfg.label;

  const time = document.createElement('span');
  time.className = 'tool-time';
  time.textContent = toolLatency ? `⏱ ${(toolLatency / 1000).toFixed(1)}s` : '⏱ —';

  const toggle = document.createElement('span');
  toggle.className = 'tool-toggle';
  toggle.textContent = '▼';

  header.append(icon, name, time, toggle);

  // Body — expandable on click, shows key result + tool description
  const body = document.createElement('div');
  body.className = 'tool-body';

  if (toolSummary) {
    const result = document.createElement('div');
    result.className = 'tool-result';
    result.textContent = toolSummary;
    body.appendChild(result);
  }

  const desc = document.createElement('div');
  desc.className = 'tool-desc';
  desc.textContent = cfg.desc;
  body.appendChild(desc);

  header.addEventListener('click', () => {
    const open = body.classList.toggle('open');
    toggle.classList.toggle('open', open);
  });

  card.append(header, body);
  return card;
}

// ============================================================
// RENDER
// ============================================================

function addMessage(opts) {
  const { role, content, image, fromCache, toolUsed, toolSummary, toolLatency, latency, isError } = opts;

  const msgDiv = document.createElement('div');
  msgDiv.className = 'message ' + role + (isError ? ' error' : '');

  const contentDiv = document.createElement('div');
  contentDiv.className = 'message-content';
  contentDiv.textContent = content;
  msgDiv.appendChild(contentDiv);

  if (role === 'user' && image) {
    const img = document.createElement('img');
    img.src = image;
    img.className = 'message-image';
    msgDiv.appendChild(img);
  }

  if (role === 'assistant' && !isError) {
    if (toolUsed) {
      msgDiv.appendChild(createToolCard(toolUsed, toolLatency, toolSummary));
    }

    const badgesDiv = document.createElement('div');
    badgesDiv.className = 'badges';

    if (fromCache) {
      const b = document.createElement('span');
      b.className = 'badge cache';
      b.textContent = '⚡ Caché';
      badgesDiv.appendChild(b);
    }
    if (latency) {
      const b = document.createElement('span');
      b.className = 'badge latency';
      b.textContent = latency + 'ms';
      badgesDiv.appendChild(b);
    }
    if (badgesDiv.children.length > 0) msgDiv.appendChild(badgesDiv);
  }

  messagesContainer.appendChild(msgDiv);
  scrollToBottom();
}

// ============================================================
// HELPERS
// ============================================================

function showLoading(show) {
  if (show) {
    loadingText.textContent = 'SOS-AuxilioBot está analizando...';
    loadingIndicator.classList.remove('hidden');
    // Phase 2 after 3s — sets expectation for tool/RAG lookup latency
    loadingPhaseTimer = setTimeout(() => {
      if (!loadingIndicator.classList.contains('hidden'))
        loadingText.textContent = 'Consultando herramientas médicas...';
    }, 3000);
    scrollToBottom();
  } else {
    clearTimeout(loadingPhaseTimer);
    loadingIndicator.classList.add('hidden');
  }
}

function setInputsDisabled(disabled) {
  messageInput.disabled = disabled;
  sendButton.disabled = disabled;
  imageInput.disabled = disabled;
  recordButton.disabled = disabled;
  inputModeButtons.forEach(b => b.disabled = disabled);
  responseModeButtons.forEach(b => b.disabled = disabled);
}

function scrollToBottom() {
  document.querySelector('.chat-container').scrollTop = 9999;
}

function playAudio(url) {
  new Audio(url).play().catch(err => console.error('Audio playback error:', err));
}

window.addEventListener('DOMContentLoaded', () => {
  updateInputSections();
  addMessage({
    role: 'assistant',
    content: '¡Hola! Soy SOS AuxilioBot, tu asistente de primeros auxilios del Instituto Médico Nacional. Puedo ayudarte con emergencias, lesiones, urgencias médicas y cálculos de signos vitales. En caso de emergencia grave, llama al 123. ¿En qué puedo ayudarte?'
  });
});