"""Run with: python -m unittest discover tests    (no internet or API key needed)"""
import io
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image, ImageCms

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "stock_tagger"))
import engine  # noqa: E402
import metadata  # noqa: E402
import presets  # noqa: E402
import providers  # noqa: E402
from engine import ADD, REPLACE, SKIP, Settings  # noqa: E402
from metadata import Metadata  # noqa: E402


def make_photo(path, size=(320, 200), orientation=None):
    exif = Image.Exif()
    exif[0x8298] = "Shlomi"  # copyright
    exif.get_ifd(0x8769)[36867] = "2026:12:09 05:30:41"
    if orientation:
        exif[0x0112] = orientation
    icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    Image.effect_noise(size, 60).convert("RGB").save(path, "JPEG", quality=92, exif=exif, icc_profile=icc)
    return Path(path)


def answer(**changes):
    base = {"title": "Male lion resting in the savanna.", "description": "A male lion rests.",
            "keywords": [f"word{c}" for c in "abcdefghijklmnopqrstuvwxyz"],
            "theme_keywords": [{"theme": "Leadership", "keywords": ["leader", "authority"]}],
            "shows_brand_or_logo": False, "shows_recognizable_person": False}
    return {**base, **changes}


class FakeAI:
    def __init__(self, *replies):
        self.replies, self.prompts, self.sizes = list(replies), [], []

    def ask(self, preview, prompt, schema):
        self.prompts.append(prompt)
        with Image.open(preview) as img:
            self.sizes.append(img.size)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


class TempFolder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)


class KeywordTests(unittest.TestCase):
    def names(self, *args):
        return [k for k, _ in engine.merge_keywords(*args)]

    def test_order(self):
        got = engine.merge_keywords(["Kenya"], ["leader"], list("abcdefg"), [], 45)
        self.assertEqual([k for k, _ in got], ["a", "b", "c", "d", "e", "Kenya", "leader", "f", "g"])
        self.assertEqual(dict(got)["Kenya"], "mine")
        self.assertEqual(dict(got)["leader"], "theme")

    def test_repeats_and_plurals(self):
        self.assertEqual(self.names(["Lion"], [], ["lions", "lion", "grass", "bodies", "body"], [], 45),
                         ["Lion", "grass", "bodies"])

    def test_limit_drops_ai_words_only(self):
        ai = [f"ai{c}" for c in "abcdefghijklmnopqrstuvwxyz"]
        got = self.names(["Kenya", "Africa"], ["leader"], ai, [], 10)
        self.assertEqual(got, ai[:5] + ["Kenya", "Africa", "leader"] + ai[5:7])
        self.assertEqual(self.names(["one", "two"], ["leader"], ai, [], 2), ["one", "two"])

    def test_existing_tags_lead_when_adding(self):
        old = [f"old{c}" for c in "abcdefgh"]
        got = self.names(["Kenya"], ["leader"], ["new"], old, 45)
        self.assertEqual(got, old[:5] + ["Kenya", "leader"] + old[5:] + ["new"])

    def test_clean(self):
        self.assertEqual(engine.clean_keyword(" Café (São Tomé)! "), "Cafe Sao Tome")
        self.assertEqual(engine.clean_keyword("Grevy’s zebra"), "Grevy's zebra")
        self.assertEqual(engine.clean_keyword("close-up"), "close-up")
        self.assertEqual(engine.split_tags("Masai Mara, Kenya,, קניה"), (["Masai Mara", "Kenya"], ["קניה"]))

    def test_prompt(self):
        with_place = engine.build_prompt(Settings(location="Masai Mara, Kenya", themes=["Leadership"]))
        self.assertIn("Masai Mara, Kenya", with_place)
        self.assertIn("Leadership", with_place)
        without = engine.build_prompt(Settings())
        self.assertIn("location is unknown", without)
        self.assertNotIn("theme_keywords", without)
        self.assertNotIn("theme_keywords", engine.build_schema(Settings())["properties"])


class MetadataTests(TempFolder):
    def test_round_trip_keeps_everything_else(self):
        folder = self.dir / "תמונות קניה"
        folder.mkdir()
        photo = make_photo(folder / "אריה.jpg")
        before = photo.read_bytes()
        meta = Metadata("Lion “king”", "A lion, resting – café.", ["lion", "Masai Mara", "big cat"])
        self.assertEqual(metadata.write(photo, meta), meta)
        self.assertEqual(metadata.read(photo), meta)
        after = photo.read_bytes()
        self.assertEqual(metadata.picture_data(before), metadata.picture_data(after))
        with Image.open(io.BytesIO(before)) as a, Image.open(io.BytesIO(after)) as b:
            self.assertEqual(a.tobytes(), b.tobytes())
            self.assertEqual(a.info["icc_profile"], b.info["icc_profile"])
            self.assertEqual(b.getexif()[0x8298], "Shlomi")
            self.assertEqual(b.getexif().get_ifd(0x8769)[36867], "2026:12:09 05:30:41")
        self.assertEqual([p.name for p in folder.iterdir()], ["אריה.jpg"])

    def test_both_blocks_are_written_and_replaced(self):
        photo = make_photo(self.dir / "a.jpg")
        metadata.write(photo, Metadata("One", "First", ["a", "b", "c"]))
        metadata.write(photo, Metadata("Two", "Second", ["d"]))
        with metadata.pyexiv2.ImageData(photo.read_bytes()) as img:
            xmp, iptc = img.read_xmp(), img.read_iptc()
        self.assertEqual(xmp["Xmp.dc.subject"], ["d"])
        self.assertEqual(metadata._as_list(iptc["Iptc.Application2.Keywords"]), ["d"])
        self.assertEqual(iptc["Iptc.Application2.ObjectName"], "Two")
        self.assertEqual(iptc["Iptc.Application2.Caption"], "Second")

    def test_reads_tags_from_the_lightroom_plugin(self):
        photo = make_photo(self.dir / "a.jpg")
        providers.tagger.write_metadata_to_jpeg(str(photo), ["lion", "cat"], "A lion.", False)
        self.assertEqual(metadata.read(photo), Metadata("", "A lion.", ["lion", "cat"]))

    def test_old_encoding_is_kept_readable(self):
        photo = make_photo(self.dir / "a.jpg")
        with metadata.pyexiv2.ImageData(photo.read_bytes()) as img:
            img.modify_iptc({"Iptc.Application2.Copyright": "José"}, encoding="cp1252")
            photo.write_bytes(img.get_bytes())
        metadata.write(photo, Metadata("T", "D", ["k"]))
        with metadata.pyexiv2.ImageData(photo.read_bytes()) as img:
            self.assertEqual(img.read_iptc()["Iptc.Application2.Copyright"], "José")

    def test_long_text_is_cut_between_words(self):
        self.assertEqual(metadata.shorten("aaa bbb ccc", 7), "aaa bbb")
        self.assertEqual(metadata.shorten("aaa bbb ccc", 8), "aaa bbb")
        self.assertLessEqual(len(metadata.shorten("é" * 80, 64).encode()), 64)

    def test_failed_save_leaves_the_original(self):
        photo = make_photo(self.dir / "a.jpg")
        before = photo.read_bytes()
        for target in ("metadata.os.replace", "metadata.os.fsync"):
            with mock.patch(target, side_effect=OSError("disk problem")), self.assertRaises(OSError):
                metadata.write(photo, Metadata("T", "D", ["k"]))
            self.assertEqual(photo.read_bytes(), before)
            self.assertEqual([p.name for p in self.dir.iterdir()], ["a.jpg"])


class ProcessTests(TempFolder):
    def test_saves_tags(self):
        photo = make_photo(self.dir / "a.jpg")
        ai = FakeAI(answer(shows_brand_or_logo=True))
        result = engine.process_photo(photo, Settings("Masai Mara, Kenya", "safari", ["Leadership", "Family"]), ai)
        saved = metadata.read(photo)
        self.assertEqual(saved, result.meta)
        self.assertEqual(saved.title, "Male lion resting in the savanna")
        self.assertEqual(saved.keywords[5:10], ["Masai Mara", "Kenya", "safari", "leader", "authority"])
        self.assertEqual(result.sources["leader"], "theme")
        self.assertEqual(result.warnings, ["Brand or logo visible", "No fit: Family"])

    def test_location_words_and_doubts(self):
        photo = make_photo(self.dir / "a.jpg")
        ai = FakeAI(answer(keywords=["lion", "masai", "Mara", "mara river", "kenya"], landmark="Mount Kilimanjaro"))
        result = engine.process_photo(photo, Settings("Masai Mara, Kenya"), ai)
        self.assertEqual(result.meta.keywords, ["lion", "mara river", "Masai Mara", "Kenya"])
        self.assertIn("Check the location (shows Mount Kilimanjaro)", result.warnings)
        photo = make_photo(self.dir / "b.jpg")
        result = engine.process_photo(photo, Settings("Mara River, Kenya"), FakeAI(answer(landmark="Mara River")))
        self.assertEqual(result.warnings, [])

    def test_skip_add_replace(self):
        photo = make_photo(self.dir / "a.jpg")
        metadata.write(photo, Metadata("Old title", "", ["old"]))
        ai = FakeAI()
        self.assertEqual(engine.process_photo(photo, Settings(existing=SKIP), ai).status, "skipped")
        self.assertEqual(ai.prompts, [])
        added = engine.process_photo(photo, Settings(existing=ADD), FakeAI(answer(keywords=["new"]))).meta
        self.assertEqual(added, Metadata("Old title", "A male lion rests.", ["old", "new"]))
        replaced = engine.process_photo(photo, Settings(existing=REPLACE), FakeAI(answer(keywords=["new"])))
        self.assertEqual(replaced.meta.keywords, ["new"])
        self.assertIn("Fewer than 7 keywords", replaced.warnings)

    def test_rate_limit_waits_and_retries_once(self):
        photo = make_photo(self.dir / "a.jpg")
        stop = mock.Mock(wait=mock.Mock(return_value=False))
        ai = FakeAI(providers.RateLimited("slow down"), answer())
        self.assertEqual(engine.process_photo(photo, Settings(), ai, stop).status, "saved")
        stop.wait.assert_called_once_with(60)

    def test_stop_during_the_wait(self):
        photo = make_photo(self.dir / "a.jpg")
        before = photo.read_bytes()
        stop = threading.Event()
        stop.set()
        with self.assertRaises(providers.RateLimited):
            engine.process_photo(photo, Settings(), FakeAI(providers.RateLimited("x")), stop)
        self.assertEqual(photo.read_bytes(), before)

    def test_bad_answers_leave_the_photo_alone(self):
        photo = make_photo(self.dir / "a.jpg")
        before = photo.read_bytes()
        for bad in (answer(keywords=[]), {}, answer(keywords="lion")):
            with self.assertRaises(RuntimeError):
                engine.process_photo(photo, Settings(), FakeAI(bad))
        self.assertEqual(photo.read_bytes(), before)

    def test_preview_is_small_and_upright(self):
        photo = make_photo(self.dir / "a.jpg", (3000, 2000), orientation=6)
        ai = FakeAI(answer())
        engine.process_photo(photo, Settings(), ai)
        width, height = ai.sizes[0]
        self.assertEqual(height, 1024)
        self.assertAlmostEqual(width, 683, delta=1)


class ProviderTests(TempFolder):
    def ask(self, *replies):
        tagger, replies = providers.tagger, list(replies)

        def generate(**_):
            reply = replies.pop(0)
            if isinstance(reply, Exception):
                raise reply
            return mock.Mock(text=reply)

        client = mock.Mock()
        client.models.generate_content.side_effect = generate
        photo = make_photo(self.dir / "a.jpg")
        with mock.patch.object(tagger, "load_api_key", return_value="x"), \
                mock.patch.object(tagger, "make_client", return_value=client):
            return providers.GeminiProvider().ask(photo, "prompt", {})

    def error(self, code, message):
        errors = providers.tagger.genai_errors
        kind = errors.ServerError if code >= 500 else errors.ClientError
        return kind(code, {"error": {"code": code, "status": "X", "message": message}}, None)

    def test_next_model_answers(self):
        self.assertEqual(self.ask(self.error(503, "busy"), '[{"a": 1}]'), {"a": 1})

    def test_errors(self):
        with self.assertRaises(providers.FatalError):
            self.ask(self.error(400, "API key not valid"))
        with self.assertRaises(providers.RateLimited):
            self.ask(*[self.error(429, "quota")] * 4)
        with self.assertRaises(RuntimeError) as caught:
            self.ask(*[self.error(503, "busy")] * 4)
        self.assertNotIsInstance(caught.exception, (providers.FatalError, providers.RateLimited))

    def test_missing_key(self):
        with mock.patch.object(providers.tagger, "load_api_key", side_effect=RuntimeError("no key")), \
                self.assertRaises(providers.FatalError):
            providers.GeminiProvider()


class PresetTests(TempFolder):
    def test_survives_restart(self):
        path = self.dir / "sub" / "settings.json"
        store = presets.Store(path)
        store.presets["ספארי קניה"] = Settings("Kenya", "safari", ["Leadership"], 3, 40, ADD)
        store.last = Settings(location="Kenya")
        store.custom_themes = ["Patience"]
        store.save()
        again = presets.Store(path)
        self.assertEqual((again.presets, again.last, again.custom_themes),
                         (store.presets, store.last, store.custom_themes))

    def test_damaged_or_old_file(self):
        path = self.dir / "settings.json"
        path.write_text('{"last": {"location": "Kenya", "max_keywords": "many", "unknown": 1}}')
        self.assertEqual(presets.Store(path).last, Settings(location="Kenya"))
        path.write_text("{broken")
        self.assertEqual(presets.Store(path).presets, {})
        self.assertTrue((self.dir / "settings.damaged.json").exists())


if __name__ == "__main__":
    unittest.main()
