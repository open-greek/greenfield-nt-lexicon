#!/usr/bin/env python3
"""Build device dictionaries from Project Gutenberg ebook 40935."""

from __future__ import annotations

import argparse
import hashlib
import html
import json
from dataclasses import asdict, dataclass
from pathlib import Path
import re
import shutil
import subprocess
import sys
import unicodedata
import urllib.request
import zipfile

from lxml import html as lxml_html


ROOT = Path(__file__).resolve().parents[1]
SOURCE_URL = "https://www.gutenberg.org/files/40935/40935-h/40935-h.htm"
SOURCE_SHA256 = "305fc69ddc7d8c58b255c8637f8e7ab75a95bead886841c462743566415946c2"
COVER_URL = "https://www.gutenberg.org/cache/epub/40935/pg40935.cover.medium.jpg"
COVER_SHA256 = "289d9fa7a33a7e7a7deeb351db31e62acfb6630410aa00c71ede96562ec7f844"
EXPECTED_SOURCE_ENTRIES = 5_348

GREEK_HEADWORD_RE = re.compile(
    r"[\u0370-\u03ff\u1f00-\u1fff\u0300-\u036f\u0374-\u0375-]+"
)
QUANTITY_MARKS = {"\u0304", "\u0306"}
HEADWORD_CORRECTIONS = {
    "Nεομηνία": "Νεομηνία",  # Latin N in the Gutenberg transcription.
    "Ἐπιπoθία": "Ἐπιποθία",  # Latin o in the Gutenberg transcription.
}


@dataclass(frozen=True)
class SourceEntry:
    headword: str
    lookup: str
    heading: str
    definitions: list[str]
    section: str
    source_ordinal: int


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def download_verified(url: str, destination: Path, expected_sha256: str) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() and sha256(destination) == expected_sha256:
        return
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    request = urllib.request.Request(url, headers={"User-Agent": "open-greek-greenfield-builder/1.0"})
    with urllib.request.urlopen(request) as response, temporary.open("wb") as output:
        shutil.copyfileobj(response, output)
    actual = sha256(temporary)
    if actual != expected_sha256:
        temporary.unlink(missing_ok=True)
        raise RuntimeError(f"checksum mismatch for {url}: expected {expected_sha256}, got {actual}")
    temporary.replace(destination)


def normalize_space(value: str) -> str:
    return unicodedata.normalize("NFC", " ".join(value.split()))


def extract_headword(heading: str) -> str:
    candidate = heading.split(",", 1)[0].split(" (", 1)[0]
    for wrong, corrected in HEADWORD_CORRECTIONS.items():
        if candidate.startswith(wrong):
            candidate = corrected + candidate[len(wrong) :]
            break
    match = GREEK_HEADWORD_RE.search(candidate)
    if not match:
        raise ValueError(f"no Greek headword in source heading: {heading!r}")
    return match.group(0)


def lookup_key(headword: str) -> str:
    decomposed = unicodedata.normalize("NFD", headword.lower())
    return unicodedata.normalize("NFC", "".join(ch for ch in decomposed if ch not in QUANTITY_MARKS))


def parse_entries(source: Path) -> list[SourceEntry]:
    document = lxml_html.parse(str(source), parser=lxml_html.HTMLParser(encoding="utf-8"))
    entries: list[SourceEntry] = []
    terms = document.xpath("//dl/dt")
    for ordinal, term in enumerate(terms, start=1):
        heading = normalize_space(term.text_content())
        headword = extract_headword(heading)
        definitions: list[str] = []
        sibling = term.getnext()
        while sibling is not None and sibling.tag.lower() != "dt":
            if sibling.tag.lower() == "dd":
                text = normalize_space(sibling.text_content())
                if text:
                    definitions.append(text)
            sibling = sibling.getnext()
        if not definitions:
            # The source prints Ἑκατοντάρχης followed by "and" and an empty
            # definition, then places the shared definition under the next
            # spelling. Carry that definition over without inventing content.
            if heading.endswith("and") and ordinal < len(terms):
                sibling = terms[ordinal].getnext()
                while sibling is not None and sibling.tag.lower() != "dt":
                    if sibling.tag.lower() == "dd":
                        text = normalize_space(sibling.text_content())
                        if text:
                            definitions.append(text)
                    sibling = sibling.getnext()
            if not definitions:
                raise ValueError(f"source entry has no definition: {heading!r}")
        entries.append(
            SourceEntry(
                headword=headword,
                lookup=lookup_key(headword),
                heading=heading,
                definitions=definitions,
                section="supplement" if "supp" in (term.get("class") or "").split() else "main",
                source_ordinal=ordinal,
            )
        )
    if len(entries) != EXPECTED_SOURCE_ENTRIES:
        raise ValueError(f"expected {EXPECTED_SOURCE_ENTRIES} source entries, found {len(entries)}")
    return entries


def write_jsonl(entries: list[SourceEntry], destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8", newline="\n") as output:
        for entry in entries:
            output.write(json.dumps(asdict(entry), ensure_ascii=False, sort_keys=True) + "\n")


def grouped_entries(entries: list[SourceEntry]) -> list[tuple[str, list[SourceEntry]]]:
    groups: dict[str, list[SourceEntry]] = {}
    for entry in entries:
        groups.setdefault(entry.lookup, []).append(entry)
    return list(groups.items())


def render_content(entries: list[SourceEntry]) -> str:
    blocks: list[str] = []
    for lookup, group in grouped_entries(entries):
        parts = [f'<idx:entry name="default" scriptable="yes" id="entry-{len(blocks) + 1}">']
        parts.append(f'<idx:orth value="{html.escape(lookup, quote=True)}">')
        exact_aliases = sorted({entry.headword.lower() for entry in group} - {lookup})
        for alias in exact_aliases:
            parts.append(f'<idx:iform value="{html.escape(alias, quote=True)}"/>')
        parts.append(f"<b>{html.escape(group[0].headword)}</b></idx:orth>")
        for position, entry in enumerate(group, start=1):
            if len(group) > 1:
                parts.append(f'<p class="homograph">Entry {position}</p>')
            parts.append(f'<p class="source-heading">{html.escape(entry.heading)}</p>')
            if entry.section == "supplement":
                parts.append('<p class="section">Supplement</p>')
            for definition in entry.definitions:
                parts.append(f"<p>{html.escape(definition)}</p>")
        parts.append("</idx:entry><mbp:pagebreak/>")
        blocks.append("\n".join(parts))
    return """<!DOCTYPE html>
<html xmlns:idx="http://www.mobipocket.com/idx" xmlns:mbp="http://www.mobipocket.com/mbp">
<head><meta charset="utf-8"/><title>Greenfield New Testament Lexicon</title>
<link rel="stylesheet" href="style.css" type="text/css"/></head>
<body><mbp:frameset>
""" + "\n".join(blocks) + "\n</mbp:frameset></body></html>\n"


def write_manuscript(entries: list[SourceEntry], manuscript: Path, cover: Path) -> Path:
    manuscript.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(cover, manuscript / "cover.jpg")
    (manuscript / "content.html").write_text(render_content(entries), encoding="utf-8")
    (manuscript / "style.css").write_text(
        "body { font-family: serif; }\n"
        "idx\\:entry { display: block; margin: 0 0 1.2em; }\n"
        ".source-heading { font-style: italic; margin: .3em 0; }\n"
        ".section, .homograph { font-size: .85em; font-weight: bold; margin: .3em 0; }\n"
        "p { margin: .25em 0; }\n",
        encoding="utf-8",
    )
    (manuscript / "usage.html").write_text(
        "<!DOCTYPE html><html><head><meta charset=\"utf-8\"/><title>About</title></head><body>"
        "<h1>Greenfield New Testament Greek-English Lexicon</h1>"
        "<p>Long-press a Greek word to look it up. The main lexicon and 1896 supplement are included.</p>"
        "</body></html>\n",
        encoding="utf-8",
    )
    (manuscript / "copyright.html").write_text(
        "<!DOCTYPE html><html><head><meta charset=\"utf-8\"/><title>Source</title></head><body>"
        "<h1>Source and rights</h1>"
        "<p>William Greenfield, <i>A Greek-English Lexicon to the New Testament</i>, revised by Thomas Sheldon Green, 1896.</p>"
        "<p>Based on Project Gutenberg ebook 40935, transcribed by Stanley A. Bridgeford. "
        "The source is public domain in the USA. Users elsewhere should check local law.</p>"
        "<p>Digital edition generated by Open Greek with Kindling.</p>"
        "</body></html>\n",
        encoding="utf-8",
    )
    (manuscript / "toc.ncx").write_text(
        """<?xml version="1.0" encoding="UTF-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">
<head><meta name="dtb:uid" content="open-greek-greenfield-nt-lexicon"/></head>
<docTitle><text>Greenfield New Testament Greek-English Lexicon</text></docTitle>
<navMap><navPoint id="dictionary" playOrder="1"><navLabel><text>Dictionary</text></navLabel><content src="content.html"/></navPoint></navMap>
</ncx>
""",
        encoding="utf-8",
    )
    (manuscript / "dictionary.opf").write_text(
        """<?xml version="1.0" encoding="UTF-8"?>
<package version="2.0" xmlns="http://www.idpf.org/2007/opf" unique-identifier="BookId">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:opf="http://www.idpf.org/2007/opf">
    <dc:title>Greenfield New Testament Greek-English Lexicon</dc:title>
    <dc:language>en</dc:language>
    <dc:creator>William Greenfield</dc:creator>
    <dc:contributor>Thomas Sheldon Green; Wallace N. Stearns; J. H. Thayer</dc:contributor>
    <dc:date>1896</dc:date>
    <dc:type>dictionary</dc:type>
    <dc:rights>Public domain in the USA</dc:rights>
    <dc:identifier id="BookId">open-greek-greenfield-nt-lexicon</dc:identifier>
    <meta name="cover" content="cover-image"/>
    <x-metadata><DictionaryInLanguage>el</DictionaryInLanguage><DictionaryOutLanguage>en</DictionaryOutLanguage><DefaultLookupIndex>default</DefaultLookupIndex></x-metadata>
  </metadata>
  <manifest>
    <item id="cover-image" href="cover.jpg" media-type="image/jpeg" properties="cover-image"/>
    <item id="usage" href="usage.html" media-type="application/xhtml+xml"/>
    <item id="content" href="content.html" media-type="application/xhtml+xml"/>
    <item id="copyright" href="copyright.html" media-type="application/xhtml+xml"/>
    <item id="style" href="style.css" media-type="text/css"/>
    <item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>
  </manifest>
  <spine toc="ncx"><itemref idref="usage"/><itemref idref="content"/><itemref idref="copyright"/></spine>
  <guide><reference type="index" title="Dictionary" href="content.html"/></guide>
</package>
""",
        encoding="utf-8",
    )
    return manuscript / "dictionary.opf"


def run(command: list[str]) -> None:
    print("+", " ".join(command), flush=True)
    subprocess.run(command, check=True)


def build_binaries(kindling: str, opf: Path, dist: Path, build: Path) -> None:
    dist.mkdir(parents=True, exist_ok=True)
    run([kindling, "validate", str(opf)])
    run([kindling, "build", str(opf), "-o", str(dist / "greenfield_nt_lexicon.mobi")])
    run(
        [kindling, "epub3", str(opf), "-o", str(dist / "greenfield_nt_lexicon.epub"),
         "--dictionary", "el", "en"]
    )
    stardict = build / "greenfield_nt_lexicon_stardict"
    run(
        [kindling, "stardict", str(opf), "-o", str(stardict),
         "--bookname", "Greenfield New Testament Greek-English Lexicon",
         "--author", "William Greenfield", "--date", "1896",
         "--website", "https://github.com/open-greek/greenfield-nt-lexicon",
         "--description", "Public-domain 1896 New Testament Greek-English lexicon"]
    )
    archive = dist / "greenfield_nt_lexicon_stardict.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as output:
        for path in sorted(stardict.iterdir()):
            output.write(path, f"{stardict.name}/{path.name}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--kindling-bin", default="kindling-cli")
    parser.add_argument("--skip-binaries", action="store_true")
    args = parser.parse_args()

    build = ROOT / "build"
    source = build / "source" / "greenfield-40935.html"
    cover = build / "source" / "cover.jpg"
    download_verified(SOURCE_URL, source, SOURCE_SHA256)
    download_verified(COVER_URL, cover, COVER_SHA256)
    entries = parse_entries(source)
    write_jsonl(entries, build / "greenfield_nt_lexicon.jsonl")
    opf = write_manuscript(entries, build / "manuscript", cover)
    groups = grouped_entries(entries)
    print(f"parsed {len(entries):,} source entries into {len(groups):,} lookup headwords")
    if not args.skip_binaries:
        build_binaries(args.kindling_bin, opf, ROOT / "dist", build)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as error:
        print(f"error: {error}", file=sys.stderr)
        raise SystemExit(1)
