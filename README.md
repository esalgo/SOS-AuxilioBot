# SOS-AuxilioBot

> First-aid conversational agent that guides users step by step through a medical emergency. With text, audio, and image support, because in a critical situation, typing is not always an option

---

## Architecture

```
┌──────────────────────────────────────────────────────────────────────┐
│                         Browser (Vanilla JS)                          │
│  ┌────────────┐  ┌─────────────────┐  ┌────────────────────────────┐ │
│  │  Text mode │  │  Voice mode     │  │  Image+Text mode           │ │
│  │  (input)   │  │  MediaRecorder  │  │  Canvas compress (800px)   │ │
│  └─────┬──────┘  └───────┬─────────┘  └───────────┬────────────────┘ │
│        └─────────────────┴────────────────────────┘                  │
│                    POST /api/chat or /api/transcribe                  │
└─────────────────────────────┬────────────────────────────────────────┘
                               │
┌─────────────────────────────▼────────────────────────────────────────┐
│                       Backend (FastAPI)                               │
│                                                                       │
│  /api/chat                                                            │
│    │                                                                  │
│    ├─ check_semantic_cache(message)  ←── Supabase RPC match_cache     │
│    │    HIT  → [generate_tts?] → return {response, from_cache:true}  │
│    │    MISS → continue ↓                                            │
│    │                                                                  │
│    ├─ call_n8n_agent(msg, history, image, mode)  [60s timeout]        │
│    │    ↓  measure tool_latency                                       │
│    │                                                                  │
│    ├─ store_in_cache(msg, response)  ← skipped if tool was used       │
│    │                                                                  │
│    └─ generate_tts(response)  ← OpenAI TTS nova, base64 data URI     │
│                                                                       │
│  /api/transcribe                                                      │
│    └─ Whisper-1, preserves file extension, auto-detects language      │
└─────────────────────────────┬────────────────────────────────────────┘
                               │  POST webhook
                               │  { message, messages[], image?, mode }
┌─────────────────────────────▼────────────────────────────────────────┐
│                      n8n Cloud Workflow                               │
│                                                                       │
│  [Webhook]                                                            │
│      ↓                                                                │
│  [Parse Input]  ← language detection + intelligent context mgmt      │
│      ↓                                                                │
│  [IF: Has Image?]                                                     │
│      │                                                                │
│  TRUE (Vision branch)         FALSE (Agent branch)                   │
│  [Build Vision Body]          [AI Agent]  ← hasOutputParser: false   │
│  [OpenAI Vision API]              ├── calculate_bmi          (Code)  │
│  [Parse Vision Response]          ├── respiratory_rate_eval  (Code)  │
│      │                            ├── fever_converter         (Code)  │
│      │                            ├── pulse_evaluator         (Code)  │
│      │                            └── Conocimiento Médico     (RAG)   │
│      │                        [Parse Agent Response Code]             │
│      │                            │                                   │
│      └──────────────┬─────────────┘                                  │
│                     ↓                                                 │
│            [Format Response]  ← passes tool_summary field            │
│            [Respond to Webhook]                                       │
│                                                                       │
│  Returns: { response, tool_used, tool_summary }                      │
└──────────────────────────────────────────────────────────────────────┘
```

---

## Stack

| Layer | Technology | Why |
|-------|-----------|-----|
| Frontend | Vanilla JS (HTML/CSS/JS) | Zero build step, easy to inspect and deliver as zip |
| Backend | Python · FastAPI | Async-first, fast startup, typed request models via Pydantic |
| AI Agent | n8n cloud (visual workflow) | Visual debugging of agent steps; webhook is HTTP-agnostic |
| LLM | OpenAI gpt-4o-mini | Best cost/quality for medical Q&A at low latency |
| STT | OpenAI Whisper-1 | Best-in-class multilingual transcription (ES/EN auto-detect) |
| TTS | OpenAI TTS nova | Natural voice; audio returned as base64 — no storage needed |
| Embeddings | text-embedding-3-small | 1536-dim, cost-effective for semantic cache + RAG |
| Database | Supabase (pgvector) | Managed Postgres with vector similarity search built-in |

---

## Agent Tools

Each tool is a **Code Tool** in n8n. The agent selects them autonomously based on the tool description and the user's question.

### `calculate_bmi`

Calculates Body Mass Index.

| Parameter | Type | Description |
|-----------|------|-------------|
| `weight_kg` | `number` | Patient weight in kilograms |
| `height_cm` | `number` | Patient height in centimeters |

**Example:**
```
User: "Peso 80 kg y mido 175 cm, ¿cuál es mi IMC?"
Tool input:  { "weight_kg": 80, "height_cm": 175 }
Tool output: "IMC: 26.1 kg/m². Categoría: Sobrepeso. Peso: 80 kg. Altura: 175 cm."
```

---

### `respiratory_rate_evaluator`

Evaluates respiratory rate by age group.

| Parameter | Type | Values |
|-----------|------|--------|
| `breaths_per_minute` | `integer` | Measured breaths/min |
| `age_group` | `string` | `"adult"` \| `"child"` \| `"infant"` |

Normal ranges: adult 12–20 rpm · child 20–30 rpm · infant 30–60 rpm

**Example:**
```
User: "El paciente adulto respira 28 veces por minuto, ¿es normal?"
Tool input:  { "breaths_per_minute": 28, "age_group": "adult" }
Tool output: "Frecuencia respiratoria: 28 rpm. Estado: TAQUIPNEA leve — monitorear..."
```

---

### `fever_converter`

Converts temperature between scales and classifies fever severity.

| Parameter | Type | Values |
|-----------|------|--------|
| `temperature` | `number` | Temperature value |
| `from_scale` | `string` | `"C"` \| `"F"` \| `"K"` |

Severity ladder: Normal (36.1–37.5°C) → Febrícula → Fiebre leve → Moderada → Alta → HIPERPIREXIA

**Example:**
```
User: "La fiebre marca 102°F, ¿es grave?"
Tool input:  { "temperature": 102, "from_scale": "F" }
Tool output: "Temperatura: 38.9°C | 102.0°F | 312.0K. Estado: Fiebre leve — antitérmico y consultar médico."
```

---

### `pulse_evaluator`

Evaluates heart rate (pulse) by age group.

| Parameter | Type | Values |
|-----------|------|--------|
| `heart_rate` | `integer` | Beats per minute |
| `age_group` | `string` | `"adult"` \| `"child"` \| `"infant"` |

Normal ranges: adult 60–100 bpm · child 70–120 bpm · infant 100–160 bpm

**Example:**
```
User: "Mi pulso es de 130 latidos por minuto, ¿debo preocuparme?"
Tool input:  { "heart_rate": 130, "age_group": "adult" }
Tool output: "Frecuencia cardíaca: 130 lpm. Estado: TAQUICARDIA — requiere evaluación médica urgente..."
```

---

### `Conocimiento Médico` (RAG)

Retrieves relevant chunks from **MSD Manuals** medical pages stored in Supabase pgvector.

- **topK**: 5 chunks · **embedding**: text-embedding-3-small (1536 dim)
- Activated for: first aid, CPR, Heimlich, wounds, burns, fractures, poisoning, seizures, bites, sprains

**RAG source URLs** (scraped by `scripts/populate_rag.py`):
```
msdmanuals.com → Hemorragia nasal, Ahogamiento, Esguinces, Paro cardíaco / RCP,
                  Material básico de primeros auxilios, Mordeduras y picaduras,
                  Fracturas, Quemaduras, Intoxicaciones
```

---

## Technical Decisions

### Why semantic cache at the backend (not n8n)?
The cache is checked before calling n8n. A cache hit returns in ~120ms vs ~2–4s for an LLM call. Moving it to n8n would add a round-trip to the webhook before even checking the cache.

### Why `hasOutputParser: false` in the AI Agent?
With `hasOutputParser: true`, n8n wraps the output in its own JSON structure, breaking the free-form `{"response":…,"tool_used":…}` format we rely on. The Code node after the agent cleans markdown and parses the JSON explicitly.

### Why tool responses are not cached?
Tool outputs depend on the exact numerical inputs provided (weight, temperature, heart rate). Caching them would risk returning the wrong calculation for a different set of values with a similar question. Only direct LLM responses (no tool) go to cache.

### Why `tool_latency` is tracked separately?
Total latency includes TTS audio generation. Showing the raw total would mislead users about how fast the agent was. `tool_latency` measures only the n8n round-trip, which is what the tool card displays.

### Why intelligent context summarization?
With 7 verbatim messages, long conversations exceed gpt-4o-mini's effective attention window and slow the agent. Messages ≤3 are included verbatim; older messages are summarized to 80 chars each, preserving topical continuity without context overflow.

### Why base64 audio (no Supabase Storage)?
Audio files are transient — they are specific to one response and never retrieved again. Storing them in Supabase Storage would require a delete job. A base64 data URI avoids external storage entirely and works offline.

---

## Setup

### Requirements

- Python 3.10+
- A Supabase project with pgvector extension
- An OpenAI API key (GPT-4o-mini, Whisper, TTS, Embeddings)
- An n8n cloud account (free tier works)

### 1 — Virtual environment

```bash
# From project root — one venv for all modules
python3 -m venv venv
source venv/bin/activate        # Linux / Mac
# venv\Scripts\activate         # Windows

pip install -r requirements.txt
```

### 2 — Environment variables

```bash
cp backend/.env.example backend/.env
cp scripts/.env.example scripts/.env
```

Fill `backend/.env`:
```
OPENAI_API_KEY=sk-proj-...
SUPABASE_URL=https://xxxx.supabase.co
SUPABASE_SECRET_KEY=eyJhbGc...    # service role key
N8N_WEBHOOK_URL=https://your-instance.app.n8n.cloud/webhook/sos-auxilio
```

Fill `scripts/.env`:
```
OPENAI_API_KEY=sk-proj-...
SUPABASE_URL=https://xxxx.supabase.co
SUPABASE_ANON_KEY=eyJhbGc...
SUPABASE_SECRET_KEY=eyJhbGc...
```

### 3 — Supabase schema

Run `supabase/schema.sql` in the Supabase SQL Editor.

This creates:
- `rag_documents` — pgvector table for RAG chunks
- `semantic_cache` — pgvector table for semantic cache
- `match_documents(query_embedding, filter, match_count)` — required by n8n Vector Store node
- `match_cache(query_embedding_input, match_threshold, match_count)` — used by backend

### 4 — Populate RAG

```bash
cd scripts
python populate_rag.py
# Scrapes 9 MSD Manuals pages → ~180 chunks in rag_documents
```

### 5 — (Optional) Seed semantic cache

```bash
cd scripts
python seed_cache.py
# Pre-populates cache with 8 verified first-aid FAQs
```

### 6 — Import n8n workflow

1. Open your n8n cloud instance → Workflows → Import
2. Upload `N8N/Agent AI-final.json`
3. Configure credentials: **OpenAI API**, **Supabase**, **HTTP Bearer Auth** (for Vision)
4. Activate the workflow
5. Copy the webhook URL → paste as `N8N_WEBHOOK_URL` in `backend/.env`

### 7 — Start the backend

```bash
cd backend
fastapi dev src/main.py
# Server on http://localhost:8000
# Health check: GET /health
```

### 8 — Open the frontend

```bash
cd frontend
python -m http.server 3000
# Open http://localhost:3000
```

Or open `frontend/index.html` directly in a browser.

---

## API Reference

### `POST /api/chat`

**Request:**
```json
{
  "message":  "Mi temperatura es 39.5°C",
  "messages": [{"role": "user", "content": "..."}, {"role": "assistant", "content": "..."}],
  "image":    null,
  "mode":     "text"
}
```

**Response:**
```json
{
  "response":     "Temperatura: 39.5°C | 103.1°F | 312.6K. Estado: Fiebre moderada — atención médica recomendada.",
  "from_cache":   false,
  "tool_used":    "fever_converter",
  "tool_summary": "Temperatura: 39.5°C | 103.1°F | 312.6K.",
  "tool_latency": 1842,
  "audio_url":    null,
  "latency":      1901
}
```

### `POST /api/transcribe`

**Request:** `multipart/form-data` with field `audio` (any audio file).

**Response:** `{ "text": "transcription text" }`

### `GET /health`

**Response:** `{ "status": "ok" }`

---

## Emergency Notice

This assistant provides informational first aid guidance only and does not replace professional medical care.
**In life-threatening emergencies, always call 123 (Colombia).**
