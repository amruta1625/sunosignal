import io
import struct
import wave

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import db, main, providers
from app.schemas import Interpretation


def wav(seconds=0.5, amplitude=3000, rate=16000):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as stream:
        stream.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        stream.writeframes(struct.pack("<hh", amplitude, -amplitude) * int(seconds * rate / 2))
    return buffer.getvalue()


@pytest.fixture
def client(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    monkeypatch.setattr(db, "engine", engine)
    monkeypatch.setattr(db, "Session", sessionmaker(engine, expire_on_commit=False))
    for bucket in main.EVENTS.values():
        bucket.clear()
    with TestClient(main.app) as client:
        yield client
    engine.dispose()


@pytest.fixture
def auth(client):
    result = client.post("/api/workspaces")
    assert result.status_code == 201
    return {"Authorization": "Bearer " + result.json()["token"]}


@pytest.fixture
def conversation(client, auth):
    result = client.post("/api/conversations", headers=auth)
    assert result.status_code == 201
    return result.json()["id"]


@pytest.fixture
def mocked_voice(monkeypatch):
    queue = []
    calls = []
    monkeypatch.setattr(providers, "keys", lambda: dict.fromkeys(("recognition", "ai", "speech"), True))

    def transcribe(raw, language=None):
        calls.append("recognition")
        return queue[0][0]

    def interpret(pending, state):
        calls.append("interpretation")
        assert pending["text"] == queue[0][0]["text"]
        result = queue[0][1]
        if isinstance(result, Exception):
            raise result
        queue.pop(0)
        return result

    def translate(prompt, language):
        calls.append(f"translate:{language}")
        return f"[{language}] {prompt}" if language != "en" else prompt

    monkeypatch.setattr(providers, "transcribe", transcribe)
    monkeypatch.setattr(providers, "interpret", interpret)
    monkeypatch.setattr(providers, "translate", translate)

    def prepare(intent, facts=None, language="en", original=None, unknown=None, fail=None):
        original = original or intent
        queue.append(({"text": original, "language": language}, fail or Interpretation.model_validate({
            "intent": intent, "facts": facts or {}, "english": original, "unknown": unknown or [],
        })))

    return prepare, calls, queue
