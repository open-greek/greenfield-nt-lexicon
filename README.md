# Greenfield New Testament Greek-English Lexicon

A reproducible, device-ready edition of William Greenfield's 1896
*A Greek-English Lexicon to the New Testament*. The build converts Project
Gutenberg's structured transcription into:

- EPUB 3 dictionary for compatible readers and publishing tools
- MOBI dictionary for Kindle lookup
- StarDict bundle for KOReader, GoldenDict-ng, and `sdcv`
- JSON Lines data for reuse and auditing

The source contains 5,348 lexical records, including the original supplement.
Homographs shared by the main lexicon and supplement are grouped under one
lookup key while their source sections remain labeled.

## Build

Requirements are Python 3.11+, `lxml`, and
[Kindling](https://github.com/ciscoriordan/kindling) 0.19 or newer.

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
make build KINDLING=/path/to/kindling-cli
```

The command downloads the pinned source and cover, verifies both SHA-256
checksums, writes the intermediate manuscript under `build/`, and puts the
three distributable formats under `dist/`. To build only the reusable JSONL
and Kindling manuscript:

```bash
python3 scripts/build_dictionary.py --skip-binaries
```

Run tests with `make test`.

## Data policy

Lookup headwords are Unicode NFC, lowercased, and stripped only of macron and
breve quantity marks. Other accents, breathings, iota subscripts, definitions,
and source spelling are preserved. Kindling's Greek collation supplies
accent-insensitive lookup on Kindle without destructive rewriting of the
dictionary text.

See [SOURCE-NOTICE.md](SOURCE-NOTICE.md) for edition credits, public-domain
status, and the two explicit source-headword corrections.

## License

The build code is MIT licensed. The 1896 dictionary text is public domain in
the United States; see the source notice for details.

