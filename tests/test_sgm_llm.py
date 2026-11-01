"""Tests for the model wrapper. Offline: the streamed Ollama answers are faked."""
import os
import sys
import time
import unittest
from pathlib import Path

import shutil
import tempfile

ROOT = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp())
shutil.copytree(ROOT / "worlds", TMP / "worlds")
os.environ.setdefault("SGM_WORLDS_DIR", str(TMP / "worlds"))   # tests must never touch your real worlds
os.environ.setdefault("SGM_SAVE_DIR", str(TMP / "saves"))
os.environ.setdefault("SGM_DEBUG", "0")
sys.path.insert(0, str(ROOT))

from sgm import config, llm  # noqa: E402


# Other test files replace these with fakes. Keep the real ones so this file tests the real code.
REAL = {n: getattr(llm, n) for n in ("json_chat", "generate", "stream_chat", "_chunks", "_vram_note")}


def chunk(text, done=False, reason=None):
    c = {"message": {"content": text}, "done": done}
    if reason:
        c["done_reason"] = reason
    return c


class LlmTests(unittest.TestCase):
    def setUp(self):
        for name, fn in REAL.items():
            setattr(llm, name, fn)
        self._deadline = llm.CALL_DEADLINE

    def tearDown(self):
        llm._chunks, llm.CALL_DEADLINE = REAL["_chunks"], self._deadline

    def test_json_reading_stops_at_the_first_complete_object(self):
        consumed = []

        def fake(payload):
            for piece in ['{"a":', ' 1}']:
                consumed.append(piece)
                yield chunk(piece)
            for _ in range(100000):             # a model that will not stop producing blank space
                consumed.append(" ")
                yield chunk("\n")
            raise AssertionError("kept reading after the answer was complete")
        llm._chunks = fake
        self.assertEqual(llm.json_chat([], {"properties": {}}), {"a": 1})
        self.assertLessEqual(len(consumed), 3)

    def test_runaway_json_gives_up_at_the_deadline(self):
        def fake(payload):
            while True:
                time.sleep(0.01)
                yield chunk("   ")              # never produces an object
        llm._chunks = fake
        llm.CALL_DEADLINE = 0.1
        t0 = time.time()
        self.assertIsNone(llm.json_chat([], {"properties": {}}, tries=2))
        self.assertLess(time.time() - t0, 2)

    def test_trailing_garbage_after_json_is_ignored(self):
        llm._chunks = lambda payload: (c for c in [chunk('{"ok": true}'), chunk("   garbage", done=True)])
        self.assertEqual(llm.json_chat([], {"properties": {}}), {"ok": True})

    def test_narration_cut_off_by_the_token_cap_ends_on_a_full_sentence(self):
        llm._chunks = lambda payload: (c for c in [chunk("You stand in a damp cave. The pool ripples softly. Water dri"),
                                              chunk("", done=True, reason="length")])
        self.assertEqual(llm.generate([]), "You stand in a damp cave. The pool ripples softly.")

    def test_finished_narration_is_returned_untouched(self):
        llm._chunks = lambda payload: (c for c in [chunk("You wait"), chunk(".", done=True, reason="stop")])
        self.assertEqual(llm.generate([]), "You wait.")

    def test_progress_is_reported_while_tokens_arrive(self):
        from sgm import ui
        calls = []
        real = ui.progress
        ui.progress = lambda label, n, cap: calls.append((label, n))
        try:
            llm._chunks = lambda payload: (c for c in [chunk("You "), chunk("wait"), chunk(".", done=True)])
            llm.generate([])
        finally:
            ui.progress = real
        self.assertEqual(calls[0], ("Narrating", 0))              # shown before the first token arrives
        self.assertTrue(all(label == "Narrating" for label, _ in calls))

    def test_each_kind_of_call_gets_a_readable_label(self):
        self.assertEqual(llm._label_for({"properties": {"features": 1}}), "Building the scene")
        self.assertEqual(llm._label_for({"properties": {"kind": 1, "destination": 1}}), "Reading your action")
        self.assertEqual(llm._label_for({"properties": {"violations": 1}}), "Checking the narration")
        self.assertEqual(llm._label_for({"properties": {}}), "Thinking")

    def test_gpu_spill_is_reported(self):
        class Resp:
            def json(self):
                return {"models": [{"name": "m", "size": 10_000, "size_vram": 6_000}]}
        real = llm.httpx.get
        llm.httpx.get = lambda *a, **k: Resp()
        try:
            import contextlib
            import io
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                llm._vram_note("m")
        finally:
            llm.httpx.get = real
        self.assertIn("60%", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
