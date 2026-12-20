"""Run with: python -m unittest discover tests    (no internet or API key needed)"""
import io
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import pyexiv2  # an independent check; the app does not use it
from lxml import etree
from PIL import Image, ImageCms

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "stock_tagger"))
import engine  # noqa: E402
import keystore  # noqa: E402
import metadata  # noqa: E402
import presets  # noqa: E402
import providers  # noqa: E402
import spelling  # noqa: E402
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


def as_list(value):
    return value if isinstance(value, list) else [value]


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

    def test_popular_words_and_phrases(self):
        got = engine.merge_keywords(["Kenya"], ["leader"], list("abcdefg"), [], 45, ["cheetah cubs"], ["cubs hunting"])
        self.assertEqual([k for k, _ in got],
                         ["a", "b", "c", "d", "e", "Kenya", "cheetah cubs", "leader", "cubs hunting", "f", "g"])
        self.assertEqual((dict(got)["cheetah cubs"], dict(got)["cubs hunting"]), ("popular", "phrase"))
        # Over the limit: AI words go first, then phrases, theme tags and popular words
        args = (["Kenya"], ["leader"], list("abcdefg"), [])
        self.assertEqual(self.names(*args, 9, ["pop"], ["phrase"]),
                         ["a", "b", "c", "d", "e", "Kenya", "pop", "leader", "phrase"])
        self.assertEqual(self.names(*args, 4, ["pop"], ["phrase"]), ["Kenya", "pop", "leader", "phrase"])
        self.assertEqual(self.names(*args, 2, ["pop"], ["phrase"]), ["Kenya", "pop"])
        self.assertEqual(self.names(*args, 1, ["pop"], ["phrase"]), ["Kenya"])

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
        self.assertIn("usual habitat", without)  # only what the photo shows
        self.assertNotIn("popular_keywords", without)
        more = engine.build_prompt(Settings(popular="walrus, king penguin", phrases=3))
        self.assertIn('["walrus", "king penguin"]', more)
        self.assertIn("up to 3 short phrases", more)
        schema = engine.build_schema(Settings(popular="walrus", phrases=0))["properties"]
        self.assertEqual(("popular_keywords" in schema, "search_phrases" in schema), (True, False))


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
        with pyexiv2.ImageData(photo.read_bytes()) as img:
            xmp, iptc = img.read_xmp(), img.read_iptc()
        self.assertEqual(xmp["Xmp.dc.subject"], ["d"])
        self.assertEqual(as_list(iptc["Iptc.Application2.Keywords"]), ["d"])
        self.assertEqual(iptc["Iptc.Application2.ObjectName"], "Two")
        self.assertEqual(iptc["Iptc.Application2.Caption"], "Second")

    def test_reads_tags_from_the_lightroom_plugin(self):
        photo = make_photo(self.dir / "a.jpg")
        providers.tagger.write_metadata_to_jpeg(str(photo), ["lion", "cat"], "A lion.", False)
        self.assertEqual(metadata.read(photo), Metadata("", "A lion.", ["lion", "cat"]))

    def test_old_encoding_is_kept_readable(self):
        photo = make_photo(self.dir / "a.jpg")
        with pyexiv2.ImageData(photo.read_bytes()) as img:
            img.modify_iptc({"Iptc.Application2.Copyright": "José"}, encoding="cp1252")
            photo.write_bytes(img.get_bytes())
        metadata.write(photo, Metadata("T", "D", ["k"]))
        with pyexiv2.ImageData(photo.read_bytes()) as img:
            self.assertEqual(img.read_iptc()["Iptc.Application2.Copyright"], "José")

    def test_long_text_is_cut_between_words(self):
        self.assertEqual(metadata.shorten("aaa bbb ccc", 7), "aaa bbb")
        self.assertEqual(metadata.shorten("aaa bbb ccc", 8), "aaa bbb")
        self.assertLessEqual(len(metadata.shorten("é" * 80, 64).encode()), 64)

    def insert(self, photo, marker, data):
        jpeg = photo.read_bytes()
        photo.write_bytes(jpeg[:2] + metadata._segment(marker, data) + jpeg[2:])

    def test_other_xmp_stays(self):
        photo = make_photo(self.dir / "a.jpg")
        self.insert(photo, 0xE1, metadata.XMP_HEADER + """<?xpacket begin="" id="x"?>
<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
<rdf:Description rdf:about="uuid:1" xmlns:crs="http://ns.adobe.com/camera-raw-settings/1.0/" crs:Exposure2012="+0.35"/>
<rdf:Description rdf:about="uuid:1" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:m="urn:m">
<dc:creator><rdf:Seq><rdf:li>José</rdf:li></rdf:Seq></dc:creator>
<dc:title><rdf:Alt><rdf:li xml:lang="de">Löwe</rdf:li><rdf:li xml:lang="x-default">Old</rdf:li></rdf:Alt></dc:title>
<dc:subject><rdf:Bag><rdf:li>old &amp; tired</rdf:li></rdf:Bag></dc:subject>
<m:Source rdf:parseType="Resource"><dc:title>A source photo</dc:title></m:Source>
</rdf:Description></rdf:RDF></x:xmpmeta><?xpacket end="w"?>""".encode())
        self.assertEqual(metadata.read(photo), Metadata("Old", "", ["old & tired"]))
        metadata.write(photo, Metadata("New <1>", "D", ["a & b"]))
        self.assertEqual(metadata.read(photo), Metadata("New <1>", "D", ["a & b"]))
        text = metadata._blocks(photo.read_bytes())[0].decode("utf-8")
        for kept in ('crs:Exposure2012="+0.35"', "José", "A source photo"):
            self.assertIn(kept, text)
        for gone in (">Old<", "Löwe", "tired"):
            self.assertNotIn(gone, text)

    def test_big_photoshop_blocks_and_their_order(self):
        photo = make_photo(self.dir / "a.jpg")
        big, path = bytes(range(256)) * 400, b"work path"
        block = b"".join(b"8BIM" + n.to_bytes(2, "big") + name + len(d).to_bytes(4, "big") + d + b"\0" * (len(d) % 2)
                         for n, name, d in ((0x040C, b"\0\0", big), (0x0425, b"\0\0", b"x" * 16),
                                            (0x07D0, b"\x04Path\0", path)))
        for i in reversed(range(0, len(block), 60000)):
            self.insert(photo, 0xED, metadata.IPTC_HEADER + block[i:i + 60000])
        metadata.write(photo, Metadata("T", "D", ["k"]))
        resources, names, rest = metadata._resources(metadata._blocks(photo.read_bytes())[1])
        self.assertEqual([n for n, _ in resources], [0x040C, 0x0425, 0x07D0, 0x0404])
        self.assertEqual((resources[0][1], resources[2][1], names[2], rest), (big, path, b"\x04Path\0", b""))
        self.assertEqual(resources[1][1], metadata.hashlib.md5(resources[3][1]).digest())
        with pyexiv2.ImageData(photo.read_bytes()) as img:
            self.assertEqual(as_list(img.read_iptc()["Iptc.Application2.Keywords"]), ["k"])

    def test_damaged_blocks_are_refused(self):
        for marker, data in ((0xE1, metadata.XMP_HEADER + b"<x:xmpmeta"),
                             (0xED, metadata.IPTC_HEADER + b"8BIM\x04\x04\0\0\0\0\0\x06\x1c\x02\x19\0\x09a")):
            photo = make_photo(self.dir / "a.jpg")
            self.insert(photo, marker, data)
            before = photo.read_bytes()
            with self.assertRaisesRegex(ValueError, "damaged"):
                metadata.write(photo, Metadata("T", "D", ["k"]))
            self.assertEqual(photo.read_bytes(), before)

    def test_empty_values_and_control_characters(self):
        photo = make_photo(self.dir / "a.jpg")
        metadata.write(photo, Metadata("T\x00\x0b1", "", []))
        self.assertEqual(metadata.read(photo), Metadata("T 1", "", []))
        with pyexiv2.ImageData(photo.read_bytes()) as img:
            self.assertNotIn("Xmp.dc.subject", img.read_xmp())
        etree.fromstring(metadata._blocks(photo.read_bytes())[0])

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

    def test_phrases_popular_words_and_filler(self):
        photo = make_photo(self.dir / "a.jpg")
        reply = answer(keywords=["cheetah", "photography", "Color Image", "grass"],
                       search_phrases=["horizontal", "cheetah cubs hunting", "mother and cubs", "third phrase"],
                       popular_keywords=["Cheetah Cub", "made up", "walrus"])
        settings = Settings(popular="cheetah cubs, walrus", phrases=2)
        result = engine.process_photo(photo, settings, FakeAI(reply))
        self.assertEqual(result.meta.keywords,
                         ["cheetah", "grass", "cheetah cubs", "walrus", "cheetah cubs hunting", "mother and cubs"])
        self.assertEqual(result.sources["cheetah cubs"], "popular")
        self.assertEqual(result.sources["mother and cubs"], "phrase")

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


class ReviewTests(TempFolder):
    def setUp(self):
        super().setUp()
        self.photo = make_photo(self.dir / "a.jpg")
        metadata.write(self.photo, Metadata("Cheeta hunting", "Cheetah cubs", [
            "cheetah", "jungle", "Cheetah Print", "savanna", "grass", "dawn", "Kenya"]))
        self.reply = {"remove": [{"keyword": "JUNGLE", "reason": "Masai Mara is savanna"},
                                 {"keyword": "cheetah print", "reason": "a pattern"},
                                 {"keyword": "not there", "reason": "?"}],
                      "add": ["cheetah cubs", "Cheetah", "photography", "cub", "cubs"],
                      "title": "Cheetah hunting.", "description": ""}

    def test_suggestions_change_nothing(self):
        before = self.photo.read_bytes()
        ai = FakeAI(self.reply)
        result = engine.review_photo(self.photo, Settings("Masai Mara, Kenya", max_keywords=7), ai)
        self.assertEqual(self.photo.read_bytes(), before)
        self.assertEqual(result.status, "reviewed")
        self.assertEqual(result.meta, metadata.read(self.photo))
        review = result.review
        self.assertEqual(review.remove, [("jungle", "Masai Mara is savanna"), ("Cheetah Print", "a pattern")])
        self.assertEqual((review.add, review.extra), (["cheetah cubs", "cub"], []))
        self.assertEqual(review.proposed, Metadata("Cheetah hunting", "Cheetah cubs", [
            "cheetah", "savanna", "grass", "dawn", "Kenya", "cheetah cubs", "cub"]))
        self.assertEqual(result.warnings, ["2 to remove, 2 to add, text corrected"])
        self.assertIn('"Cheeta hunting"', ai.prompts[0])
        self.assertIn("Masai Mara, Kenya", ai.prompts[0])

    def test_your_own_words_are_never_removed(self):
        self.reply["remove"] += [{"keyword": "Kenya", "reason": "not visible"},
                                 {"keyword": "savanna", "reason": "not visible"}]
        settings = Settings("Masai Mara, Kenya", "safari, savannas", max_keywords=7)
        removed = [k for k, _ in engine.review_photo(self.photo, settings, FakeAI(self.reply)).review.remove]
        self.assertEqual(removed, ["jungle", "Cheetah Print"])

    def test_suggestions_over_the_limit(self):
        review = engine.review_photo(self.photo, Settings(max_keywords=6), FakeAI(self.reply)).review
        self.assertEqual((review.add, review.extra), (["cheetah cubs"], ["cub"]))

    def test_photo_without_tags(self):
        empty = make_photo(self.dir / "b.jpg")
        ai = FakeAI()
        result = engine.review_photo(empty, Settings(), ai)
        self.assertEqual((result.status, result.warnings, ai.prompts), ("skipped", ["No tags to review"], []))


class SpellingTests(unittest.TestCase):
    def test_suspects(self):
        found = spelling.suspects(["cheeta, warlus", "Tsavo, Etosha, cafe, safari, big cat", "lion"],
                                  known=["Warlus"])
        self.assertEqual(found, {"cheeta": "cheetah"})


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
        with mock.patch.object(providers, "gemini_key", return_value="x"), \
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
        with mock.patch.object(providers, "gemini_key", return_value=""), \
                self.assertRaises(providers.FatalError):
            providers.GeminiProvider()


class KeyTests(TempFolder):
    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(keystore, "default_path", return_value=self.dir / "x" / "settings.json")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_save_load_delete(self):
        self.assertEqual(keystore.load(), "")
        keystore.save("AQ.secret")
        self.assertEqual(keystore.load(), "AQ.secret")
        if sys.platform == "win32":
            self.assertNotIn(b"secret", keystore.key_path().read_bytes())
            keystore.key_path().write_bytes(b"from another computer")
            self.assertEqual(keystore.load(), "")
        keystore.delete()
        keystore.delete()
        self.assertFalse(keystore.key_path().exists())

    def test_which_key_is_used(self):
        with mock.patch.object(providers.tagger, "load_api_key", return_value="plugin"):
            self.assertEqual(providers.gemini_key(), "plugin")
            with mock.patch.object(sys, "frozen", True, create=True):
                self.assertEqual(providers.gemini_key(), "")
            keystore.save("mine")
            self.assertEqual(providers.gemini_key(), "mine")
        keystore.delete()
        with mock.patch.object(providers.tagger, "load_api_key", side_effect=RuntimeError("none")):
            self.assertEqual(providers.gemini_key(), "")

    def test_check_key(self):
        errors = providers.tagger.genai_errors

        def error(code):
            return errors.APIError(code, {"error": {"code": code, "status": "X", "message": "m"}}, None)
        for reply, expected in ((None, True), (error(400), False), (error(403), False), (error(404), True),
                                (error(503), None), (OSError("offline"), None)):
            with mock.patch.object(providers.tagger.genai, "Client") as client:
                client.return_value.models.get.side_effect = reply
                self.assertIs(providers.check_key("k")[0], expected)


class EditTests(TempFolder):
    def photo(self, *keywords, title="Elephant in Masai Mara", description="In masai  mara, Kenya."):
        path = make_photo(self.dir / "a.jpg")
        metadata.write(path, metadata.Metadata(title, description, list(keywords)))
        return path

    def test_replace_keeps_the_place_and_everything_else(self):
        path = self.photo("elephant", "Masai Mara", "Kenya", "big tusks")
        picture = metadata.picture_data(path.read_bytes())
        result = engine.edit_photo(path, engine.TagEdit("masai mara", "Amboseli"), {"elephant": engine.AI})
        self.assertEqual(result.status, "saved")
        self.assertEqual(result.meta, metadata.Metadata(
            "Elephant in Amboseli", "In Amboseli, Kenya.", ["elephant", "Amboseli", "Kenya", "big tusks"]))
        self.assertEqual(metadata.read(path), result.meta)
        self.assertEqual(metadata.picture_data(path.read_bytes()), picture)
        self.assertEqual((result.sources["elephant"], result.sources["Amboseli"], result.sources["Kenya"]),
                         (engine.AI, engine.MINE, engine.EXISTING))

    def test_text_stays_when_not_wanted(self):
        path = self.photo("Masai Mara")
        result = engine.edit_photo(path, engine.TagEdit("Masai Mara", "Amboseli", in_text=False), {})
        self.assertEqual((result.meta.title, result.meta.keywords), ("Elephant in Masai Mara", ["Amboseli"]))

    def test_only_whole_words_in_text(self):
        path = self.photo("lion", title="Lion and lioness", description="")
        result = engine.edit_photo(path, engine.TagEdit("lion", r"big \1 cat"), {})
        self.assertEqual(result.meta.title, r"big \1 cat and lioness")

    def test_add_and_remove(self):
        words = ["a1", "b1", "c1", "d1", "e1", "f1", "lions"]
        edit = engine.TagEdit(add="Kenya, lion, safari", remove="F1, missing")
        self.assertEqual([k for k, _ in engine.edit_keywords(words, edit)],
                         ["a1", "b1", "c1", "d1", "e1", "Kenya", "safari", "lions"])

    def test_remove_works_for_other_alphabets(self):
        self.assertEqual(engine.edit_keywords(["אריה", "lion"], engine.TagEdit(remove="אריה")), [("lion", False)])

    def test_nothing_to_change_leaves_the_file_alone(self):
        path = self.photo("elephant")
        before = path.read_bytes()
        self.assertEqual(engine.edit_photo(path, engine.TagEdit("zebra", "horse"), {}).status, "skipped")
        self.assertEqual(path.read_bytes(), before)

    def test_no_tag_is_dropped_over_the_limit(self):
        path = self.photo(*[f"word{i}x" for i in range(49)])
        result = engine.edit_photo(path, engine.TagEdit(add="Kenya"), {})
        self.assertEqual(len(result.meta.keywords), 50)
        self.assertIn("More than 49", result.warnings[0])

    def test_unusable_edits(self):
        for edit in (engine.TagEdit(), engine.TagEdit(find="a"), engine.TagEdit(replace_with="a"),
                     engine.TagEdit("a, b", "c"), engine.TagEdit(add="אריה"), engine.TagEdit(add=" , ")):
            self.assertTrue(edit.problem(), edit)
        for edit in (engine.TagEdit("a", "b, c"), engine.TagEdit(add="a"), engine.TagEdit(remove="אריה")):
            self.assertEqual(edit.problem(), "")


class PresetTests(TempFolder):
    def test_survives_restart(self):
        path = self.dir / "sub" / "settings.json"
        store = presets.Store(path)
        store.presets["ספארי קניה"] = Settings("Kenya", "safari", ["Leadership"], 3, 40, ADD)
        store.last = Settings(location="Kenya")
        store.custom_themes = ["Patience"]
        store.known_words = ["tsavo"]
        store.save()
        again = presets.Store(path)
        self.assertEqual((again.presets, again.last, again.custom_themes, again.known_words),
                         (store.presets, store.last, store.custom_themes, ["tsavo"]))

    def test_damaged_or_old_file(self):
        path = self.dir / "settings.json"
        path.write_text('{"last": {"location": "Kenya", "max_keywords": "many", "unknown": 1}}')
        self.assertEqual(presets.Store(path).last, Settings(location="Kenya"))
        path.write_text("{broken")
        self.assertEqual(presets.Store(path).presets, {})
        self.assertTrue((self.dir / "settings.damaged.json").exists())


if __name__ == "__main__":
    unittest.main()
