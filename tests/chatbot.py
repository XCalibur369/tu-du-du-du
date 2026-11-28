"""Chat integration checks. No API requests or model downloads are made here."""
import os
from pathlib import Path
import tempfile
from threading import Event, get_ident
import time
import tkinter as tk
import unittest
from unittest.mock import Mock, patch

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.vectorstores import InMemoryVectorStore
from pydantic import Field

from chatbot.config import ChatConfigurationError, ChatSettings, public_error
from chatbot.manual_agent import ManualChatbot, build_agent, load_chunks
from chatbot.panel import ChatPanel, create_chatbot


class KeywordEmbeddings(Embeddings):
    def embed_documents(self, texts):
        return [self.embed_query(text) for text in texts]

    def embed_query(self, text):
        return [1.0, float(text.lower().count("wing")), float(text.lower().count("brake"))]


class ScriptedModel(BaseChatModel):
    """Real LangChain agent/tool orchestration with fixed, local model replies."""
    replies: list
    seen: list = Field(default_factory=list)
    cursor: int = 0

    @property
    def _llm_type(self):
        return "local-integration-fixture"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.seen.append(list(messages))
        reply = self.replies[self.cursor]
        self.cursor += 1
        return ChatResult(generations=[ChatGeneration(message=reply)])


class ConfigurationTests(unittest.TestCase):
    def test_root_env_paths_and_process_precedence_without_mutating_environment(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {}, clear=True):
            root = Path(tmp)
            (root / ".env").write_text(
                "ANTHROPIC_API_KEY=fixture-only-${LITERAL}\n"
                "COACH_MANUAL_PATH=chatbot/reference.md\nCOACH_TOP_K=2\n", encoding="utf-8")
            settings = ChatSettings.from_env(root)
            self.assertEqual(settings.api_key, "fixture-only-${LITERAL}")
            self.assertEqual(settings.manual_path, root / "chatbot" / "reference.md")
            self.assertEqual(settings.top_k, 2)
            self.assertNotIn("ANTHROPIC_API_KEY", os.environ)
            self.assertNotIn(settings.api_key, repr(settings))
            with patch.dict(os.environ, {"COACH_TOP_K": "3"}):
                self.assertEqual(ChatSettings.from_env(root).top_k, 3)
            (root / ".env").write_text("ANTHROPIC_API_KEY=updated-fixture\n", encoding="utf-8")
            self.assertEqual(ChatSettings.from_env(root).api_key, "updated-fixture")

    def test_invalid_settings_are_actionable_without_echoing_values(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {}, clear=True):
            for name, value in (("COACH_TOP_K", "oops"), ("COACH_TOP_K", "0"),
                                ("COACH_CHAT_TIMEOUT", "999"), ("COACH_CHAT_MODEL", "other:fixture")):
                with self.subTest(name=name, value=value), patch.dict(os.environ, {name: value}):
                    with self.assertRaisesRegex(ChatConfigurationError, name):
                        ChatSettings.from_env(Path(tmp))

    def test_missing_key_fails_before_any_model_loading(self):
        with patch("chatbot.panel.ChatSettings.from_env", return_value=ChatSettings()), \
             patch("chatbot.manual_agent.ManualChatbot") as factory:
            with self.assertRaisesRegex(ChatConfigurationError, "ANTHROPIC_API_KEY"):
                create_chatbot()
            factory.assert_not_called()
        with patch("chatbot.manual_agent.default_embeddings") as embeddings, \
             patch("chatbot.manual_agent.init_chat_model") as model:
            with self.assertRaises(ChatConfigurationError):
                build_agent(settings=ChatSettings())
            embeddings.assert_not_called()
            model.assert_not_called()

    def test_provider_errors_do_not_display_raw_secrets(self):
        for status in (400, 401, 403, 404, 429, 500):
            error = RuntimeError("do-not-display-fixture-key")
            error.status_code = status
            self.assertNotIn("do-not-display", public_error(error))
        self.assertIn("timed out", public_error(TimeoutError("private request")))


class RetrievalTests(unittest.TestCase):
    def test_manual_chunks_keep_sections_skip_navigation_and_reject_empty_files(self):
        chunks = load_chunks()
        self.assertGreater(len(chunks), 20)
        self.assertTrue(all("Table of Contents" != d.metadata["location"] for d in chunks))
        self.assertTrue(any("14.1" in d.metadata["location"] for d in chunks))
        self.assertTrue(all(len(d.page_content) < 1400 for d in chunks))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "empty.md"
            path.write_text("\n", encoding="utf-8")
            with self.assertRaises(ChatConfigurationError):
                load_chunks(path)
            with self.assertRaises(FileNotFoundError):
                load_chunks(path.with_name("missing.md"))

    def test_tool_retrieval_conversation_stream_and_clear(self):
        store = InMemoryVectorStore(KeywordEmbeddings())
        store.add_documents([
            Document(page_content="[14.1] Add front wing for fast-corner understeer.",
                     metadata={"location": "14.1 Understeer in fast corners"}),
            Document(page_content="[7] Brake bias and brake locking.", metadata={"location": "7 Brakes"}),
        ])
        model = ScriptedModel(replies=[
            AIMessage(content="", tool_calls=[{"name": "search_manual", "args": {"query": "front wing"}, "id": "search-1"}]),
            AIMessage(content="Check front wing first. Section 14.1."),
            AIMessage(content="You asked about front wing."),
            AIMessage(content="A fresh conversation."),
        ])
        bot = ManualChatbot(model=model, store=store, settings=ChatSettings(top_k=1))
        self.assertIn("14.1", bot.ask("What about front wing?"))
        tool_results = [m.content for m in model.seen[1] if isinstance(m, ToolMessage)]
        self.assertEqual(len(tool_results), 1)
        self.assertIn("Add front wing", tool_results[0])
        self.assertIn("illustrative", tool_results[0])
        self.assertEqual(bot.sources, ["14.1 Understeer in fast corners"])
        self.assertIn("front wing", "".join(bot.stream("What did I just ask?")))
        self.assertTrue(any(m.type == "human" and m.content == "What about front wing?" for m in model.seen[2]))
        thread = bot.thread_id
        bot.reset()
        self.assertNotEqual(bot.thread_id, thread)
        self.assertIsNone(bot.checkpointer.get_tuple({"configurable": {"thread_id": thread}}))
        self.assertEqual(bot.ask("Hello again"), "A fresh conversation.")
        self.assertFalse(any(m.content == "What about front wing?" for m in model.seen[3]))

    def test_provider_configuration_has_timeouts_and_no_unsupported_temperature(self):
        model = ScriptedModel(replies=[])
        with patch("chatbot.manual_agent.init_chat_model", return_value=model) as initialize:
            build_agent(store=Mock(), settings=ChatSettings(api_key="unused-fixture", timeout=25))
        kwargs = initialize.call_args.kwargs
        self.assertEqual(kwargs["timeout"], 25)
        self.assertEqual(kwargs["max_retries"], 1)
        self.assertNotIn("temperature", kwargs)


@unittest.skipUnless(os.name == "nt" or os.environ.get("DISPLAY"), "desktop required")
class PanelTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.geometry("850x720")
        self.panel = ChatPanel(self.root)
        self.errors = []
        self.root.report_callback_exception = lambda *args: self.errors.append(args)
        self.addCleanup(self.cleanup)

    def cleanup(self):
        if not self.panel.closed.is_set():
            self.panel.close()
        self.root.destroy()

    def wait_for(self, predicate):
        deadline = time.monotonic() + 5
        while not predicate() and time.monotonic() < deadline:
            self.root.update()
            time.sleep(0.005)
        self.assertTrue(predicate())
        self.assertEqual(self.errors, [])

    def test_toggle_is_lazy_and_anchored_at_bottom_right(self):
        factory = Mock()
        self.panel.bot_factory = factory
        self.assertFalse(self.panel.frame.place_info())
        self.panel.launcher.invoke()
        self.assertTrue(self.panel.visible)
        self.assertEqual(self.panel.frame.place_info()["anchor"], "se")
        self.assertEqual(self.panel.frame.place_info()["relx"], "1")
        self.panel._escape(None)
        self.assertFalse(self.panel.visible)
        self.assertFalse(self.panel.frame.place_info())
        factory.assert_not_called()

    def test_slow_reply_keeps_tk_responsive_and_survives_hide(self):
        started, release = Event(), Event()
        worker_ids = []
        bot = Mock(sources=["14.1 Understeer"])

        def stream(question):
            worker_ids.append(get_ident())
            started.set()
            release.wait(3)
            yield "Try front wing. "
            yield "Section 14.1."

        bot.stream = stream
        self.panel.bot_factory = Mock(return_value=bot)
        self.panel.input.insert("1.0", "Understeer?")
        self.panel.send()
        self.wait_for(started.is_set)
        ticks = []
        self.root.after(1, lambda: ticks.append(True))
        self.wait_for(lambda: bool(ticks))
        self.assertTrue(self.panel.busy)
        self.assertNotEqual(worker_ids[0], get_ident())
        self.panel.input.insert("1.0", "Draft next question")
        self.panel.send()  # A second click cannot overlap a pending answer.
        self.panel.show()
        self.panel.hide()
        release.set()
        self.wait_for(lambda: not self.panel.busy)
        self.panel.bot_factory.assert_called_once()
        text = self.panel.transcript.get("1.0", "end")
        self.assertIn("Try front wing. Section 14.1.", text)
        self.assertIn("Manual sections retrieved", text)
        self.assertEqual(self.panel.input.get("1.0", "end-1c"), "Draft next question")
        self.panel.clear()
        bot.reset.assert_called_once()
        self.assertNotIn("Try front wing.", self.panel.transcript.get("1.0", "end"))

    def test_error_restores_question_and_retry_can_initialize_again(self):
        bot = Mock(sources=[], stream=Mock(return_value=iter(["Now ready."])))
        factory = Mock(side_effect=[ChatConfigurationError("Add ANTHROPIC_API_KEY to .env."), bot])
        self.panel.bot_factory = factory
        self.panel.input.insert("1.0", "What is camber?")
        self.panel.send()
        self.wait_for(lambda: not self.panel.busy)
        self.assertIn("ANTHROPIC_API_KEY", self.panel.transcript.get("1.0", "end"))
        self.assertEqual(self.panel.input.get("1.0", "end-1c"), "What is camber?")
        self.panel.send()
        self.wait_for(lambda: not self.panel.busy)
        self.assertIn("Now ready.", self.panel.transcript.get("1.0", "end"))
        self.assertEqual(factory.call_count, 2)

    def test_close_during_pending_request_does_not_wait_or_touch_destroyed_widgets(self):
        started, release = Event(), Event()

        def factory():
            started.set()
            release.wait(3)
            return Mock(sources=[], stream=lambda _: iter(["Late answer"]))

        self.panel.bot_factory = factory
        self.panel.input.insert("1.0", "Hello")
        self.panel.send()
        self.wait_for(started.is_set)
        before = time.monotonic()
        self.panel.close()
        self.assertLess(time.monotonic() - before, 0.2)
        release.set()
        self.panel.worker.join(timeout=2)
        self.assertFalse(self.panel.worker.is_alive())
        self.assertTrue(self.panel.events.empty())
        self.root.update()
        self.assertEqual(self.errors, [])
