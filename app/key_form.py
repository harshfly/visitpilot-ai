"""Local alternative to the hidden terminal prompts. Run with python -m app.key_form."""

import tkinter as tk
import webbrowser
from queue import Empty, Queue
from threading import Thread
from tkinter import ttk

from langsmith import tracing_context

from app.config import setting
from app.llm import PROVIDERS
from app.setup import SMITH_REGIONS, choose, describe, save, smith

SERVICES = {**PROVIDERS, "LANGSMITH": ("LangSmith", "https://smith.langchain.com")}


def verify(keys, events, endpoint=None, workspace=None):
    # Only the main thread touches Tk. Keep credentials out of status messages.
    with tracing_context(enabled=False):
        for provider, value in keys.items():
            events.put((provider, "Checking…"))
            try:
                updates = {provider + "_API_KEY": value}
                if provider == "LANGSMITH":
                    updates.update(smith(value, endpoint, workspace))
                    updates.update(
                        LANGSMITH_TRACING="true",
                        LANGSMITH_PROJECT=setting("LANGSMITH_PROJECT"),
                    )
                else:
                    updates[provider + "_MODEL"] = choose(provider, value)
                save(updates)
            except Exception as exc:
                events.put((provider, describe(exc)))
            else:
                events.put((provider, "Saved"))
    events.put((None, "Done"))


class KeyForm:
    def __init__(self, root):
        self.root = root
        root.title("Repair Agent | Keys and LangSmith")
        root.resizable(False, False)
        frame = ttk.Frame(root, padding=20)
        frame.pack()
        ttk.Label(frame, text="Repair Agent API keys", font=("Segoe UI", 16, "bold")).grid(
            row=0, column=0, columnspan=4, sticky="w"
        )
        ttk.Label(
            frame,
            text="Use one model provider. Add LangSmith for traces. Blank fields keep saved keys.",
        ).grid(row=1, column=0, columnspan=4, sticky="w", pady=(5, 12))
        self.entries, self.status, self.controls = {}, {}, []
        self.events = Queue()
        self.saved = {p for p in SERVICES if setting(p + "_API_KEY")}
        for row, (p, (name, url, *_)) in enumerate(SERVICES.items(), start=2):
            link = ttk.Button(
                frame, text=name + " ↗", width=18, command=lambda u=url: webbrowser.open(u)
            )
            link.grid(row=row, column=0, sticky="w", pady=7)
            value = tk.StringVar()
            entry = ttk.Entry(
                frame, textvariable=value, width=32, show="•", exportselection=False
            )
            entry.grid(row=row, column=1, padx=8)
            self.entries[p] = value
            self.status[p] = tk.StringVar(value="Saved" if p in self.saved else "Empty")
            value.trace_add("write", lambda *_, k=p: self.count(k))
            paste = ttk.Button(frame, text="Paste", width=8, command=lambda k=p: self.paste(k))
            paste.grid(row=row, column=2)
            ttk.Label(frame, textvariable=self.status[p], width=22).grid(
                row=row, column=3, padx=(10, 0)
            )
            self.controls.extend([entry, paste])
        details = ttk.LabelFrame(frame, text="LangSmith connection", padding=9)
        details.grid(row=6, column=0, columnspan=4, sticky="ew", pady=6)
        ttk.Label(details, text="Site in your browser").grid(row=0, column=0, sticky="w")
        self.site = ttk.Combobox(
            details, values=list(SMITH_REGIONS), state="readonly", width=36
        )
        self.site.set(
            next(
                (
                    site
                    for site, url in SMITH_REGIONS.items()
                    if url == setting("LANGSMITH_ENDPOINT")
                ),
                "smith.langchain.com",
            )
        )
        self.site.grid(row=0, column=1, sticky="w", padx=10, pady=3)
        ttk.Label(details, text="Workspace ID (optional)").grid(row=1, column=0, sticky="w")
        self.workspace = ttk.Entry(details, width=39)
        self.workspace.insert(0, setting("LANGSMITH_WORKSPACE_ID"))
        self.workspace.grid(row=1, column=1, padx=10, pady=3)
        ttk.Label(
            details,
            text="Use a Personal Access Token. Leave the ID blank for your default workspace.",
        ).grid(row=2, column=0, columnspan=2, sticky="w", pady=(6, 0))
        self.message = tk.StringVar(
            value="Paste your LangSmith key in the row above and select Verify and save."
        )
        ttk.Label(frame, textvariable=self.message, wraplength=570).grid(
            row=7, column=0, columnspan=4, sticky="w", pady=(12, 8)
        )
        self.button = ttk.Button(frame, text="Verify and save", command=self.submit)
        self.button.grid(row=8, column=0, columnspan=4, sticky="ew", ipady=5)
        self.controls.append(self.button)
        root.after(
            150, self.controls[6 if self.saved.intersection(PROVIDERS) else 0].focus_set
        )

    def count(self, p):
        n = len(self.entries[p].get().strip())
        self.status[p].set(f"{n} characters" if n else "Saved" if p in self.saved else "Empty")

    def paste(self, p):
        try:
            self.entries[p].set(self.root.clipboard_get().strip())
        except tk.TclError:
            self.status[p].set("Copy text first")

    def submit(self):
        keys = {p: v.get().strip() for p, v in self.entries.items() if v.get().strip()}
        if not keys or not set(PROVIDERS).intersection(self.saved | keys.keys()):
            self.message.set("Enter a Gemini, Groq or OpenRouter key to get started.")
            return
        if any(
            not value.isascii() or any(c.isspace() for c in value) for value in keys.values()
        ):
            self.message.set("Check for spaces or extra lines. Paste one key per field.")
            return
        self.errors = []
        for control in [*self.controls, self.site, self.workspace]:
            control.state(["disabled"])
        self.message.set("Checking with the selected providers. Keep this window open.")
        Thread(
            target=verify,
            args=(keys, self.events, SMITH_REGIONS[self.site.get()], self.workspace.get()),
            daemon=True,
        ).start()
        self.root.after(100, self.poll)

    def poll(self):
        try:
            while True:
                p, message = self.events.get_nowait()
                if p is None:
                    for control in [*self.controls, self.site, self.workspace]:
                        control.state(["!disabled"])
                    if self.errors:
                        self.message.set("\n".join(self.errors))
                    else:
                        self.message.set("Saved to .env. You can close this window.")
                    return
                if message == "Saved":
                    self.saved.add(p)
                    self.entries[p].set("")
                elif message != "Checking…":
                    self.errors.append(
                        message if p == "LANGSMITH" else f"{SERVICES[p][0]} — {message}"
                    )
                    message = "Check details below"
                self.status[p].set(message)
        except Empty:
            self.root.after(100, self.poll)


if __name__ == "__main__":
    window = tk.Tk()
    form = KeyForm(window)
    window.attributes("-topmost", True)
    window.after(1800, lambda: window.attributes("-topmost", False))
    window.mainloop()
