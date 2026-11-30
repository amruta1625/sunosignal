import os
import secrets
import threading
import time
from collections import deque
from contextlib import asynccontextmanager
from copy import deepcopy
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select, text
from starlette.concurrency import run_in_threadpool

from . import db, fixtures, intelligence, providers, voice
from .schemas import Interpretation, LinkUpdate, ReportUpdate, RoadUpdate

LOCKS = [threading.RLock() for _ in range(64)]
LIMIT_LOCK = threading.Lock()
LIMITS = {"workspace": (30, 300), "provider": (120, 300)}
CONVERSATION_LIMIT = int(os.getenv("SUNOSIGNAL_CONVERSATION_LIMIT", "12"))
EVENTS = {label: deque() for label in LIMITS}


def limit(label):
    maximum, window = LIMITS[label]
    with LIMIT_LOCK:
        bucket = EVENTS[label]
        cutoff = time.monotonic() - window
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= maximum:
            raise HTTPException(429, "The shared demo limit has been reached. Try again in a few minutes.")
        bucket.append(time.monotonic())


def workspace_lock(wid):
    return LOCKS[UUID(wid).int % len(LOCKS)]


@asynccontextmanager
async def lifespan(app):
    db.Base.metadata.create_all(db.engine)
    yield


app = FastAPI(title="SunoSignal", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def no_cache(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


def auth(authorization: str = Header(default="")):
    if not authorization.startswith("Bearer ") or len(authorization) > 150:
        raise HTTPException(401, "A workspace token is required.")
    with db.Session() as session:
        workspace = session.scalar(select(db.Workspace).where(
            db.Workspace.token_hash == db.token_hash(authorization[7:]), db.Workspace.expires > time.time()))
        if workspace is None:
            raise HTTPException(401, "This workspace expired or was deleted.")
        return workspace.id


def validate_workspace(session, wid):
    item = session.get(db.Workspace, wid)
    if item is None or item.expires <= time.time():
        raise HTTPException(401, "This workspace expired or was deleted.")
    return item


def get(session, model, wid, key):
    found = session.get(model, (wid, str(key)))
    if found is None:
        raise HTTPException(404, "This item was not found in your workspace.")
    return found


def settings(session, wid, key, default):
    entry = session.get(db.Setting, (wid, key))
    return deepcopy(entry.data["value"]) if entry else default


def save_setting(session, wid, key, value):
    session.merge(db.Setting(workspace=wid, id=key, data={"value": value}))


def all_reports(session, wid):
    return sorted((record.data for record in session.scalars(select(db.Report).where(db.Report.workspace == wid))),
                  key=lambda item: item["received"], reverse=True)


def budget(session, wid):
    workspace = validate_workspace(session, wid)
    if workspace.voice_budget >= 120:
        raise HTTPException(429, "This workspace has used its provider request budget.")
    limit("provider")
    workspace.voice_budget += 1
    session.commit()


@app.get("/api/health")
def health():
    with db.engine.connect() as connection:
        connection.execute(text("SELECT 1 FROM workspaces LIMIT 1"))
    return {"status": "ok", "database": db.engine.dialect.name}


@app.get("/api/services")
def services():
    return providers.keys()


@app.post("/api/workspaces", status_code=201)
def open_workspace():
    limit("workspace")
    secret = secrets.token_urlsafe(32)
    wid = str(uuid4())
    expiry = time.time() + db.LIFETIME
    with db.Session() as session:
        # Acquire the same workspace lock used by request handlers before expiring data.
        expired = list(session.scalars(select(db.Workspace.id).where(db.Workspace.expires <= time.time())))
    for key in expired:
        with workspace_lock(key), db.Session.begin() as session:
            entry = session.get(db.Workspace, key)
            if entry is not None and entry.expires <= time.time():
                db.wipe(session, key)
                session.delete(entry)
    with db.Session.begin() as session:
        session.add(db.Workspace(id=wid, token_hash=db.token_hash(secret), expires=expiry))
        session.flush()
        fixtures.seed(session, wid)
    return {"token": secret, "expires": expiry}


@app.post("/api/workspaces/reset")
def reset(wid=Depends(auth)):
    with workspace_lock(wid), db.Session.begin() as session:
        validate_workspace(session, wid)
        db.wipe(session, wid)
        fixtures.seed(session, wid)
    return {"ok": True}


@app.delete("/api/workspaces/current", status_code=204)
def delete(wid=Depends(auth)):
    with workspace_lock(wid), db.Session.begin() as session:
        workspace = validate_workspace(session, wid)
        db.wipe(session, wid)
        session.delete(workspace)


@app.get("/api/reports")
def reports(wid=Depends(auth)):
    with db.Session() as session:
        records = all_reports(session, wid)
        return {"reports": records, "relationships": intelligence.relationships(
            records, settings(session, wid, "links", [])), "impact": intelligence.impact(
            records, settings(session, wid, "roads", {}))}


@app.get("/api/reports/{case_id}")
def read_report(case_id: str, wid=Depends(auth)):
    with db.Session() as session:
        return get(session, db.Report, wid, case_id).data


@app.patch("/api/reports/{case_id}")
def update_report(case_id: str, change: ReportUpdate, wid=Depends(auth)):
    with workspace_lock(wid), db.Session.begin() as session:
        validate_workspace(session, wid)
        record = get(session, db.Report, wid, case_id)
        data = deepcopy(record.data)
        if change.status == "assigned" and not change.team:
            raise HTTPException(422, "Select a simulated team before assignment.")
        if change.team and change.status != "assigned":
            raise HTTPException(422, "A simulated team can only be set during assignment.")
        if change.acknowledge_human and not data["human_requested"]:
            raise HTTPException(422, "There is no human-assistance request to acknowledge.")
        if change.fields is not None:
            edits = change.fields.model_dump(exclude_unset=True)
            if edits.get("location_confirmed", False) is None:
                raise HTTPException(422, "Location confirmation must be yes or no.")
            if any(k in edits and edits[k] != data["fields"][k] for k in ("locality", "latitude", "longitude")):
                edits.setdefault("location_confirmed", False)
                if "locality" in edits and edits["locality"] != data["fields"]["locality"]:
                    edits.setdefault("latitude", None)
                    edits.setdefault("longitude", None)
            data["fields"].update(edits)
            lat, lon = (data["fields"][key] for key in ("latitude", "longitude"))
            if (lat is None) != (lon is None) or (data["fields"]["location_confirmed"] and lat is None):
                raise HTTPException(422, "Provide both coordinates to record a confirmed point.")
        if change.status:
            data["status"] = change.status
        if change.team:
            data["team"] = change.team
        if change.acknowledge_human:
            data["human_acknowledged"] = True
        at = fixtures.now()
        if change.note:
            data["notes"].append({"text": change.note, "at": at})
        data["history"].append({"event": "operator update", "at": at, "change": change.model_dump(exclude_unset=True)})
        data["updated"] = at
        record.data = data
        return data


@app.put("/api/roads/{road}")
def update_road(road: str, change: RoadUpdate, wid=Depends(auth)):
    if road not in fixtures.ROADS:
        raise HTTPException(404, "Unknown exercise road.")
    with workspace_lock(wid), db.Session.begin() as session:
        validate_workspace(session, wid)
        roads = settings(session, wid, "roads", {})
        history = roads.get(road, {}).get("history", [])
        event = {**change.model_dump(), "at": fixtures.now()}
        roads[road] = {**event, "history": [*history, event]}
        save_setting(session, wid, "roads", roads)
        return intelligence.impact(all_reports(session, wid), roads)


@app.post("/api/links")
def link(change: LinkUpdate, wid=Depends(auth)):
    with workspace_lock(wid), db.Session.begin() as session:
        validate_workspace(session, wid)
        pair = sorted([change.left, change.right])
        for case in pair:
            get(session, db.Report, wid, case)
        records = all_reports(session, wid)
        links = settings(session, wid, "links", [])
        if pair not in links:
            candidates = intelligence.relationships(records, links)
            if not any([e["left"], e["right"]] == pair for e in candidates):
                raise HTTPException(422, "Only a suggested relationship can be confirmed.")
            links.append(pair)
            save_setting(session, wid, "links", links)
        return intelligence.relationships(records, links)


@app.post("/api/conversations", status_code=201)
def create_conversation(wid=Depends(auth)):
    with workspace_lock(wid), db.Session.begin() as session:
        validate_workspace(session, wid)
        if session.query(db.Conversation).filter_by(workspace=wid).count() >= CONVERSATION_LIMIT:
            raise HTTPException(429, f"This exercise allows up to {CONVERSATION_LIMIT} conversations.")
        cid = str(uuid4())
        data = voice.create(cid)
        session.add(db.Conversation(workspace=wid, id=cid, data=data))
        return voice.public(data)


@app.get("/api/conversations/{cid}")
def read_conversation(cid: UUID, wid=Depends(auth)):
    with db.Session() as session:
        return voice.public(get(session, db.Conversation, wid, cid).data)


def save_report(session, wid, row, previous, state, account, request_id, reply=None, early=False):
    if not state["case_id"]:
        return
    data = deepcopy(row.data if row else fixtures.report(state["case_id"]))
    if not early:
        for key, value in state["fields"].items():
            if key not in previous["fields"] or value != previous["fields"][key]:
                data["fields"][key] = value
        if state["human_requested"]:
            data["human_requested"] = True
        data["accounts"].append(account)
    data["confirmation_pending"] = not state["submitted"]
    at = fixtures.now()
    event = {"event": "voice evidence received" if reply is None else "voice turn",
             "at": at, "request_id": request_id, "phase": state["phase"]}
    if reply is not None:
        event.update(reply=reply["text"], guidance=reply.get("guidance"))
    data["history"].append(event)
    data["updated"] = at
    if row:
        row.data = data
    else:
        session.add(db.Report(workspace=wid, id=state["case_id"], data=data))


def prepare_turn(session, wid, record, previous, pending):
    state = deepcopy(previous)
    prepared = pending.get("prepared")
    if prepared:
        state.update(deepcopy(prepared["state"]))
        interpretation = Interpretation.model_validate(prepared["interpretation"])
        return state, interpretation, dict(prepared["reply"])

    budget(session, wid)
    interpretation = providers.interpret(pending, state)
    question = state["question"]
    answers_question = question and getattr(interpretation.facts, question, None) is not None
    initial_facts = state["phase"] == "account" and interpretation.facts.model_dump(exclude_none=True)
    if ((interpretation.intent == "status" and answers_question)
            or (initial_facts and interpretation.intent not in ("account", "correction", "first_aid", "human"))):
        interpretation = interpretation.model_copy(update={"intent": "account"})
    row = get(session, db.Report, wid, state["case_id"]) if state["case_id"] else None
    if not state["case_id"] and interpretation.intent in ("account", "correction", "human", "first_aid"):
        state["case_id"] = "SS-" + uuid4().hex[:12].upper()
    result = voice.advance(state, interpretation, pending["language"], pending["text"],
                           row.data if row else None, preferred_language=pending.get("preferred_language"))
    reply = {"english": result} if isinstance(result, str) else dict(result)

    if "text" not in reply and state["language"] != "en":
        # Make new evidence and human requests visible before the reply translation finishes.
        if state["case_id"] and (row is None or state["human_requested"] and not previous["human_requested"]):
            save_report(session, wid, row, previous, state, voice.account(pending, interpretation), pending["id"])
            previous["case_id"] = state["case_id"]
            pending["early"] = True
        delta = {key: value for key, value in state.items()
                 if key not in ("pending", "processed", "messages") and value != previous.get(key)}
        pending["prepared"] = {"state": delta, "interpretation": interpretation.model_dump(), "reply": reply}
        record.data = deepcopy(previous)
        session.commit()
    return state, interpretation, reply


def process_turn(wid, cid, rid, audio, language=None):
    with workspace_lock(wid), db.Session() as session:
        validate_workspace(session, wid)
        record = get(session, db.Conversation, wid, cid)
        previous = deepcopy(record.data)
        if rid in previous["processed"]:
            receipt = previous["processed"][rid]
            receipt["conversation"]["messages"] = previous["messages"][:receipt["reply"]["index"] + 1]
            return receipt
        if len(previous["processed"]) >= 40:
            raise HTTPException(429, "This conversation has reached 40 turns.")
        pending = previous["pending"]
        if pending and rid != pending["id"]:
            raise HTTPException(409, "Retry the saved recording before making another.")
        if not pending:
            if not all(providers.keys().values()):
                raise HTTPException(503, "Voice services are not fully configured.")
            providers.validate_wav(audio)
            budget(session, wid)
            recognized = providers.transcribe(audio, language) if language else providers.transcribe(audio)
            pending = {"id": rid, **recognized}
            if language and language == recognized["language"]:
                pending["preferred_language"] = language
            previous["pending"] = pending
            record.data = deepcopy(previous)
            session.commit()
        state, interpretation, reply = prepare_turn(session, wid, record, previous, pending)
        if "text" not in reply:
            if state["language"] != "en":
                budget(session, wid)
            reply["text"] = providers.translate(reply["english"], state["language"])
        reply["index"] = len(state["messages"]) + 1
        reply["speed"] = reply.get("speed", 1)
        voice.append_message(state, pending, interpretation, reply)
        # Status queries may be spoken during guidance. Keep the active step available to repeat.
        if interpretation.intent != "status" or not state["reply"]:
            state["reply"] = reply
        state["pending"] = None
        row = session.get(db.Report, (wid, state["case_id"])) if state["case_id"] else None
        save_report(session, wid, row, previous, state, voice.account(pending, interpretation),
                    rid, reply, early=pending.get("early", False))
        # Store a compact replay receipt. Earlier messages are immutable and reconstructed by index.
        receipt = {"reply": reply, "conversation": voice.public(state)}
        processed = state["processed"]
        processed[rid] = {**receipt, "conversation": {**receipt["conversation"], "messages": []}}
        record.data = state
        session.commit()
        return receipt


@app.post("/api/conversations/{cid}/turns/{rid}")
async def turn(cid: UUID, rid: UUID, request: Request, wid=Depends(auth)):
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > providers.MAX_AUDIO:
            raise HTTPException(413, "The recording exceeds the upload limit.")
        raw.extend(chunk)
    language = request.headers.get("X-Recording-Language")
    if language is not None and language not in providers.ISO_CODES:
        raise HTTPException(422, "Choose a valid recording language.")
    return await run_in_threadpool(process_turn, wid, cid, str(rid), bytes(raw), language)


@app.get("/api/conversations/{cid}/speech/{index}")
def playback(cid: UUID, index: int, wid=Depends(auth)):
    with workspace_lock(wid), db.Session() as session:
        validate_workspace(session, wid)
        messages = get(session, db.Conversation, wid, cid).data["messages"]
        if not 0 <= index < len(messages) or messages[index]["role"] != "assistant":
            raise HTTPException(404, "This spoken reply was not found.")
        message = messages[index]
        budget(session, wid)
        audio = providers.speech(message["text"], message.get("speed", 1))
    return Response(audio, media_type="audio/mpeg")


dist = Path(os.getenv("FRONTEND_DIR", Path(__file__).resolve().parents[2] / "frontend" / "dist"))
if dist.is_dir():
    app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")
