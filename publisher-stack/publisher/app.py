import os
from typing import Any, Dict

import httpx
from fastapi import FastAPI, HTTPException, Request

app = FastAPI(title="Publisher Service")

BUFFER_TOKEN = os.getenv("BUFFER_TOKEN", "").strip()
BUFFER_PROFILE_IDS = [
    x.strip() for x in os.getenv("BUFFER_PROFILE_IDS", "").split(",") if x.strip()
]
CUSTOM_WEBHOOK_URL = os.getenv("CUSTOM_WEBHOOK_URL", "").strip()
SHARED_SECRET = os.getenv("SHARED_SECRET", "").strip()


def build_message(payload: Dict[str, Any]) -> str:
    data = payload.get("data", payload)
    title = data.get("title", "")
    content = data.get("content", "") or data.get("excerpt", "")
    url = data.get("url", "") or data.get("slug", "")
    parts = [p for p in [title, content, url] if p]
    return "\n\n".join(parts).strip()[:2800]


async def send_to_buffer(message: str) -> Dict[str, Any]:
    if not BUFFER_TOKEN or not BUFFER_PROFILE_IDS:
        raise HTTPException(400, "Buffer is not configured")

    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.post(
            "https://api.bufferapp.com/1/updates/create.json",
            data={
                "access_token": BUFFER_TOKEN,
                "text": message,
                "shorten": "true",
                "profile_ids[]": BUFFER_PROFILE_IDS,
            },
        )
    return {"ok": r.status_code < 300, "status": r.status_code, "body": r.text}


async def send_to_webhook(message: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    target = payload.get("publisher_webhook_url") or CUSTOM_WEBHOOK_URL
    if not target:
        raise HTTPException(400, "Custom webhook URL is not configured")

    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.post(
            target,
            json={
                "message": message,
                "payload": payload,
            },
        )
    return {"ok": r.status_code < 300, "status": r.status_code, "body": r.text}


@app.get("/health")
async def health():
    return {
        "ok": True,
        "buffer_configured": bool(BUFFER_TOKEN and BUFFER_PROFILE_IDS),
        "webhook_configured": bool(CUSTOM_WEBHOOK_URL),
    }


@app.post("/publish")
async def publish(request: Request):
    if SHARED_SECRET:
        provided = request.headers.get("x-shared-secret", "")
        if provided != SHARED_SECRET:
            raise HTTPException(401, "Unauthorized")

    payload = await request.json()
    data = payload.get("data", payload)
    publisher = (data.get("publisher") or payload.get("publisher") or "buffer").lower()

    message = build_message(payload)
    if not message:
        raise HTTPException(400, "No content to publish")

    if publisher == "buffer":
        result = await send_to_buffer(message)
    elif publisher in ("webhook", "custom_webhook", "custom"):
        result = await send_to_webhook(message, data)
    else:
        raise HTTPException(400, "Unknown publisher value")

    return {
        "published_via": publisher,
        "message": message,
        "result": result,
    }
