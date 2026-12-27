"""No phone integration. None selects keyboard input, an empty script means silence."""


class Phone:
    def __init__(self, script=None, echo=False):
        self.script = script
        self.echo = echo or script is None
        self.counts = {}

    def say(self, s, text):
        s["turns"].append({"agent": text})
        if self.echo:
            print("Agent  ", text)

    def ask(self, s, prompt, kind="replies"):
        self.say(s, prompt)
        if self.script is None:
            try:
                value = input("You    ").strip()
            except EOFError:
                value = ""
        else:
            i = self.counts.get(kind, 0)
            self.counts[kind] = i + 1
            values = self.script.get(kind, [])
            value = values[i] if i < len(values) else ""
            if self.echo:
                print("Caller ", value or "(silence)")
        s["turns"].append({"customer": value})
        return value

    def more(self):
        return self.script is not None and self.counts.get("replies", 0) < len(
            self.script.get("replies", [])
        )
