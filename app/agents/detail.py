from app.config import SLOTS
from app.db.mongo import log
from app.llm import Unavailable
from app.services import rag, rules, scheduler

LABELS = {
    "en": ["appliance problem", "nearby landmark", "preferred time slot"],
    "hi": ["उपकरण की समस्या", "नज़दीकी पहचान", "पसंदीदा समय"],
    "mixed": ["appliance ki problem", "paas ka landmark", "preferred time"],
}
FIELDS = ["problem", "landmark", "preferred_slot"]


def local(s, en, hi, mixed):
    return {"hi": hi, "mixed": mixed}.get(s["language"], en)


def missing(s):
    return [f for f in FIELDS if not s["details"].get(f)]


def prompt(s):
    if s["offered"]:
        return (
            local(
                s,
                "That slot is full. Please choose",
                "यह समय उपलब्ध नहीं है। चुनें",
                "Yeh slot full hai. Choose karein",
            )
            + " "
            + ", ".join(SLOTS[k] for k in s["offered"])
        )
    fields = missing(s)
    if s.get("clarifying") in fields:
        fields = [s["clarifying"]]
    if not fields:
        return local(
            s,
            "Any questions? Enter to finish.",
            "कोई सवाल? पूरा करने के लिए Enter दबाएँ।",
            "Koi sawaal? Enter to finish.",
        )
    labels = LABELS[s["language"]]
    return (
        local(s, "Please share", "कृपया बताएं", "Bataiye")
        + " "
        + ", ".join(labels[FIELDS.index(f)] for f in fields)
        + "."
    )


def detail(s, db, phone, models):
    s.update(route="decision", question="")
    text = phone.ask(s, prompt(s))
    if not text:
        if missing(s):
            s["error"] = "No clear response to detail request"
        return s
    flag = rules.guard(text)
    if flag:
        if any("ऀ" <= c <= "ॿ" for c in text):
            s["language"] = "hi"
        s["intent"] = flag
        log(db, s, "extractions", provider="rules", model=None, intent=flag)
        return s
    try:
        x = models.extract(text).model_dump()
    except Unavailable as e:
        s["error"] = str(e)
        log(
            db,
            s,
            "extractions",
            provider=models.used[0],
            model=models.used[1],
            error=s["error"],
        )
        return s
    if rules.VAGUE.search(text):
        x.update(preferred_slot=None, slot_clarity="vague")
    s.update(extraction=x, language=x["language"])
    log(db, s, "extractions", provider=models.used[0], model=models.used[1], data=x)
    if x["intent"] == "opt_out" or x["urgent"]:
        s["intent"] = "opt_out" if x["intent"] == "opt_out" else "danger"
        return s
    if x["intent"] in ("confirm", "cancel", "not_home", "reschedule"):
        s["intent"] = x["intent"]
    if s["intent"] in ("cancel", "not_home"):
        return s
    d = s["details"]
    d.update({k: x[k].strip() for k in FIELDS + ["appliance"] if x[k] and x[k].strip()})
    if x["slot_clarity"] == "vague":
        d.pop("preferred_slot", None)
    # A time request can be phrased as a question ("Can you come 2 to 4?").
    time_request = bool(x["preferred_slot"] and (s["intent"] == "reschedule" or s["offered"]))
    if (
        not time_request and (x["question"] or x["intent"] == "question")
    ) or rules.COST.search(text):
        s.update(question=text, route="faq")
        return s
    if x["intent"] == "unclear" and not missing(s) and not time_request:
        s["error"] = "Unclear response"
        return s
    slot = d.get("preferred_slot")
    if s["offered"]:
        if slot not in s["offered"] or not x["preferred_slot"]:
            s["error"] = "No alternative accepted"
            return s
        s["offered"] = []
    if slot and slot != s["visit"]["slot"]:
        s["intent"] = "reschedule"
        free = scheduler.available(db, s["visit"]["visit_date"])
        if not free[slot]:
            return offer(s, free)
    fields = missing(s)
    if fields:
        counts = s["clarify_count"]
        # A clarification for one field must not use up the others' attempts.
        field = "preferred_slot" if x["slot_clarity"] == "vague" else fields[0]
        if counts.get(field):
            s["error"] = "Still missing or vague: " + field
            return s
        counts[field] = 1
        s.update(route="detail", clarifying=field)
    elif phone.more() or (phone.script is None and not s.get("answered")):
        s["route"] = "detail"
    return s


def offer(s, free):
    s["reasons"].append("Requested slot full. Original booking retained.")
    choices = [k for k, v in free.items() if v and k != s["visit"]["slot"]]
    if choices and not s["clarify_count"].get("alternative"):
        s["clarify_count"]["alternative"] = 1
        s.update(offered=choices, route="detail")
    else:
        s["error"] = "No accepted alternative available"
    return s


def faq(s, db, phone, models):
    text, ids, review = rag.answer(
        s["question"], models, s["language"], getattr(models, "fixture", False)
    )
    phone.say(s, text)
    s["answered"] = True
    s["reasons"].append("FAQ: " + (", ".join(ids) or "no evidence"))
    log(
        db,
        s,
        "extractions",
        provider=models.used[0] if ids and "diagnosis" not in ids else "rules",
        model=models.used[1],
        source_ids=ids,
        answer=text,
    )
    if review:
        s.update(
            error="Repair price requires diagnosis"
            if "diagnosis" in ids
            else "Question outside FAQ",
            route="decision",
        )
    elif not missing(s) and not phone.more() and phone.script is not None:
        s["route"] = "decision"
    elif len(s["turns"]) > 32:
        s.update(error="Conversation limit reached", route="decision")
    else:
        s["route"] = "detail"
    return s
