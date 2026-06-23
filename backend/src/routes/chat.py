import time
import os
import base64
import tempfile
from pathlib import Path
from fastapi import APIRouter, UploadFile, File
from pydantic import BaseModel
from typing import Optional, List
import openai
from src.services.cache import check_semantic_cache, store_in_cache
from src.services.n8n import call_n8n_agent

router = APIRouter()
client = openai.OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


class Message(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    message: str
    messages: List[Message] = []
    image: Optional[str] = None
    mode: str = "text"


def generate_tts(text: str) -> Optional[str]:
    """Returns base64 audio data URI or None if TTS fails."""
    try:
        audio_response = client.audio.speech.create(
            model="tts-1",
            voice="nova",
            input=text
        )
        b64 = base64.b64encode(audio_response.content).decode("utf-8")
        return f"data:audio/mpeg;base64,{b64}"
    except Exception as e:
        print(f"TTS error: {e}")
        return None


@router.post("/chat")
async def chat(req: ChatRequest):
    start = time.time()

    # 1. Semantic cache check — skip if image present (images are always unique)
    if not req.image:
        cached = await check_semantic_cache(req.message)
        if cached:
            audio_url = generate_tts(cached["response"]) if req.mode == "audio" else None
            return {
                "response":     cached["response"],
                "from_cache":   True,
                "tool_used":    None,
                "tool_summary": None,
                "tool_latency": None,
                "audio_url":    audio_url,
                "latency":      int((time.time() - start) * 1000)
            }

    # 2. Forward to n8n — measure round-trip separately from TTS so frontend can show tool time
    n8n_start    = time.time()
    n8n_response = await call_n8n_agent(
        message=req.message,
        messages=[m.model_dump() for m in req.messages],
        image=req.image,
        mode=req.mode
    )
    tool_latency = int((time.time() - n8n_start) * 1000)

    response_text = n8n_response.get("response")
    tool_used     = n8n_response.get("tool_used")
    tool_summary  = n8n_response.get("tool_summary")

    # 3. Store in cache — skip if a tool was used (results depend on real-time params)
    if not req.image and response_text and not tool_used:
        await store_in_cache(req.message, response_text)

    # 4. TTS if audio mode — base64 data URI, no external storage needed
    audio_url = generate_tts(response_text) if req.mode == "audio" and response_text else None

    return {
        "response":     response_text,
        "from_cache":   False,
        "tool_used":    tool_used,
        "tool_summary": tool_summary,
        "tool_latency": tool_latency if tool_used else None,
        "audio_url":    audio_url,
        "latency":      int((time.time() - start) * 1000)
    }


@router.post("/transcribe")
async def transcribe(audio: UploadFile = File(...)):
    # Preserve original extension so Whisper receives the correct audio format
    original_ext = Path(audio.filename).suffix if audio.filename else ".webm"
    with tempfile.NamedTemporaryFile(delete=False, suffix=original_ext) as tmp:
        content = await audio.read()
        tmp.write(content)
        tmp_path = tmp.name

    with open(tmp_path, "rb") as f:
        # No language param — Whisper auto-detects (supports bilingual ES/EN)
        transcription = client.audio.transcriptions.create(model="whisper-1", file=f)

    os.unlink(tmp_path)
    return {"text": transcription.text}