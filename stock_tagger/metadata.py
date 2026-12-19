"""Read and write the title, description and keywords inside a JPEG.

Both metadata blocks are written: IPTC (older) and XMP (newer), because programs
and stock sites differ in which one they read. Only those two blocks change. The
picture and everything else in the file are copied byte for byte.
"""
import hashlib
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from lxml import etree

XMP_HEADER = b"http://ns.adobe.com/xap/1.0/\0"
IPTC_HEADER = b"Photoshop 3.0\0"
EXIF_HEADER = b"Exif\0"
MAX_SEGMENT = 65533  # a JPEG segment cannot be bigger

# IPTC fields, as (record, number)
IPTC_CHARSET, IPTC_VERSION = (1, 90), (2, 0)
IPTC_TITLE, IPTC_KEYWORDS, IPTC_CAPTION = (2, 5), (2, 25), (2, 120)
UTF8_MARK = b"\x1b%G"
IPTC_BLOCK, IPTC_DIGEST = 0x0404, 0x0425  # where Photoshop keeps the fields and their checksum

RDF = "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}"
DC = "{http://purl.org/dc/elements/1.1/}"
LANG = "{http://www.w3.org/XML/1998/namespace}lang"
# Control characters that XML does not allow
CONTROL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff\ufffe\uffff]")

# Limits set by the IPTC standard, in bytes
MAX_TITLE = 64
MAX_KEYWORD = 64
MAX_DESCRIPTION = 2000


@dataclass
class Metadata:
    title: str = ""
    description: str = ""
    keywords: list = field(default_factory=list)


def read(path):
    return _read(Path(path).read_bytes())


def write(path, meta):
    """Save title, description and keywords. The photo is replaced only after the
    new copy has been checked, so a failure leaves the original as it was."""
    path = Path(path)
    original = path.read_bytes()
    wanted = Metadata(
        shorten(meta.title, MAX_TITLE),
        shorten(meta.description, MAX_DESCRIPTION),
        [shorten(k, MAX_KEYWORD) for k in meta.keywords],
    )

    updated = _updated(original, wanted)

    tmp = path.with_name(f"{path.name}.tagging.tmp")
    try:
        with open(tmp, "wb") as f:
            f.write(updated)
            f.flush()
            os.fsync(f.fileno())
        saved = tmp.read_bytes()
        if picture_data(saved) != picture_data(original):
            raise RuntimeError("The picture data changed while saving. The photo was left as it was.")
        if _read(saved) != wanted:
            raise RuntimeError("The tags could not be read back. The photo was left as it was.")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    return wanted


def shorten(text, max_bytes):
    """Cut at a word boundary so that the text fits in max_bytes of UTF-8."""
    text = " ".join(CONTROL.sub(" ", str(text or "")).split())
    if len(text.encode("utf-8")) <= max_bytes:
        return text
    cut = text.encode("utf-8")[:max_bytes + 1].decode("utf-8", "ignore")
    words = cut.rsplit(" ", 1)[0] if " " in cut else cut
    while len(words.encode("utf-8")) > max_bytes:
        words = words[:-1]
    return words.rstrip(" ,;:-")


# ---------------------------------------------------------------- the JPEG file

def picture_data(jpeg):
    """Everything from the first scan on: the compressed picture without metadata."""
    return _split(jpeg)[1]


def _split(jpeg):
    """Returns ([(marker, data, the whole segment)], everything from the first scan on)."""
    if jpeg[:2] != b"\xff\xd8":
        raise ValueError("This is not a JPEG file.")
    segments, pos = [], 2
    while pos + 4 <= len(jpeg) and jpeg[pos] == 0xFF:
        marker = jpeg[pos + 1]
        if marker == 0xFF:  # padding
            pos += 1
            continue
        if marker == 0xDA:
            return segments, jpeg[pos:]
        end = pos + 2 + int.from_bytes(jpeg[pos + 2:pos + 4], "big")
        segments.append((marker, jpeg[pos + 4:end], jpeg[pos:end]))
        pos = end
    raise ValueError("This JPEG file is damaged.")


def _segment(marker, data):
    if len(data) > MAX_SEGMENT:
        raise ValueError("This photo has too much metadata to add tags.")
    return bytes([0xFF, marker]) + (len(data) + 2).to_bytes(2, "big") + data


def _is_xmp(marker, data):
    return marker == 0xE1 and data.startswith(XMP_HEADER)


def _is_iptc(marker, data):
    return marker == 0xED and data.startswith(IPTC_HEADER)


def _blocks(jpeg):
    """Returns (XMP bytes, Photoshop bytes); either can be empty."""
    segments, _ = _split(jpeg)
    xmp = next((d[len(XMP_HEADER):] for m, d, _ in segments if _is_xmp(m, d)), b"")
    # A big Photoshop block continues in the next segment
    photoshop = b"".join(d[len(IPTC_HEADER):] for m, d, _ in segments if _is_iptc(m, d))
    return xmp, photoshop


def _updated(jpeg, meta):
    """The same JPEG with new tags."""
    segments, picture = _split(jpeg)
    xmp, photoshop = _blocks(jpeg)
    new_xmp = [_segment(0xE1, XMP_HEADER + _write_xmp(xmp, meta))]
    photoshop, room = _write_photoshop(photoshop, meta), MAX_SEGMENT - len(IPTC_HEADER)
    new_iptc = [_segment(0xED, IPTC_HEADER + photoshop[i:i + room])
                for i in range(0, len(photoshop), room)]

    out, start = [], 0  # start: where a block goes that the photo does not have yet
    for marker, data, whole in segments:
        if _is_xmp(marker, data):
            out += new_xmp
            new_xmp = []
        elif _is_iptc(marker, data):
            out += new_iptc
            new_iptc = []
            continue
        else:
            out.append(whole)
        if marker == 0xE0 or _is_xmp(marker, data) or marker == 0xE1 and data.startswith(EXIF_HEADER):
            start = len(out)
    out[start:start] = new_xmp + new_iptc
    return b"\xff\xd8" + b"".join(out) + picture


def _read(jpeg):
    xmp, photoshop = _blocks(jpeg)
    root = _parse_xmp(xmp)
    iptc = _parse_iptc(dict(_resources(photoshop)[0]).get(IPTC_BLOCK, b""))

    def iptc_texts(wanted):
        return [_decode(data) for number, data in iptc if number == wanted]

    keywords, seen = [], set()
    for word in _xmp_texts(root, "subject") + iptc_texts(IPTC_KEYWORDS):
        word = word.strip()
        if word and word.lower() not in seen:
            seen.add(word.lower())
            keywords.append(word)
    return Metadata(
        next(filter(None, _xmp_texts(root, "title") + iptc_texts(IPTC_TITLE)), ""),
        next(filter(None, _xmp_texts(root, "description") + iptc_texts(IPTC_CAPTION)), ""),
        keywords,
    )


# ---------------------------------------------------------------- XMP

def _parse_xmp(xmp):
    """Returns the rdf:RDF element, or None if there is no XMP."""
    xmp = xmp.strip(b"\0 \r\n\t")
    if not xmp:
        return None
    try:
        root = etree.fromstring(xmp, etree.XMLParser(resolve_entities=False, no_network=True))
    except etree.XMLSyntaxError as e:
        raise ValueError(f"The XMP metadata in this photo is damaged: {e}") from None
    return root if root.tag == RDF + "RDF" else root.find(RDF + "RDF")


def _xmp_texts(rdf, name):
    """All values of a dc: field; the default language comes first."""
    texts = []
    for about in rdf.findall(RDF + "Description") if rdf is not None else []:
        if about.get(DC + name):
            texts.append(about.get(DC + name))
        for found in about.findall(DC + name):
            items = sorted(found.iter(RDF + "li"), key=lambda li: li.get(LANG) != "x-default") \
                if name != "subject" else list(found.iter(RDF + "li"))
            texts += [li.text or "" for li in items] or [(found.text or "").strip()]
    return texts


def _write_xmp(xmp, meta):
    rdf = _parse_xmp(xmp)
    if rdf is None:
        top = etree.Element("{adobe:ns:meta/}xmpmeta", nsmap={"x": "adobe:ns:meta/"})
        rdf = etree.SubElement(top, RDF + "RDF", nsmap={"rdf": RDF[1:-1]})
    home = None
    for about in rdf.findall(RDF + "Description"):
        for name in ("title", "description", "subject"):
            about.attrib.pop(DC + name, None)
            for found in about.findall(DC + name):
                home = about if home is None else home
                about.remove(found)
        if home is None and "dc" in about.nsmap:
            home = about
    if home is None:
        home = etree.SubElement(rdf, RDF + "Description", {RDF + "about": _about(rdf)}, nsmap={"dc": DC[1:-1]})

    def add(name, kind, texts, **attributes):
        if any(texts):
            group = etree.SubElement(etree.SubElement(home, DC + name, nsmap={"dc": DC[1:-1]}), RDF + kind)
            for text in texts:
                etree.SubElement(group, RDF + "li", attributes.get("lang") or {}).text = text

    default = {LANG: "x-default"}
    add("title", "Alt", [meta.title], lang=default)
    add("description", "Alt", [meta.description], lang=default)
    add("subject", "Bag", meta.keywords)
    return (b'<?xpacket begin="\xef\xbb\xbf" id="W5M0MpCehiHzreSzNTczkc9d"?>\n'
            + etree.tostring(rdf.getroottree().getroot(), encoding="UTF-8", xml_declaration=False)
            + b'\n<?xpacket end="w"?>')


def _about(rdf):
    """All descriptions in one XMP block must name the same subject."""
    first = rdf.find(RDF + "Description")
    return first.get(RDF + "about", "") if first is not None else ""


# ---------------------------------------------------------------- IPTC

def _resources(block):
    """Split Photoshop's block. Returns ([(id, data)], [raw name], unreadable rest)."""
    found, names, pos = [], [], 0
    while block[pos:pos + 4] == b"8BIM":
        name_end = pos + 7 + block[pos + 6] if pos + 6 < len(block) else len(block)
        name_end += (name_end - pos) % 2
        size_end = name_end + 4
        size = int.from_bytes(block[name_end:size_end], "big")
        if size_end > len(block) or size_end + size > len(block):
            break
        found.append((int.from_bytes(block[pos + 4:pos + 6], "big"), block[size_end:size_end + size]))
        names.append(block[pos + 6:name_end])
        pos = size_end + size + size % 2
    return found, names, block[pos:]


def _write_photoshop(block, meta):
    resources, names, rest = _resources(block)
    iptc = _write_iptc(dict(resources).get(IPTC_BLOCK, b""), meta)
    # The checksum tells Adobe programs that IPTC and XMP were saved together
    new = {IPTC_BLOCK: iptc, IPTC_DIGEST: hashlib.md5(iptc).digest()}
    out = b""
    for (number, data), name in zip(resources + [(n, None) for n in new], names + [b"\0\0"] * len(new)):
        if number in new or data is None:
            data = new.pop(number, None)
            if data is None:  # already written
                continue
        out += (b"8BIM" + number.to_bytes(2, "big") + name + len(data).to_bytes(4, "big")
                + data + b"\0" * (len(data) % 2))
    return out + rest


def _parse_iptc(data):
    """Returns [((record, number), bytes)]."""
    fields, pos = [], 0
    while pos + 5 <= len(data) and data[pos] == 0x1C:
        number, size = (data[pos + 1], data[pos + 2]), int.from_bytes(data[pos + 3:pos + 5], "big")
        pos += 5
        if size & 0x8000:  # a long field: the size of the size comes first
            length = size & 0x7FFF
            size = int.from_bytes(data[pos:pos + length], "big")
            pos += length
        if pos + size > len(data):
            raise ValueError("The IPTC metadata in this photo is damaged.")
        fields.append((number, data[pos:pos + size]))
        pos += size
    return fields


def _write_iptc(data, meta):
    ours = (IPTC_CHARSET, IPTC_TITLE, IPTC_CAPTION, IPTC_KEYWORDS)
    fields = [(n, _as_utf8(n, d)) for n, d in _parse_iptc(data) if n not in ours]
    if not any(n == IPTC_VERSION for n, _ in fields):
        fields.append((IPTC_VERSION, b"\0\4"))
    fields.append((IPTC_CHARSET, UTF8_MARK))
    fields += [(n, text.encode("utf-8")) for n, text in (
        (IPTC_TITLE, meta.title), (IPTC_CAPTION, meta.description)) if text]
    fields += [(IPTC_KEYWORDS, k.encode("utf-8")) for k in meta.keywords]
    out = b""
    for number, value in sorted(fields, key=lambda f: f[0]):  # keeps the order of repeated fields
        size = len(value).to_bytes(2, "big") if len(value) < 0x8000 else b"\x80\4" + len(value).to_bytes(4, "big")
        out += bytes([0x1C, *number]) + size + value
    return out


def _as_utf8(number, data):
    """Old Windows-encoded text (a copyright name, for example) has to be rewritten,
    because the whole block is marked as UTF-8 when we save."""
    record, field_number = number
    is_text = record == 2 and 3 <= field_number < 200 and field_number != 125
    return _decode(data).encode("utf-8") if is_text else data


def _decode(data):
    try:
        return data.decode("utf-8").rstrip("\0")
    except UnicodeDecodeError:
        return data.decode("cp1252", "replace").rstrip("\0")
