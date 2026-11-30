from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException

from app import providers, voice
from app.schemas import Facts, Interpretation
from tests.conftest import wav


COMPLETE = {"category": "flood", "locality": "An unlisted lane", "people": 4, "children": 0,
            "injuries": 0, "danger": False, "needs": "shelter"}


@pytest.fixture
def run(client, auth, conversation, mocked_voice):
    prepare, calls, queue = mocked_voice

    def turn(intent, facts=None, language="en", original=None, unknown=None, rid=None, fail=None,
             audio=None, preferred_language=None):
        prepare(intent, facts, language, original, unknown, fail=fail)
        endpoint = f"/api/conversations/{conversation}/turns/{rid or uuid4()}"
        headers = {**auth, "X-Recording-Language": preferred_language} if preferred_language else auth
        return client.post(endpoint, headers=headers, content=audio or wav())

    return turn, calls, queue


def test_wav_validation():
    providers.validate_wav(wav())
    for raw in (b"bad", wav(seconds=0.2), wav(amplitude=0), wav(rate=8000), wav(seconds=90.1)):
        with pytest.raises(HTTPException) as issue:
            providers.validate_wav(raw)
        assert issue.value.status_code in (413, 422)


def test_wispr_does_not_send_language(monkeypatch):
    def fake(url, key, payload, label):
        assert url == providers.WISPR_URL
        assert key == "test-only"
        assert list(payload) == ["audio"]
        return httpx.Response(200, json={"text": "வெள்ளம்", "detected_language": "ta-IN"})

    monkeypatch.setenv("WISPR_API_KEY", "test-only")
    monkeypatch.setattr(providers, "post", fake)
    assert providers.transcribe(wav()) == {"text": "வெள்ளம்", "language": "ta"}


def test_wispr_requires_valid_detection(monkeypatch):
    monkeypatch.setenv("WISPR_API_KEY", "test-only")
    for missing in (None, "xx", "auto", 7):
        monkeypatch.setattr(providers, "post", lambda *args: httpx.Response(
            200, json={"text": "Test speech", "detected_language": missing}))
        with pytest.raises(HTTPException, match="longer recording"):
            providers.transcribe(wav())


@pytest.mark.parametrize(("provider", "base_url", "model"), [
    ("OPENAI", providers.OPENAI_URL, "whisper-1"),
    ("GROQ", providers.GROQ_URL, "whisper-large-v3"),
])
def test_single_key_enables_voice(monkeypatch, provider, base_url, model):
    audio = wav()

    def fake(url, *, headers, files, data, timeout):
        assert url == f"{base_url}/audio/transcriptions"
        assert headers == {"Authorization": "Bearer test-only"}
        assert files == {"file": ("report.wav", audio, "audio/wav")}
        assert data == {"model": model, "response_format": "verbose_json"}
        return httpx.Response(200, request=httpx.Request("POST", url),
                              json={"text": "வெள்ளம்", "language": "tamil"})

    monkeypatch.delenv("WISPR_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv(f"{provider}_API_KEY", "test-only")
    monkeypatch.setattr(providers.httpx, "post", fake)
    assert all(providers.keys()[name] for name in ("recognition", "ai", "speech"))
    assert providers.keys().get("browser_speech", False) == (provider == "GROQ")
    assert providers.transcribe(audio) == {"text": "வெள்ளம்", "language": "ta"}


def test_low_confidence_groq_transcription_asks_to_repeat(monkeypatch):
    def fake(url, **kwargs):
        assert kwargs["data"]["language"] == "ne"
        return httpx.Response(200, request=httpx.Request("POST", url), json={
            "text": "unclear", "language": "ne",
            "segments": [{"avg_logprob": -1.4}, {"avg_logprob": -1.2}],
        })

    monkeypatch.setenv("GROQ_API_KEY", "test-only")
    monkeypatch.setattr(providers.httpx, "post", fake)
    with pytest.raises(HTTPException, match="words were unclear") as issue:
        providers.transcribe(wav(), "ne")
    assert issue.value.status_code == 422


def test_invalid_structured_evidence_is_rejected(monkeypatch):
    monkeypatch.setattr(providers, "chat", lambda *args: {
        "intent": "account", "english": "a flood", "facts": {"injuries": "2", "latitude": 13.061}})
    with pytest.raises(HTTPException, match="invalid evidence"):
        providers.interpret({"text": "flood", "language": "en"}, voice.create("case"))


@pytest.mark.parametrize(("language", "answer"), [
    ("en", "Eight people are affected in total."),
    ("hi", "कुल आठ लोग प्रभावित हैं।"),
    ("ne", "जम्मा आठ जना प्रभावित छन्।"),
    ("te", "మొత్తం ఎనిమిది మంది ప్రభావితులయ్యారు."),
])
def test_answer_to_active_count_question_is_saved_even_if_labeled_status(run, language, answer):
    turn, _, _ = run
    first = turn("account", {**COMPLETE, "people": None}).json()["conversation"]
    assert first["question"] == "people"
    result = turn("status", {"people": 8}, language=language, original=answer,
                  preferred_language=language).json()
    assert result["conversation"]["fields"]["people"] == 8
    assert result["conversation"]["phase"] == "review"
    assert result["conversation"]["messages"][-2]["intent"] == "account"
    assert result["conversation"]["messages"][-1]["language"] == language


def test_danger_asked_before_aid_and_unknown_retained(client, auth, run):
    turn, _, _ = run
    first = turn("account", {**COMPLETE, "danger": None, "injuries": 2}).json()["conversation"]
    assert first["question"] == "danger"
    report = client.get(f"/api/reports/{first['case_id']}", headers=auth).json()
    assert report["confirmation_pending"] and report["fields"]["injuries"] == 2
    second = turn("unknown").json()["conversation"]
    assert second["phase"] == "aid_offer"
    third = turn("no").json()["conversation"]
    assert third["phase"] == "review" and "Immediate danger: unknown" in third["reply"]["text"]


def test_missing_fields_get_questions_and_a_final_clarification(run):
    turn, _, _ = run
    first = turn("account", {**COMPLETE, "category": None, "people": None}).json()["conversation"]
    assert first["question"] == "category"
    next_turn = turn("unknown").json()["conversation"]
    assert next_turn["question"] == "people"
    assert turn("account").json()["conversation"]["question"] == "people"
    clarified = turn("account").json()["conversation"]
    assert clarified["question"] == "people"
    assert "An estimate is fine" in clarified["reply"]["text"]
    review = turn("unknown").json()["conversation"]
    assert review["phase"] == "review"
    assert review["question"] is None
    assert "Incident type: unknown" in review["reply"]["text"]
    assert "?" not in review["reply"]["text"]


def test_review_correction_stores_crowd_and_city_and_resumes_questions(run):
    turn, _, _ = run
    turn("account", {**COMPLETE, "people": None})
    for _ in range(3):
        review = turn("account").json()["conversation"]
    assert review["phase"] == "review"
    correction = turn("correction", {"category": "crowd incident", "locality": "Chennai"},
                      unknown=["category", "locality"]).json()["conversation"]
    assert correction["fields"]["category"] == "crowd incident"
    assert correction["fields"]["locality"] == "Chennai"
    assert correction["fields"]["latitude"] is None
    assert correction["question"] == "people"


def test_summary_is_only_finalisation_and_corrections_repeat_review(client, auth, run):
    turn, _, _ = run
    first = turn("account", {**COMPLETE, "locality": "Government School junction"}).json()["conversation"]
    assert first["phase"] == "landmark" and not first["fields"]["location_confirmed"]
    interim = turn("yes").json()["conversation"]
    assert interim["phase"] == "review" and not interim["submitted"]
    assert interim["fields"]["location_confirmed"]
    correction = turn("correction", {"locality": "Market junction", "people": 6}).json()["conversation"]
    assert correction["phase"] == "landmark" and correction["fields"]["latitude"] is None
    reread = turn("yes").json()["conversation"]
    assert reread["phase"] == "review" and "People affected: 6" in reread["reply"]["text"]
    assert turn("yes").json()["conversation"]["submitted"]
    assert not client.get(f"/api/reports/{reread['case_id']}", headers=auth).json()["confirmation_pending"]


def test_short_english_yes_retains_tamil_long_account_switches(run):
    turn, calls, _ = run
    first = turn("account", {**COMPLETE, "locality": "Government School junction"},
                 "ta", "அரசுப் பள்ளி சந்திப்பில் வெள்ளம்").json()["conversation"]
    assert first["language"] == "ta"
    follow = turn("yes", language="en", original="yes").json()["conversation"]
    assert follow["language"] == "ta" and calls.count("translate:ta") == 2
    switched = turn("correction", {"people": 5}, "en", "Actually five people were affected in total").json()["conversation"]
    assert switched["language"] == "en" and switched["phase"] == "review"


def test_selected_hindi_switches_reply_in_existing_conversation(run):
    turn, _, _ = run
    initial = turn("account", COMPLETE).json()["conversation"]
    assert initial["language"] == "en"
    updated = turn("correction", {"needs": "police"}, language="hi", original="पुलिस भेजें",
                   preferred_language="hi").json()["conversation"]
    assert updated["id"] == initial["id"]
    assert updated["messages"][0]["language"] == "en"
    assert updated["messages"][-1]["language"] == "hi"
    assert updated["fields"]["needs"] == "police"


def test_human_request_visible_before_reply_translation_and_reads_stored_status(client, auth, conversation, run, monkeypatch):
    turn, calls, _ = run
    original_translate = providers.translate

    def fail(*args):
        raise HTTPException(502, "Translation is temporarily unavailable")

    monkeypatch.setattr(providers, "translate", fail)
    rid = uuid4()
    assert turn("human", language="ta", rid=rid).status_code == 502
    state = client.get(f"/api/conversations/{conversation}", headers=auth).json()
    url = f"/api/reports/{state['case_id']}"
    pending = client.get(url, headers=auth).json()
    assert pending["confirmation_pending"] and pending["human_requested"] and not pending["human_acknowledged"]
    assert len(pending["accounts"]) == 1
    monkeypatch.setattr(providers, "translate", original_translate)
    restored = client.post(f"/api/conversations/{conversation}/turns/{rid}", headers=auth).json()
    assert "pending" in restored["reply"]["text"]
    assert calls.count("interpretation") == 1
    assert len(client.get(url, headers=auth).json()["accounts"]) == 1
    assert client.patch(url, headers=auth, json={"acknowledge_human": True, "status": "acknowledged"}).status_code == 200
    reply = turn("status").json()["reply"]["text"]
    assert "stored status is acknowledged" in reply and "simulated operator acknowledged" in reply


def test_aid_requires_scenario_and_never_confirms_case(client, auth, run):
    turn, calls, _ = run
    turn("account", {**COMPLETE, "injuries": 1, "injury_type": "bleeding"}, "ta")
    chosen = turn("yes").json()["conversation"]
    assert chosen["phase"] == "aid_check" and not chosen["submitted"]
    translated_before = calls.count("translate:ta")
    first = turn("yes").json()
    assert first["reply"]["guidance"]["step"] == 1
    assert first["reply"]["text"] == voice.PROTOCOLS["bleeding"]["scripts"]["ta"]["steps"][0]
    slowed = turn("slower").json()["reply"]
    assert slowed["speed"] == 0.8 and slowed["text"] == first["reply"]["text"]
    following = turn("next").json()
    assert following["reply"]["guidance"]["step"] == 2
    assert calls.count("translate:ta") == translated_before
    case = following["conversation"]["case_id"]
    assert client.get(f"/api/reports/{case}", headers=auth).json()["history"][-1]["guidance"]["version"] == "demo-1"
    end = turn("yes").json()["conversation"]
    assert end["phase"] == "review" and not end["submitted"]


def test_changed_aid_requires_new_check_then_unsupported_handoff(run):
    turn, _, _ = run
    turn("account", {**COMPLETE, "injuries": 1, "injury_type": "bleeding"})
    turn("first_aid")
    turn("yes")
    changed = turn("correction", {"injury_type": "burn"}).json()["conversation"]
    assert changed["phase"] == "aid_check" and changed["topic"] == "burn"
    handed = turn("no", {"injury_type": "unsupported"}).json()
    assert handed["conversation"]["human_requested"]
    assert "guidance" not in handed["reply"]


def test_attempt_limits_and_unavailable_aid_language(run):
    turn, _, _ = run
    first = turn("account", {**COMPLETE, "danger": None, "injuries": 1, "injury_type": "burn"}, "bn").json()["conversation"]
    assert first["question"] == "danger"
    second = turn("account").json()["conversation"]
    assert second["question"] == "danger" and second["asked"]["danger"] == 2
    third = turn("account").json()["conversation"]
    assert third["phase"] == "aid_offer"
    assert turn("first_aid").json()["conversation"]["human_requested"]


def test_retry_resumes_and_replays_without_provider_calls(client, auth, conversation, run, monkeypatch):
    turn, calls, queue = run
    rid = uuid4()
    endpoint = f"/api/conversations/{conversation}/turns/{rid}"
    assert turn("account", COMPLETE, rid=rid, fail=HTTPException(502, "Try again")).status_code == 502
    saved = client.get(f"/api/conversations/{conversation}", headers=auth).json()["pending"]
    assert saved["id"] == str(rid) and saved["text"] == "account"
    queue[0] = (queue[0][0], Interpretation(intent="account", english="account", facts=Facts(**COMPLETE)))
    assert client.post(f"/api/conversations/{conversation}/turns/{uuid4()}", headers=auth, content=wav()).status_code == 409
    accepted = client.post(endpoint, headers=auth)
    assert accepted.status_code == 200
    assert calls.count("recognition") == 1
    once = list(calls)

    def fail(*args):
        raise HTTPException(502, "TTS unavailable")

    monkeypatch.setattr(providers, "speech", fail)
    assert client.get(f"/api/conversations/{conversation}/speech/1", headers=auth).status_code == 502
    assert client.post(endpoint, headers=auth).json() == accepted.json()
    assert calls == once
    assert len(client.get("/api/reports", headers=auth).json()["reports"]) == 6
