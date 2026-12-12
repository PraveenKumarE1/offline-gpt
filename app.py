import json
import queue
import threading
import urllib.error
import urllib.request
import tkinter as tk
from tkinter import messagebox, ttk


OLLAMA_URL = "http://127.0.0.1:11434"
DEFAULT_MODEL = "qwen2.5:3b"


class OfflineChatApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Offline AI Chat")
        self.root.geometry("760x620")
        self.root.minsize(520, 420)

        self.events = queue.Queue()
        self.history = []
        self.busy = False

        self._build_ui()
        self.root.after(50, self._process_events)
        self.refresh_models()

    def _build_ui(self):
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(1, weight=1)

        toolbar = ttk.Frame(self.root, padding=(12, 10))
        toolbar.grid(row=0, column=0, sticky="ew")
        toolbar.columnconfigure(3, weight=1)

        ttk.Label(toolbar, text="Model:").grid(row=0, column=0, padx=(0, 6))
        self.model_var = tk.StringVar()
        self.model_combo = ttk.Combobox(
            toolbar, textvariable=self.model_var, state="readonly", width=24
        )
        self.model_combo.grid(row=0, column=1, padx=(0, 8))
        ttk.Button(toolbar, text="Refresh", command=self.refresh_models).grid(
            row=0, column=2
        )
        self.status_var = tk.StringVar(value="Checking local model...")
        ttk.Label(toolbar, textvariable=self.status_var).grid(
            row=0, column=3, sticky="e", padx=(8, 0)
        )

        chat_frame = ttk.Frame(self.root, padding=(12, 0, 12, 8))
        chat_frame.grid(row=1, column=0, sticky="nsew")
        chat_frame.rowconfigure(0, weight=1)
        chat_frame.columnconfigure(0, weight=1)

        self.chat = tk.Text(
            chat_frame,
            wrap="word",
            state="disabled",
            padx=12,
            pady=10,
            font=("Segoe UI", 10),
        )
        self.chat.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(chat_frame, command=self.chat.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.chat.configure(yscrollcommand=scrollbar.set)
        self.chat.tag_configure("user", foreground="#155eef", spacing1=10)
        self.chat.tag_configure("assistant", foreground="#222222", spacing1=10)
        self.chat.tag_configure("error", foreground="#b42318")

        input_frame = ttk.Frame(self.root, padding=(12, 0, 12, 12))
        input_frame.grid(row=2, column=0, sticky="ew")
        input_frame.columnconfigure(0, weight=1)

        self.input_box = tk.Text(input_frame, height=4, wrap="word", font=("Segoe UI", 10))
        self.input_box.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.input_box.bind("<Control-Return>", self._send_shortcut)

        buttons = ttk.Frame(input_frame)
        buttons.grid(row=0, column=1, sticky="ns")
        self.send_button = ttk.Button(buttons, text="Send", command=self.send_message)
        self.send_button.grid(row=0, column=0, sticky="ew")
        ttk.Button(buttons, text="New chat", command=self.new_chat).grid(
            row=1, column=0, sticky="ew", pady=(6, 0)
        )
        ttk.Label(input_frame, text="Ctrl+Enter to send").grid(
            row=1, column=0, sticky="w", pady=(4, 0)
        )

    def _send_shortcut(self, _event):
        self.send_message()
        return "break"

    def _append_text(self, text, tag=None):
        self.chat.configure(state="normal")
        self.chat.insert("end", text, tag)
        self.chat.see("end")
        self.chat.configure(state="disabled")

    def refresh_models(self):
        self.status_var.set("Checking local model...")
        threading.Thread(target=self._load_models, daemon=True).start()

    def _load_models(self):
        try:
            request = urllib.request.Request(f"{OLLAMA_URL}/api/tags")
            with urllib.request.urlopen(request, timeout=4) as response:
                data = json.loads(response.read().decode("utf-8"))
            models = [item["name"] for item in data.get("models", [])]
            self.events.put(("models", models))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, KeyError) as exc:
            self.events.put(("models_error", str(exc)))

    def send_message(self):
        if self.busy:
            return

        prompt = self.input_box.get("1.0", "end-1c").strip()
        model = self.model_var.get()
        if not prompt:
            return
        if not model:
            messagebox.showwarning(
                "No local model",
                "No model is installed in Ollama. Connect to the internet once to "
                "download a model, then use it offline.",
            )
            return

        self.input_box.delete("1.0", "end")
        self._append_text(f"You:\n{prompt}\n\n", "user")
        self._append_text("Assistant:\n", "assistant")
        self.busy = True
        self.send_button.configure(state="disabled")
        self.model_combo.configure(state="disabled")
        self.status_var.set("Generating locally...")

        conversation = self.history + [{"role": "user", "content": prompt}]
        threading.Thread(
            target=self._generate_reply,
            args=(model, conversation),
            daemon=True,
        ).start()

    def _generate_reply(self, model, conversation):
        body = json.dumps(
            {"model": model, "messages": conversation, "stream": True}
        ).encode("utf-8")
        request = urllib.request.Request(
            f"{OLLAMA_URL}/api/chat",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        parts = []
        try:
            with urllib.request.urlopen(request, timeout=300) as response:
                for line in response:
                    if not line.strip():
                        continue
                    payload = json.loads(line.decode("utf-8"))
                    if payload.get("error"):
                        raise RuntimeError(payload["error"])
                    text = payload.get("message", {}).get("content", "")
                    if text:
                        parts.append(text)
                        self.events.put(("token", text))
            self.events.put(("complete", model, conversation[-1]["content"], "".join(parts)))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace").strip()
            self.events.put(("generation_error", f"Ollama returned HTTP {exc.code}: {detail}"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, RuntimeError) as exc:
            self.events.put(("generation_error", str(exc)))

    def new_chat(self):
        if self.busy:
            return
        self.history.clear()
        self.chat.configure(state="normal")
        self.chat.delete("1.0", "end")
        self.chat.configure(state="disabled")

    def _process_events(self):
        try:
            while True:
                event = self.events.get_nowait()
                kind = event[0]
                if kind == "models":
                    models = event[1]
                    self.model_combo.configure(values=models)
                    if models:
                        current = self.model_var.get()
                        self.model_var.set(
                            current if current in models else (
                                DEFAULT_MODEL if DEFAULT_MODEL in models else models[0]
                            )
                        )
                        self.status_var.set(f"{len(models)} local model(s) ready")
                    else:
                        self.model_var.set("")
                        self.status_var.set("No local models found")
                elif kind == "models_error":
                    self.status_var.set("Ollama is not available")
                    self._append_text(
                        "Could not reach Ollama. Make sure Ollama is running, then "
                        "click Refresh.\n\n",
                        "error",
                    )
                elif kind == "token":
                    self._append_text(event[1], "assistant")
                elif kind == "complete":
                    _, model, prompt, answer = event
                    self.history.extend(
                        [
                            {"role": "user", "content": prompt},
                            {"role": "assistant", "content": answer},
                        ]
                    )
                    self._append_text("\n\n")
                    self.status_var.set(f"Ready - {model}")
                    self._finish_generation()
                elif kind == "generation_error":
                    self._append_text(f"\n\nError: {event[1]}\n\n", "error")
                    self.status_var.set("Generation failed - check Ollama")
                    self._finish_generation()
        except queue.Empty:
            pass
        self.root.after(50, self._process_events)

    def _finish_generation(self):
        self.busy = False
        self.send_button.configure(state="normal")
        self.model_combo.configure(state="readonly")
        self.input_box.focus_set()


def main():
    root = tk.Tk()
    OfflineChatApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
