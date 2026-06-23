import os
import httpx


async def call_n8n_agent(message: str, messages: list, image: str, mode: str):
    # Read URL inside function so load_dotenv() in main.py always runs first
    webhook_url = os.getenv("N8N_WEBHOOK_URL")
    # 60s timeout — n8n agent can be slow on first response (cold LLM + RAG retrieval)
    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(webhook_url, json={
            "message":  message,
            "messages": messages,
            "image":    image,
            "mode":     mode
        })
        response.raise_for_status()
        return response.json()