"""Loopback-only Playwright fixture. Production never imports this module."""
import base64
import io
import json
import os
import tempfile
import wave
from pathlib import Path

import httpx
import uvicorn
from fastapi import HTTPException
from fastapi.responses import JSONResponse

scratch = tempfile.TemporaryDirectory(prefix="sunosignal-browser-")
os.environ.update(DATABASE_URL=f"sqlite:///{Path(scratch.name) / 'browser.db'}",
                  WISPR_API_KEY="mock-wispr", OPENAI_API_KEY="mock-openai", TTS_API_KEY="",
                  OPENAI_MODEL="gpt-4o-mini", TTS_MODEL="tts-1", TTS_VOICE="alloy")

from app import main, providers

events = {"recognition": [], "interpretation": [], "speech": []}
scenario = "success"
account = "அரசுப் பள்ளி சந்திப்பில் வெள்ளம். நான்கு பேர் பாதிக்கப்பட்டுள்ளனர்."


@main.app.middleware("http")
async def fixture_routes(request, call_next):
    global scenario
    if request.url.path == "/__test/stats":
        return JSONResponse(events)
    if request.url.path == "/__test/setup" and request.method == "POST":
        scenario = (await request.json())["scenario"]
        for group in events.values():
            group.clear()
        return JSONResponse({"ok": True})
    return await call_next(request)


def mock_post(url, key, payload, label):
    if url == providers.WISPR_URL:
        assert key == "mock-wispr" and "language" not in payload
        raw = base64.b64decode(payload["audio"], validate=True)
        providers.validate_wav(raw)
        with wave.open(io.BytesIO(raw), "rb") as stream:
            events["recognition"].append({"channels": stream.getnchannels(), "rate": stream.getframerate(),
                "bits": stream.getsampwidth() * 8, "seconds": stream.getnframes() / stream.getframerate(),
                "language_hint": "language" in payload})
        initial = len(events["recognition"]) == 1
        return httpx.Response(200, json={"text": account if initial else "yes",
                                         "detected_language": "ta" if initial else "en"})
    assert key == "mock-openai"
    if url.endswith("/audio/speech"):
        events["speech"].append(payload["input"])
        if scenario == "retry":
            raise HTTPException(502, "Synthetic speech relay failure")
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as stream:
            stream.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            stream.writeframes(b"\0" * 6400)
        return httpx.Response(200, content=buffer.getvalue(), headers={"content-type": "audio/wav"})
    assert url.endswith("/chat/completions")
    value = json.loads(payload["messages"][1]["content"])
    if "caller_speech" in value:
        events["interpretation"].append(value["caller_speech"])
        if scenario == "retry" and len(events["interpretation"]) == 1:
            raise HTTPException(502, "Synthetic interpretation failure")
        initial = value["caller_speech"] == account
        facts = {"category": "flood", "locality": "Government School junction", "people": 4,
                 "children": 0, "injuries": 0, "needs": "shelter"} if initial else {}
        output = {"intent": "account" if initial else "yes", "facts": facts,
                  "english": "Four people affected by flooding at Government School junction." if initial else "yes"}
    else:
        assert value["language"] == "ta"
        output = {"text": "யாராவது உடனடி ஆபத்தில் இருக்கிறார்களா?" if "immediate danger?" in value["prompt"]
                  else "அரசுப் பள்ளி சந்திப்பில்தான் சம்பவம் நடந்ததா?"}
    return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(output)}}]})


providers.post = mock_post
if __name__ == "__main__":
    uvicorn.run(main.app, host="127.0.0.1", port=8765, log_level="warning")
