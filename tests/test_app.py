"""Window tests. No internet, API key or visible window needed."""
import os
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_stock_tagger import TempFolder, answer, make_photo  # noqa: E402

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

import app  # noqa: E402
import keystore  # noqa: E402
import metadata  # noqa: E402
import providers  # noqa: E402
from engine import ADD, REPLACE, SKIP, Settings  # noqa: E402
from metadata import Metadata  # noqa: E402
from presets import Store  # noqa: E402
from providers import FatalError  # noqa: E402

qt = QApplication.instance() or QApplication([])
Button = QMessageBox.StandardButton


class SlowAI:
    """Answers one photo each time the test calls release()."""

    def __init__(self):
        self.gate, self.replies = threading.Semaphore(0), []

    def release(self, reply=None):
        self.replies.append(reply or answer())
        self.gate.release()

    def ask(self, *_):
        assert self.gate.acquire(timeout=20)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


class WindowTests(TempFolder):
    def setUp(self):
        super().setUp()
        self.photos = self.dir / "photos"
        self.photos.mkdir()
        for name in ("a.jpg", "b.JPG", "c.jpeg"):
            make_photo(self.photos / name)
        (self.photos / "notes.txt").write_text("x")
        self.ai = SlowAI()
        self.store = Store(self.dir / "settings.json")
        self.questions = []
        self.reply = Button.Yes
        for kind in ("question", "warning", "critical", "information"):
            patcher = mock.patch.object(QMessageBox, kind, side_effect=self.dialog)
            patcher.start()
            self.addCleanup(patcher.stop)
        unexpected = mock.patch.object(QMessageBox, "exec", side_effect=AssertionError("unexpected dialog"))
        unexpected.start()  # a real dialog would wait forever
        self.addCleanup(unexpected.stop)
        self.win = app.Window(self.store, lambda: self.ai)
        self.addCleanup(self.close)  # runs before the fake dialogs are removed

    def dialog(self, _parent, title, text, *_):
        self.questions.append(f"{title}: {text}")
        return self.reply

    def close(self):
        for _ in range(5):
            self.ai.release()
        self.reply = Button.Yes
        self.win.result.dirty = False
        self.win.close()

    def wait(self, condition):
        end = time.time() + 20
        while not condition():
            self.assertLess(time.time(), end, "took too long")
            qt.processEvents()
            time.sleep(0.005)

    def load(self):
        self.win.add_paths([self.photos])
        self.wait(lambda: all(p.image or p.status == app.FAILED for p in self.win.photos.values()))

    def column(self, number):
        return [self.win.table.item(r, number).text() for r in range(self.win.table.rowCount())]

    def finish(self, count=3):
        for _ in range(count):
            self.ai.release()
        self.wait(lambda: self.win.worker is None)

    def test_loads_only_new_jpegs(self):
        self.load()
        self.win.add_paths([self.photos, self.photos / "notes.txt"])
        self.assertEqual(self.column(app.PHOTO), ["a.jpg", "b.JPG", "c.jpeg"])

    def test_tags_all_photos(self):
        self.load()
        self.win.settings.set(Settings("Kenya", "safari", ["Leadership"]))
        self.win.start.click()
        self.assertFalse(self.win.settings.isEnabled())
        self.assertTrue(self.win.result.title.isReadOnly())
        self.finish()
        self.assertEqual(self.column(app.STATUS), ["Saved"] * 3)
        self.assertEqual(self.column(app.COUNT), ["30"] * 3)
        self.assertEqual(self.win.message.text(), "Finished: 3 saved.")
        self.assertIn("leader", self.win.result.keywords.toPlainText())
        self.assertFalse(self.win.result.title.isReadOnly())
        self.assertFalse(self.win.result.dirty)
        for p in self.photos.glob("*.jp*g"):
            self.assertIn("Kenya", metadata.read(p).keywords)
        # A second run skips them
        with mock.patch.object(self.win, "ask_existing", return_value=SKIP):
            self.win.start.click()
        self.wait(lambda: self.win.worker is None)
        self.assertEqual(self.column(app.STATUS), ["Skipped"] * 3)

    def test_stop_and_retry(self):
        self.load()
        self.win.start.click()
        self.ai.release(RuntimeError("no luck"))
        self.wait(lambda: self.column(app.STATUS)[:2] == ["Failed", "Working..."])
        self.win.stop.click()
        self.finish(1)
        self.assertEqual(self.column(app.STATUS), ["Failed", "Saved", "Waiting"])
        self.assertEqual(self.column(app.NOTES)[0], "no luck")
        self.assertEqual(self.win.message.text(), "Stopped: 1 saved, 1 failed, 1 not done.")
        self.win.retry.click()
        self.finish(1)
        self.assertEqual(self.column(app.STATUS), ["Saved", "Saved", "Waiting"])

    def test_bad_key_stops_everything(self):
        self.load()
        self.win.start.click()
        self.ai.release(FatalError("bad key"))
        self.wait(lambda: self.win.worker is None)
        self.assertEqual(self.column(app.STATUS), ["Failed", "Waiting", "Waiting"])
        self.assertEqual(self.questions, ["Tagging stopped: bad key"])

    def test_edit_and_save(self):
        self.load()
        box = self.win.result
        self.assertFalse(box.save.isEnabled())
        box.keywords.setPlainText("lion, Lions, café, big cat")
        box.title.setText("My lion")
        self.assertTrue(box.save.isEnabled())
        box.save.click()
        self.assertEqual(metadata.read(self.photos / "a.jpg"), Metadata("My lion", "", ["lion", "cafe", "big cat"]))
        self.assertFalse(box.save.isEnabled())
        self.assertIn("Fewer than 7", self.column(app.NOTES)[0])
        box.keywords.setPlainText("lion, אריה")
        box.save.click()
        self.assertIn("אריה", self.questions[-1])
        self.assertTrue(box.dirty)

    def test_unsaved_edits(self):
        self.load()
        for reply, row, title in ((Button.Cancel, 0, ""), (Button.Discard, 1, ""), (Button.Save, 1, "New")):
            with self.subTest(reply=reply):
                self.win.result.dirty = False
                self.win.table.selectRow(0)
                self.win.result.title.setText("New")
                self.reply = reply
                self.win.table.selectRow(1)
                self.assertEqual(self.win.table.currentRow(), row)
                self.assertEqual(Path(self.win.shown).name, ["a.jpg", "b.JPG"][row])
                self.assertEqual(metadata.read(self.photos / "a.jpg").title, title)

    def test_edit_a_finished_photo_while_tagging(self):
        self.load()
        self.win.start.click()
        self.ai.release()
        self.wait(lambda: self.column(app.STATUS)[0] == "Saved")
        self.win.result.title.setText("Changed")
        self.ai.release()
        self.wait(lambda: self.column(app.STATUS)[1] == "Saved")
        self.assertEqual(self.win.result.title.text(), "Changed")
        self.finish(1)
        self.assertTrue(self.win.result.dirty)
        self.assertEqual(self.win.result.title.text(), "Changed")

    def start_with_tags(self, choice, tagged=("a.jpg",)):
        """Start while some photos have tags. Returns what the question was about."""
        for name in tagged:
            metadata.write(self.photos / name, Metadata("Lion", "A lion.", ["lion"]))
        self.load()
        with mock.patch.object(self.win, "ask_existing", return_value=choice) as ask:
            self.win.start.click()
        return ask.call_args.args

    def test_asks_about_photos_with_tags(self):
        self.assertEqual(self.start_with_tags(None), (1, 0, 3))
        self.assertIsNone(self.win.worker)  # cancelled
        self.assertEqual(self.column(app.STATUS)[0], "Has tags")

    def test_replace_and_skip(self):
        self.start_with_tags(REPLACE)
        self.finish()
        self.assertEqual(self.column(app.STATUS), ["Saved"] * 3)
        self.assertEqual(metadata.read(self.photos / "a.jpg").title, "Male lion resting in the savanna")
        with mock.patch.object(self.win, "ask_existing", return_value=SKIP):
            self.win.start.click()
        self.wait(lambda: self.win.worker is None)
        self.assertEqual(self.win.message.text(), "Finished: 3 skipped because they already had tags.")

    def test_add_keeps_the_title(self):
        self.start_with_tags(ADD)
        self.finish()
        saved = metadata.read(self.photos / "a.jpg")
        self.assertEqual((saved.title, saved.keywords[0]), ("Lion", "lion"))
        self.assertGreater(len(saved.keywords), 20)

    def test_retry_does_not_ask_again(self):
        self.start_with_tags(REPLACE)
        self.ai.release(RuntimeError("no luck"))
        self.finish(2)
        self.assertEqual(self.column(app.STATUS)[0], "Failed")
        with mock.patch.object(self.win, "ask_existing") as ask:
            self.win.retry.click()
            self.finish(1)
        ask.assert_not_called()
        self.assertEqual(self.column(app.STATUS)[0], "Saved")

    def test_asks_before_photos_are_read(self):
        self.win.add_paths([self.photos])
        with mock.patch.object(self.win, "ask_existing", return_value=None) as ask:
            self.win.start.click()
        self.assertEqual(ask.call_args.args, (0, 3, 3))
        self.assertIsNone(self.win.worker)

    def test_the_question_about_tags(self):
        def press(label):
            def fake(box):
                self.labels = [b.text() for b in box.buttons()]
                next(b for b in box.buttons() if label in b.text()).click()
            return mock.patch.object(QMessageBox, "exec", fake)
        for label, choice in (("Replace", REPLACE), ("Add", ADD), ("Skip", SKIP), ("Cancel", None)):
            with press(label):
                self.assertEqual(self.win.ask_existing(1, 0, 3), choice)
        with press("Replace"):
            self.win.ask_existing(3, 0, 3)
        self.assertNotIn("Skip", self.labels)  # it would leave nothing to do

    def test_damaged_photo_is_reported(self):
        (self.photos / "a.jpg").write_bytes(b"not a photo")
        self.load()
        self.assertEqual(self.column(app.STATUS)[0], "Failed")
        self.win.start.click()
        self.finish(2)
        self.assertEqual(self.column(app.STATUS), ["Failed", "Saved", "Saved"])

    def test_presets_and_last_settings(self):
        panel = self.win.settings
        panel.set(Settings("Kenya", "safari", ["Leadership"], 3, 40, phrases=2, popular="walrus"))
        panel.new_theme.setText("Patience of a hunter")
        panel.add_theme()
        wanted = panel.get()
        with mock.patch.object(app.QInputDialog, "getText", return_value=("Kenya safari", True)):
            panel.save_preset()
        panel.set(Settings())
        self.win.close()
        again = app.Window(Store(self.dir / "settings.json"), lambda: self.ai)
        self.assertEqual(again.settings.get(), Settings())
        again.settings.preset.setCurrentIndex(0)
        again.settings.preset.activated.emit(0)
        self.assertEqual(again.settings.get(), wanted)
        again.settings.delete_preset()
        self.assertEqual(Store(self.dir / "settings.json").presets, {})
        again.close()

    def test_unusable_tags_are_reported_before_the_start(self):
        self.load()
        self.win.settings.set(Settings(location="קניה"))
        self.win.start.click()
        self.assertIsNone(self.win.worker)
        self.assertIn("קניה", self.questions[0])

    def tick(self, row, on):
        self.win.table.item(row, app.PHOTO).setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)

    def test_only_ticked_photos_are_tagged(self):
        self.load()
        self.assertEqual(self.win.all_ticked.checkState(), Qt.CheckState.Checked)
        self.tick(1, False)
        self.assertEqual(self.win.all_ticked.checkState(), Qt.CheckState.PartiallyChecked)
        self.assertIn("2 of 3", self.win.all_ticked.text())
        before = (self.photos / "b.JPG").read_bytes()
        self.win.start.click()
        checkable = Qt.ItemFlag.ItemIsUserCheckable
        self.assertFalse(self.win.table.item(0, app.PHOTO).flags() & checkable)
        self.assertFalse(self.win.all_ticked.isEnabled())
        self.finish(2)
        self.assertEqual(self.column(app.STATUS), ["Saved", "Waiting", "Saved"])
        self.assertEqual(self.win.message.text(), "Finished: 2 saved.")
        self.assertEqual((self.photos / "b.JPG").read_bytes(), before)
        self.assertTrue(self.win.table.item(0, app.PHOTO).flags() & checkable)

    def edit(self, **fields):
        """Press the button, fill in the dialog and accept it."""
        def fill(dialog):
            self.suggested = [dialog.find.itemText(i) for i in range(dialog.find.count())]
            self.apply_text = dialog.apply.text()
            for name, value in fields.items():
                box = getattr(dialog, name)
                box.setEditText(value) if name == "find" else box.setText(value)
            dialog.accept()
            return dialog.result()
        with mock.patch.object(app.TagEditDialog, "exec", fill, create=True):
            self.win.edit_ticked.click()

    def test_edit_tags_on_ticked_photos(self):
        for name in ("a.jpg", "b.JPG", "c.jpeg"):
            metadata.write(self.photos / name, Metadata("In Masai Mara", "x", ["lion", "Masai Mara"]))
        metadata.write(self.photos / "c.jpeg", Metadata("Zebra", "x", ["lion"]))
        self.load()
        self.tick(1, False)
        self.edit(find="Masai Mara", replace_with="Amboseli")
        self.wait(lambda: self.win.worker is None)
        self.assertEqual((self.suggested[0], self.apply_text), ("lion", "Change 2 photos"))
        self.assertEqual(self.column(app.STATUS), ["Saved", "Has tags", "Skipped"])
        self.assertEqual(self.win.message.text(), "Finished: 1 saved, 1 had nothing to change.")
        self.assertEqual(metadata.read(self.photos / "a.jpg").keywords, ["lion", "Amboseli"])
        self.assertEqual(metadata.read(self.photos / "b.JPG").keywords, ["lion", "Masai Mara"])
        self.assertEqual(self.win.result.title.text(), "In Amboseli")

    def test_unusable_edit_changes_nothing(self):
        self.load()
        self.edit(find="lion")
        self.assertIsNone(self.win.worker)
        self.assertIn("both the old and the new", self.questions[0])

    def test_retry_repeats_the_edit_and_not_the_tagging(self):
        self.load()
        with mock.patch.object(app.engine.metadata, "write", side_effect=OSError("locked")):
            self.edit(add="Kenya")
            self.wait(lambda: self.win.worker is None)
        self.assertEqual(self.column(app.STATUS), ["Failed"] * 3)
        self.win.retry.click()
        self.wait(lambda: self.win.worker is None)  # tagging would wait for the AI
        self.assertEqual(self.column(app.STATUS), ["Saved"] * 3)
        self.assertEqual(metadata.read(self.photos / "a.jpg").keywords, ["Kenya"])

    def review_reply(self):
        return {"remove": [{"keyword": "jungle", "reason": "not shown"}], "add": ["cheetah cubs"],
                "title": "Cheetah hunting", "description": "x"}

    def test_review_suggests_and_changes_nothing(self):
        metadata.write(self.photos / "a.jpg", Metadata("Cheeta hunting", "x", ["cheetah", "jungle", "grass"]))
        metadata.write(self.photos / "c.jpeg", Metadata("Lion", "x", ["lion"]))
        self.load()
        before = {p.name: p.read_bytes() for p in self.photos.iterdir()}
        self.win.review_ticked.click()
        self.ai.release(self.review_reply())
        self.ai.release({"remove": [], "add": [], "title": "Lion", "description": "x"})
        self.wait(lambda: self.win.worker is None)
        self.assertEqual({p.name: p.read_bytes() for p in self.photos.iterdir()}, before)
        self.assertEqual(self.column(app.STATUS), ["Reviewed", "Skipped", "Reviewed"])
        self.assertEqual(self.column(app.NOTES), ["1 to remove, 1 to add, text corrected", "No tags to review",
                                                  "Tags look right"])
        self.assertTrue(self.win.message.text().startswith("Finished: 2 reviewed, 1 had no tags to review."))

        self.win.table.selectRow(0)
        box = self.win.result
        self.assertFalse(box.review_box.isHidden())
        self.assertIn("jungle", box.review_text.text())
        box.use_review.click()
        self.assertEqual(box.keywords.toPlainText(), "cheetah, grass, cheetah cubs")
        box.save.click()
        self.assertEqual(metadata.read(self.photos / "a.jpg"),
                         Metadata("Cheetah hunting", "x", ["cheetah", "grass", "cheetah cubs"]))
        self.assertTrue(box.review_box.isHidden())

    def test_review_needs_tagged_photos(self):
        self.load()
        self.win.review_ticked.click()
        self.assertIsNone(self.win.worker)
        self.assertIn("None of the ticked photos has tags", self.questions[0])

    def test_copy_keywords(self):
        self.load()
        self.win.result.keywords.setPlainText("lion,  big cat, ")
        self.win.result.copy.click()
        self.assertEqual(QApplication.clipboard().text(), "lion, big cat")

    def answer_spelling(self, button):
        def click(box):
            self.spelling_question = box.text()
            return next(b for b in box.buttons() if b.text() == button)
        return mock.patch.multiple(QMessageBox, exec=mock.DEFAULT, clickedButton=click)

    def test_spelling_question(self):
        self.load()
        self.win.settings.set(Settings(my_tags="cheeta, safari"))
        with self.answer_spelling("Go back and fix"):
            self.win.start.click()
        self.assertIsNone(self.win.worker)
        self.assertIn("cheeta  (did you mean cheetah?)", self.spelling_question)
        with self.answer_spelling("Keep them"):
            self.win.start.click()
        self.finish()
        self.assertEqual(self.store.known_words, ["cheeta"])
        self.assertEqual(Store(self.dir / "settings.json").known_words, ["cheeta"])
        self.win.result.keywords.setPlainText("cheeta, warlus")
        with self.answer_spelling("Go back and fix"):
            self.win.result.save.click()  # only warlus is asked about
        self.assertNotIn("cheeta ", self.spelling_question)
        self.assertTrue(self.win.result.dirty)

    def enter_key(self, text, answer):
        """Fill in the key dialog; answer is what Google says about the key."""
        def fill(dialog):
            dialog.key.setText(text)
            dialog.accept()
            return dialog.result()
        with mock.patch.object(app.KeyDialog, "exec", fill, create=True), \
                mock.patch.object(providers, "check_key", return_value=answer), \
                mock.patch.object(keystore, "default_path", return_value=self.dir / "settings.json"):
            return self.win.enter_key(), keystore.load()

    def test_gemini_key(self):
        self.assertEqual(self.enter_key(' "good key" ', (True, "")), (True, "goodkey"))
        self.assertEqual(self.enter_key("bad", (False, "not accepted")), (False, "goodkey"))
        self.assertEqual(self.enter_key("", (True, "")), (False, "goodkey"))
        self.reply = Button.No
        self.assertEqual(self.enter_key("offline", (None, "no internet")), (False, "goodkey"))
        self.reply = Button.Yes
        self.assertEqual(self.enter_key("offline", (None, "no internet")), (True, "offline"))

    def test_asks_for_a_key_before_the_first_run(self):
        self.load()
        self.win.make_provider = app.GeminiProvider
        with mock.patch.object(providers, "gemini_key", return_value=""), \
                mock.patch.object(self.win, "enter_key", return_value=False) as ask:
            self.win.start.click()
        ask.assert_called_once()
        self.assertIsNone(self.win.worker)

    def test_tick_and_untick_all(self):
        self.load()
        self.tick(0, False)
        ticks = lambda: [p.ticked for p in self.win.photos.values()]
        self.win.all_ticked.click()  # some ticked: tick the rest
        self.assertEqual((ticks(), self.win.all_ticked.checkState()), ([True] * 3, Qt.CheckState.Checked))
        self.win.all_ticked.click()
        self.assertEqual((ticks(), self.win.all_ticked.checkState()), ([False] * 3, Qt.CheckState.Unchecked))
        self.assertFalse(self.win.start.isEnabled())
        self.win.all_ticked.click()
        self.assertTrue(self.win.start.isEnabled())

    def test_remove_and_clear(self):
        self.load()
        self.win.table.selectRow(0)
        self.win.remove_selected()
        self.assertEqual(self.column(app.PHOTO), ["b.JPG", "c.jpeg"])
        self.assertEqual(Path(self.win.shown).name, "b.JPG")
        self.win.clear.click()
        self.assertEqual((self.win.photos, self.win.shown), ({}, None))
        self.assertFalse(self.win.start.isEnabled())

    def test_closing_while_tagging(self):
        self.load()
        self.win.start.click()
        self.wait(lambda: self.column(app.STATUS)[0] == "Working...")
        self.reply = Button.No
        self.assertFalse(self.win.close())
        self.reply = Button.Yes
        worker = self.win.worker
        self.ai.release()
        self.assertTrue(self.win.close())
        qt.processEvents()  # late signals must not reach the closed window
        self.assertTrue(worker.isFinished())
        self.assertTrue(metadata.read(self.photos / "a.jpg").keywords)
        self.assertFalse(metadata.read(self.photos / "b.JPG").keywords)


if __name__ == "__main__":
    unittest.main()
