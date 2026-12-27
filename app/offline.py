"""A small deterministic language double for demos and tests. No model or network."""

import os
import re

from app.llm import Unavailable
from app.state import Answer, Extraction


class FakeModel:
    fixture = True
    used = ("offline", "fixture")

    def extract(self, text):
        if os.getenv("SIMULATE_LLM_FAILURE") == "1":
            raise Unavailable("Deliberate extraction failure")
        t = text.lower()
        lang = (
            "hi"
            if re.search("[ऀ-ॿ]", t)
            else "mixed"
            if re.search(r"\b(hai|kar|baje|se|kitna)\b", t)
            else "en"
        )
        slot = next(
            (
                s
                for pattern, s in [
                    (r"9\s*(?:to|से|-)\s*11|s1", "S1"),
                    (r"11\s*(?:to|से|-)\s*1|s2", "S2"),
                    (r"2\s*(?:to|से|-)\s*4|s3", "S3"),
                    (r"4\s*(?:to|से|-)\s*6|s4", "S4"),
                ]
                if re.search(pattern, t)
            ),
            None,
        )
        intent = next(
            (
                i
                for pattern, i in [
                    ("not be home|away|घर पर नहीं", "not_home"),
                    ("cancel|रद्द", "cancel"),
                    ("instead|reschedule", "reschedule"),
                    ("confirm", "confirm"),
                    (r"\?|how much", "question"),
                ]
                if re.search(pattern, t)
            ),
            "provide_details",
        )

        def match(pattern):
            m = re.search(pattern, text, re.I)
            return m.group() if m else None

        return Extraction(
            intent=intent,
            appliance=match(r"\bAC\b|fridge|washer|washing machine|microwave|फ्रिज"),
            problem=match("not cooling|ठंडा नहीं कर रहा|leaking|leak|broken|not working"),
            landmark=match(r"near [^,.]+|[^,]+के पास"),
            preferred_slot=slot,
            slot_clarity="clear" if slot else "vague" if "lunch" in t else "none",
            urgent=False,
            safety_reason=None,
            question=text if intent == "question" else None,
            language=lang,
        )

    def answer(self, text):
        return Answer(found=False, answer="", source_ids=[])
