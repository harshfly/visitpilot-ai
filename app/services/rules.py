import re

SAFETY = "Please stop using the appliance. If it is safe to do so, switch it off and unplug it. If there is fire or heavy smoke, leave and call emergency services."
DANGER = re.compile(
    r"\b(?:burn(?:ing|t)?|smok(?:e|ing)|sparks?|sparking|shock(?:s|ed)?|fire|gas (?:smell|leak)|smell (?:of )?gas|jalne ki (?:badb[uo]+|smell)|dhu+a[nm]?|current lag\w*|aag)\b|जलने|धु[आएँं]|करंट|चिंगारी|आग(?!े)|गैस की (?:बदबू|गंध)",
    re.I,
)
STOP = re.compile(
    r"\b(?:do not|don['’]?t|never|stop)\s+(?:ever\s+)?call(?:ing)?\b|call mat (?:kar|karo|karna)|कॉल मत|फोन मत|फ़ोन मत",
    re.I,
)
COST = re.compile(
    r"(repair|fix|part|spare|ठीक|मरम्मत|बनवाने|पार्ट).*(price|cost|charge|kitn|खर्च|कीमत|कितन|पैसे|dam|daam)|(price|cost|how much|kitn|कितन|कीमत|खर्च).*(repair|fix|parts?|ठीक|मरम्मत|बनवाने|पार्ट)",
    re.I,
)
VAGUE = re.compile(r"after lunch|sometime|maybe|शायद|कभी भी", re.I)


def guard(text):
    if STOP.search(text):
        return "opt_out"
    if DANGER.search(text):
        return "danger"
    return None
