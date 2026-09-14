from pathlib import Path
import tempfile
import unittest

from scripts.build_dictionary import extract_headword, lookup_key, parse_entries


class HeadwordTests(unittest.TestCase):
    def test_strips_quantity_marks_from_lookup_only(self):
        self.assertEqual(lookup_key("Ἀγᾰθός"), "ἀγαθός")

    def test_repairs_latin_confusables_in_known_source_headwords(self):
        self.assertEqual(extract_headword("Nεομηνία,"), "Νεομηνία")
        self.assertEqual(extract_headword("Ἐπιπoθία, ας, ἡ,"), "Ἐπιποθία")

    def test_extracts_primary_form_from_variant_heading(self):
        self.assertEqual(extract_headword("Πήγνυμι & πηγνύω"), "Πήγνυμι")


class ParserTests(unittest.TestCase):
    def test_parses_main_and_supplement_entries(self):
        fixture = """<html><body>
        <dl><dt>Ἀγᾰθός, ή, όν,</dt><dd>good</dd><dd>upright</dd></dl>
        <dl><dt class="supp">Ἄγγος, εος, τό</dt><dd>see ἀγγεῖον.</dd></dl>
        </body></html>"""
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "fixture.html"
            source.write_text(fixture, encoding="utf-8")
            import scripts.build_dictionary as builder

            expected = builder.EXPECTED_SOURCE_ENTRIES
            builder.EXPECTED_SOURCE_ENTRIES = 2
            try:
                entries = parse_entries(source)
            finally:
                builder.EXPECTED_SOURCE_ENTRIES = expected
        self.assertEqual(entries[0].lookup, "ἀγαθός")
        self.assertEqual(entries[0].definitions, ["good", "upright"])
        self.assertEqual(entries[0].section, "main")
        self.assertEqual(entries[1].section, "supplement")

    def test_carries_shared_definition_from_and_entry(self):
        fixture = """<html><body><dl>
        <dt>Ἑκατοντάρχης, ου, ὁ, and</dt><dd></dd>
        <dt>Ἑκατόνταρχος, ου, ὁ</dt><dd>commander of 100 men</dd>
        </dl></body></html>"""
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "fixture.html"
            source.write_text(fixture, encoding="utf-8")
            import scripts.build_dictionary as builder

            expected = builder.EXPECTED_SOURCE_ENTRIES
            builder.EXPECTED_SOURCE_ENTRIES = 2
            try:
                entries = parse_entries(source)
            finally:
                builder.EXPECTED_SOURCE_ENTRIES = expected
        self.assertEqual(entries[0].definitions, ["commander of 100 men"])


if __name__ == "__main__":
    unittest.main()
