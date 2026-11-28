"""A floating Tk chat panel; model work never runs on Tk's event thread."""
from __future__ import annotations

from queue import Empty, Queue
from threading import Event, Thread
import tkinter as tk
from tkinter import ttk

from .config import ChatSettings, public_error

INK, MUTED, GREEN = "#162c35", "#52676f", "#126b53"
PAPER, WHITE, BORDER = "#f1f5f3", "#ffffff", "#b7cdc2"
FONT = "Segoe UI"


def create_chatbot():
    settings = ChatSettings.from_env()
    settings.require_key()
    # Opening the coach or the panel does not import LangChain or load weights.
    from .manual_agent import ManualChatbot
    return ManualChatbot(settings=settings)


class ChatPanel:
    def __init__(self, root: tk.Tk, bot_factory=None):
        self.root = root
        self.bot_factory = bot_factory or create_chatbot
        self.bot = None
        self.visible = False
        self.busy = False
        self.reply_started = False
        self.closed = Event()
        self.events = Queue()
        self.poll_job = None
        self.worker = None
        self.previous_focus = None
        self.question = ""

        self.launcher = tk.Button(
            root, text="Ask coach", command=self.toggle, font=(FONT, 11, "bold"),
            bg=GREEN, fg=WHITE, activebackground="#0b5843", activeforeground=WHITE,
            relief="flat", borderwidth=0, padx=20, pady=9, cursor="hand2",
        )
        self.launcher.place(relx=1, rely=1, x=-18, y=-14, anchor="se")
        self.frame = tk.Frame(root, bg=WHITE, highlightbackground=BORDER, highlightthickness=1)
        self._layout()
        self._welcome()
        self.resize_binding = root.bind("<Configure>", self._resize, add="+")
        self.escape_binding = root.bind("<Escape>", self._escape, add="+")

    def _layout(self):
        header = tk.Frame(self.frame, bg=GREEN, padx=14, pady=9)
        header.pack(fill="x")
        title = tk.Frame(header, bg=GREEN)
        title.pack(side="left")
        tk.Label(title, text="Ask the coach", bg=GREEN, fg=WHITE,
                 font=(FONT, 13, "bold"), anchor="w").pack(anchor="w")
        tk.Button(header, text="Hide", command=self.hide, font=(FONT, 9, "bold"),
                  bg=GREEN, fg=WHITE, activebackground="#0b5843", activeforeground=WHITE,
                  relief="flat", borderwidth=0, cursor="hand2").pack(side="right")
        self.clear_button = tk.Button(
            header, text="Clear", command=self.clear, font=(FONT, 9), bg=GREEN, fg=WHITE,
            activebackground="#0b5843", activeforeground=WHITE, disabledforeground="#9bc7b7",
            relief="flat", borderwidth=0, cursor="hand2",
        )
        self.clear_button.pack(side="right", padx=(0, 8))

        # Pack the composer first so it keeps its height when the window shrinks.
        composer = tk.Frame(self.frame, bg=PAPER, padx=12, pady=10)
        composer.pack(side="bottom", fill="x")
        self.status = tk.Label(composer, text="",
                               font=(FONT, 9), bg=PAPER, fg=MUTED, anchor="w", justify="left",
                               wraplength=380)
        input_box = tk.Frame(composer, bg=WHITE, highlightbackground=BORDER, highlightthickness=1)
        input_box.pack(fill="x")
        self.input = tk.Text(input_box, height=2, width=26, wrap="word", font=(FONT, 11),
                             relief="flat", bg=WHITE, fg=INK, insertbackground=GREEN,
                             padx=8, pady=8, undo=True)
        self.input.pack(side="left", fill="both", expand=True)
        self.input.bind("<Return>", self._enter)
        self.input.bind("<Shift-Return>", self._newline)
        self.send_button = tk.Button(
            input_box, text="Send", command=self.send, font=(FONT, 10, "bold"),
            bg=GREEN, fg=WHITE, activebackground="#0b5843", activeforeground=WHITE,
            relief="flat", borderwidth=0, cursor="hand2", padx=12, pady=7,
        )
        self.send_button.pack(side="right", padx=(4, 8))

        conversation = tk.Frame(self.frame, bg=WHITE)
        conversation.pack(fill="both", expand=True, padx=(12, 5), pady=10)
        self.transcript = tk.Text(
            conversation, wrap="word", width=35, height=8, font=(FONT, 11),
            bg=WHITE, fg=INK, relief="flat", borderwidth=0, state="disabled",
            padx=3, pady=3, cursor="arrow", spacing1=2, spacing3=3,
        )
        scroll = ttk.Scrollbar(conversation, command=self.transcript.yview)
        self.transcript.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.transcript.pack(side="left", fill="both", expand=True)
        for name, color in (("you", GREEN), ("coach", INK), ("notice", "#89541d")):
            self.transcript.tag_configure(name, foreground=color, font=(FONT, 10, "bold"), spacing1=10)
        self.transcript.tag_configure("muted", foreground=MUTED, font=(FONT, 9))

    def _write(self, text, tag=None):
        at_bottom = self.transcript.yview()[1] >= 0.98
        self.transcript.configure(state="normal")
        self.transcript.insert("end", text, (tag,) if tag else ())
        self.transcript.configure(state="disabled")
        if at_bottom:
            self.transcript.see("end")

    def _welcome(self):
        self._write("Try: What should I check for understeer in fast corners?\n", "muted")

    def _set_status(self, text):
        self.status.configure(text=text)
        if text:
            self.status.pack(fill="x", pady=(0, 7), before=self.input.master)
        else:
            self.status.pack_forget()

    def toggle(self):
        self.hide() if self.visible else self.show()

    def show(self):
        if self.closed.is_set():
            return
        self.previous_focus = self.root.focus_get()
        self.visible = True
        self._fit()
        self.frame.lift()
        self.launcher.configure(text="Hide chat")
        self.input.focus_set()

    def hide(self):
        self.frame.place_forget()
        self.visible = False
        self.launcher.configure(text="Ask coach")
        if self.previous_focus is not None and self.previous_focus.winfo_exists():
            self.previous_focus.focus_set()

    def _escape(self, _event):
        if self.visible:
            self.hide()
            return "break"

    def _resize(self, event):
        if event.widget is self.root and self.visible:
            self._fit()

    def _fit(self):
        width = min(420, max(300, self.root.winfo_width() - 36))
        height = min(530, max(320, self.root.winfo_height() - 100))
        self.frame.place(relx=1, rely=1, x=-18, y=-66, anchor="se", width=width, height=height)
        self.status.configure(wraplength=width - 30)

    def _enter(self, _event):
        self.send()
        return "break"

    def _newline(self, _event):
        self.input.insert("insert", "\n")
        return "break"

    def send(self):
        if self.busy or self.closed.is_set():
            return
        question = self.input.get("1.0", "end-1c").strip()
        if not question:
            return
        if len(question) > 4000:
            self._set_status("Please keep your question under 4,000 characters.")
            return
        self.question = question
        self.input.delete("1.0", "end")
        self._write("\nYou\n", "you")
        self._write(question + "\n")
        self.transcript.see("end")
        self.reply_started = False
        self.busy = True
        self.send_button.configure(state="disabled")
        self.clear_button.configure(state="disabled")
        self._set_status("Looking up your manual…" if self.bot else
                         "Preparing chat… First use may download the search model.")
        self.worker = Thread(target=self._run, args=(question, self.bot), daemon=True,
                             name="manual-chat")
        self.worker.start()
        self.poll_job = self.root.after(40, self._poll)

    def _run(self, question, bot):
        # Only queue messages here. Even root.after must stay on the Tk thread.
        try:
            if bot is None:
                bot = self.bot_factory()
            if self.closed.is_set():
                return
            self.events.put(("bot", bot))
            for piece in bot.stream(question):
                if self.closed.is_set():
                    return
                if piece:
                    self.events.put(("text", piece))
            self.events.put(("done", list(getattr(bot, "sources", ()))))
        except Exception as error:
            if not self.closed.is_set():
                self.events.put(("error", public_error(error)))

    def _poll(self):
        self.poll_job = None
        if self.closed.is_set():
            return
        # Limit each drain so a fast stream cannot monopolize telemetry's event loop.
        for _ in range(100):
            try:
                kind, value = self.events.get_nowait()
            except Empty:
                break
            if kind == "bot":
                self.bot = value
                self._set_status("Searching the manual and writing a reply…")
            elif kind == "text":
                if not self.reply_started:
                    self._write("\nCoach\n", "coach")
                    self.reply_started = True
                self._write(value)
            elif kind == "done":
                if not self.reply_started:
                    self._write("\nNo answer was returned. Try asking again.\n", "notice")
                else:
                    self._write("\n")
                if value:
                    self._write("\nManual sections retrieved:\n" + "\n".join("• " + s for s in value) + "\n", "muted")
                self._finish("")
            elif kind == "error":
                self._write("\nChat needs attention\n", "notice")
                self._write(value + "\n")
                if self.bot is not None:
                    self._write("The chat connection was reset. Your next question starts a new conversation.\n", "muted")
                self.bot = None  # A retry reloads .env, including a corrected API key.
                if not self.input.get("1.0", "end-1c").strip():
                    self.input.insert("1.0", self.question)
                self._finish("Check the message above, then send again.")
        if self.busy:
            self.poll_job = self.root.after(40, self._poll)

    def _finish(self, status):
        self.busy = False
        self.send_button.configure(state="normal")
        self.clear_button.configure(state="normal")
        self._set_status(status)

    def clear(self):
        if self.busy or self.closed.is_set():
            return
        if self.bot is not None:
            self.bot.reset()
        self.transcript.configure(state="normal")
        self.transcript.delete("1.0", "end")
        self.transcript.configure(state="disabled")
        self.input.delete("1.0", "end")
        self._welcome()
        self._set_status("")

    def close(self):
        self.closed.set()
        if self.poll_job is not None:
            self.root.after_cancel(self.poll_job)
            self.poll_job = None
        self.root.unbind("<Configure>", self.resize_binding)
        self.root.unbind("<Escape>", self.escape_binding)
        # A pending network request has a timeout and runs on a daemon thread;
        # closing the coach does not wait for a remote provider.
        self.frame.destroy()
        self.launcher.destroy()
