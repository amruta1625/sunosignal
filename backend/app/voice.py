import json
from pathlib import Path

from .fixtures import LANDMARKS, POINTS, now

PROTOCOLS = json.loads(Path(__file__).with_name("first_aid.json").read_text())
QUESTIONS = {
    "danger": "Is anyone in immediate danger?",
    "locality": "Where did it happen? A nearby landmark is enough.",
    "category": "What happened? For example, was it a flood, a road accident, or a crowd incident?",
    "people": "How many people are affected in total, including children?",
    "children": "How many children are affected?",
    "injuries": "How many people are injured?",
    "needs": "What help is needed?",
}
CLARIFICATIONS = {
    "danger": "Is anyone in danger right now? You can say yes, no, or I don’t know.",
    "locality": "Can you name a nearby road, neighborhood, or landmark? You can say I don’t know.",
    "category": "What kind of incident are you reporting? You can say I don’t know.",
    "people": "About how many people are affected? An estimate is fine. You can say I don’t know.",
    "children": "About how many children are affected? You can say zero or I don’t know.",
    "injuries": "About how many people are injured? You can say zero or I don’t know.",
    "needs": "What help should the simulated control room send? You can say I don’t know.",
}
LIMIT = 2
INITIAL = "Tell me what happened and where. This is a fictional exercise."


def create(cid):
    return {"id": cid, "language": None, "phase": "account", "fields": {}, "messages": [],
            "asked": {}, "unknown": [], "location": None, "checked_point": None,
            "aid_offered": False, "topic": None, "step": None, "human_requested": False,
            "case_id": None, "submitted": False, "processed": {}, "pending": None,
            "question": None, "reply": None}


def public(state):
    exposed = {k: v for k, v in state.items() if k not in ("processed", "pending")}
    pending = state["pending"]
    exposed["pending"] = {key: pending[key] for key in ("id", "text", "language")} if pending else None
    return exposed


def summary(fields):
    def say(key):
        value = fields.get(key)
        if value is None:
            return "unknown"
        if isinstance(value, bool):
            return "yes" if value else "no"
        return str(value)

    values = [f"Incident type: {say('category')}", f"Location: {say('locality')}",
              f"People affected: {say('people')}", f"Children: {say('children')}",
              f"Injuries: {say('injuries')}", f"Immediate danger: {say('danger')}",
              f"Help requested: {say('needs')}"]
    return ". ".join(values) + ". Say yes to confirm this exercise report, or tell me what to correct."


def update_facts(state, interpretation, intent):
    fields = state["fields"]
    changes = interpretation.facts.model_dump(exclude_none=True)
    explicit_unknown = set(interpretation.unknown) - changes.keys()
    question = state["question"]
    if question and question not in changes:
        if intent == "unknown":
            explicit_unknown.add(question)
        elif intent in ("yes", "no") and question == "danger":
            changes[question] = intent == "yes"
        elif intent == "no" and question in ("children", "injuries"):
            changes[question] = 0
    if "locality" in explicit_unknown or ("locality" in changes and
                                         changes["locality"].casefold() != (fields.get("locality") or "").casefold()):
        fields.update(latitude=None, longitude=None, location_confirmed=False)
        state["checked_point"] = None
        state["asked"]["landmark"] = 0
        locality = changes.get("locality", "").casefold().strip(" .")
        state["location"] = LANDMARKS.get(locality)
    fields.update(changes)
    for key in explicit_unknown:
        fields[key] = None
    state["unknown"] = sorted((set(state["unknown"]) - changes.keys()) | explicit_unknown)


def intake(state, revisit=False):
    state["question"] = None
    fields = state["fields"]
    state["phase"] = "intake"
    if fields.get("danger") is None and "danger" not in state["unknown"] and state["asked"].get("danger", 0) < LIMIT:
        return ask(state, "danger")
    if fields.get("injuries") and not state["aid_offered"]:
        state["phase"] = "aid_offer"
        state["aid_offered"] = True
        return "Would you like first-aid demonstration guidance or a simulated human operator?"
    if state["location"] and state["checked_point"] != state["location"] and state["asked"].get("landmark", 0) < LIMIT:
        state["asked"]["landmark"] = state["asked"].get("landmark", 0) + 1
        state["phase"] = "landmark"
        return f"Is the exercise location at {fields['locality']} where the incident happened?"
    for key in QUESTIONS:
        if fields.get(key) is None and key not in state["unknown"] and state["asked"].get(key, 0) < LIMIT:
            return ask(state, key)
    for key, prompt in CLARIFICATIONS.items():
        attempts = state["asked"].get(key, 0)
        if (fields.get(key) is None and key not in state["unknown"]
                and (attempts == LIMIT or (revisit and attempts == LIMIT + 1))):
            return ask(state, key, prompt)
    state["phase"] = "review"
    return summary(fields)


def ask(state, key, prompt=None):
    state["question"] = key
    state["asked"][key] = state["asked"].get(key, 0) + 1
    return prompt or QUESTIONS[key]


def handoff(state, suffix=None):
    state["human_requested"] = True
    state["aid_offered"] = True
    state["topic"] = state["step"] = None
    prompt = suffix or intake(state)
    return "A simulated human-assistance request was recorded. It is pending until an operator acknowledges it. " + prompt


def check(state):
    topic = state["fields"].get("injury_type")
    if topic not in PROTOCOLS or state["language"] not in PROTOCOLS[topic]["scripts"]:
        return handoff(state)
    state.update(phase="aid_check", topic=topic, step=None, question=None)
    script = PROTOCOLS[topic]["scripts"][state["language"]]
    return {"text": script["disclaimer"] + " " + script["check"], "fixed": True}


def step(state):
    protocol = PROTOCOLS[state["topic"]]
    script = protocol["scripts"][state["language"]]
    index = state["step"]
    return {"text": script["steps"][index], "fixed": True,
            "guidance": {"topic": state["topic"], "version": protocol["version"],
                         "step": index + 1, "total": len(script["steps"]), "source": protocol["source"]}}


def status(report):
    if not report:
        return "There is no case in this conversation yet."
    message = f"Case {report['id']}. The stored status is {report['status']}."
    if report["team"]:
        message += f" Simulated team: {report['team']}."
    if report["human_requested"]:
        message += (" The simulated operator acknowledged the assistance request." if report["human_acknowledged"]
                    else " The simulated human-assistance request is pending.")
    if report["confirmation_pending"]:
        message += " Caller confirmation is pending."
    return message


def advance(state, interpretation, detected, original, report, preferred_language=None):
    intent = interpretation.intent
    phase = state["phase"]
    fact_changes = interpretation.facts.model_dump(exclude_none=True)
    revised_report = phase == "review" and any(state["fields"].get(key) != value
                                               for key, value in fact_changes.items())
    outside_guidance = phase not in ("aid_step", "aid_check")
    substantive = intent in ("account", "correction") or (
        intent not in ("status", "repeat", "slower") and bool(fact_changes)
    )
    if preferred_language and outside_guidance:
        state["language"] = preferred_language
    elif not state["language"] or (outside_guidance and substantive and len(original.strip()) >= 24):
        state["language"] = detected
    if intent == "status":
        result = state["reply"]
        if result and result.get("guidance"):
            return status(report)
        prompt = result.get("english") if result and not result.get("fixed") and not state["submitted"] else None
        return status(report) + (f" {prompt}" if prompt else "")
    correction_during_aid = phase in ("aid_step", "aid_check") and bool(
        interpretation.facts.model_dump(exclude_none=True)
        or interpretation.unknown)
    if intent in ("repeat", "slower") and not correction_during_aid:
        result = dict(state["reply"] or {"english": INITIAL})
        if phase == "aid_step" and state["step"] is not None:
            result = step(state)
        elif preferred_language and "english" in result:
            result.pop("text", None)
        return {**result, "speed": 0.8 if intent == "slower" else 1}
    if state["submitted"]:
        if intent == "human":
            return handoff(state, "You can ask for the stored case status.")
        return "This exercise report is confirmed. Ask for its status, or start a new conversation."

    old_topic = state["topic"]
    if phase != "account" or intent in ("account", "correction", "human", "first_aid"):
        update_facts(state, interpretation, intent)
    if intent == "human":
        return handoff(state)
    if phase in ("aid_step", "aid_check"):
        new_topic = state["fields"].get("injury_type")
        if new_topic != old_topic:
            return check(state) if new_topic in PROTOCOLS else handoff(state)
        if intent == "stop":
            state["topic"] = state["step"] = None
            return intake(state)
        if phase == "aid_check":
            if intent == "yes" and not interpretation.unknown:
                state.update(phase="aid_step", step=0)
                return step(state)
            if intent in ("no", "unknown", "account", "correction") or correction_during_aid:
                return handoff(state)
            return check(state)
        if intent in ("account", "correction", "no", "unknown") or fact_changes:
            return handoff(state)
        if intent in ("next", "yes"):
            state["step"] += 1
            if state["step"] == len(PROTOCOLS[old_topic]["scripts"][state["language"]]["steps"]):
                state["topic"] = state["step"] = None
                return intake(state)
        return step(state)
    if intent == "first_aid" or (phase == "aid_offer" and intent == "yes"):
        state["aid_offered"] = True
        return check(state)
    if phase == "landmark":
        if state["location"] and "locality" not in fact_changes and intent in ("yes", "no", "unknown"):
            state["checked_point"] = state["location"]
            if intent == "yes":
                lat, lon = POINTS[state["location"]]
                state["fields"].update(latitude=lat, longitude=lon, location_confirmed=True)
            elif intent == "no":
                state["fields"].update(locality=None, latitude=None, longitude=None, location_confirmed=False)
                state["asked"]["locality"] = 0
    if phase == "review" and intent == "yes" and not fact_changes and not interpretation.unknown:
        state.update(phase="submitted", submitted=True)
        return f"Exercise report {state['case_id']} confirmed. You can ask for the stored case status."
    if phase == "account" and intent not in ("account", "correction"):
        return INITIAL
    return intake(state, revisit=revised_report)


def account(pending, interpretation):
    return {"original": pending["text"], "english": interpretation.english, "intent": interpretation.intent,
            "language": pending["language"], "at": now()}


def append_message(state, pending, interpretation, reply):
    caller = account(pending, interpretation)
    state["messages"].extend([
        {"role": "caller", **caller},
        {"role": "assistant", **reply, "language": state["language"], "at": caller["at"]},
    ])
