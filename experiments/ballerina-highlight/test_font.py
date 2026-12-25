"""Shaping checks for the feasibility spike, independent of any JS highlighter."""
from pathlib import Path
import unittest

import uharfbuzz as hb
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent
FONT = ROOT / "BallerinaHighlight-Regular.ttf"


class FontTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tt = TTFont(FONT)
        cls.font = hb.Font(hb.Face(FONT.read_bytes()))
        cls.order = cls.tt.getGlyphOrder()

    def shape(self, text):
        buffer = hb.Buffer()
        buffer.add_str(text)
        buffer.guess_segment_properties()
        hb.shape(self.font, buffer, {"ccmp": True, "liga": False, "calt": False})
        names = [self.order[i.codepoint] for i in buffer.glyph_infos]
        self.assertEqual(len(names), len(text), "Every character retains its own glyph")
        self.assertTrue(all(p.x_advance == 600 for p in buffer.glyph_positions))
        return [n.rsplit(".", 1)[-1] if "." in n else "plain" for n in names]

    def assertRole(self, text, role):
        self.assertEqual(self.shape(text), [role] * len(text))

    def test_all_keywords_and_types(self):
        from build import KEYWORDS, TYPES, CONSTANTS
        for role, words in (("kw", KEYWORDS), ("type", TYPES), ("const", CONSTANTS)):
            for word in words:
                with self.subTest(word=word):
                    self.assertRole(word, role)

    def test_identifier_boundaries(self):
        for text in ("checkResult", "precheck", "check2", "2check", "_check", "check_", "functionality", "'check"):
            with self.subTest(text=text):
                roles = self.shape(text)
                self.assertNotIn("kw", roles)
                self.assertNotIn("type", roles)

    def test_partial_keywords_remain_plain(self):
        for text in ("strin", "publi", "functio", "retur", "checkResult"):
            with self.subTest(text=text):
                self.assertRole(text, "plain")

    def test_editing_boundaries_require_full_ascii_context(self):
        # A new character can complete a keyword even when the old text was plain.
        # Tell incremental shapers not to reuse prefixes within the ASCII run.
        for text in ("strin", 'string s = "hello"; // check', "ordinary identifier 42"):
            with self.subTest(text=text):
                buffer = hb.Buffer()
                buffer.add_str(text)
                buffer.guess_segment_properties()
                hb.shape(self.font, buffer)
                self.assertTrue(all(
                    info.flags & hb.GlyphFlags.UNSAFE_TO_BREAK
                    for info in buffer.glyph_infos[1:]
                ))

    def test_comments_override_everything(self):
        self.assertRole('// public "check" 123 + true', "comment")

    def test_documentation_lines_suppress_code_colors(self):
        lines = (ROOT / 'fixtures/documentation.bal').read_text().splitlines()
        for line in lines[:2]:
            with self.subTest(line=line):
                self.assertRole(line, 'comment')
        for line in lines[2:4]:
            with self.subTest(line=line):
                description = line.index(' - ') + 3
                roles = self.shape(line)
                self.assertEqual(roles[description:], ['comment'] * (len(line) - description))
                self.assertTrue(set(roles[:description]) <= {'comment', 'doclabel', 'docpunct'})
        self.assertRole('# io:println() 42 true // "hello"', 'comment')
        self.assertEqual(self.shape('    # return string'),
                         ['plain'] * 4 + ['comment'] * 15)

    def test_documentation_marker_inside_string_is_not_a_comment(self):
        text = '"# return string"'
        self.assertEqual(self.shape(text), ['str'] * (len(text) - 1) + ['end'])
        self.assertEqual(self.shape(text + ' check')[-5:], ['kw'] * 5)

    def test_documentation_does_not_leak_into_following_code(self):
        buffer = hb.Buffer()
        buffer.add_str('# return string\npublic function hello() {}')
        buffer.guess_segment_properties()
        hb.shape(self.font, buffer)
        names = [self.order[i.codepoint] for i in buffer.glyph_infos]
        self.assertTrue(all(name.endswith('.kw') for name in names[16:22]))
        self.assertTrue(all(name.endswith('.func') for name in names[32:37]))

    def test_string_suppresses_comment_and_keyword(self):
        text = '"public // check 42"'
        self.assertEqual(self.shape(text), ["str"] * (len(text) - 1) + ["end"])

    def test_escaped_quotes_and_backslashes(self):
        text = r'"say \"check\" \\ return" check'
        roles = self.shape(text)
        self.assertEqual(roles[-5:], ["kw"] * 5)
        self.assertTrue(all(r in ("str", "esc", "end") for r in roles[:-6]))
        self.assertEqual(roles[:-6].count("end"), 1)

    def test_strings_close_before_comments(self):
        roles = self.shape('"check" // public')
        self.assertEqual(roles[:7], ["str"] * 6 + ["end"])
        self.assertEqual(roles[8:], ["comment"] * 9)

    def test_adjacent_strings(self):
        self.assertEqual(self.shape('"a""b"'), ["str", "str", "end"] * 2)

    def test_numbers_and_operators(self):
        self.assertRole("12345", "num")
        self.assertRole("+-*=<>!", "op")
        self.assertRole("item42", "plain")

    def test_function_calls_and_declarations(self):
        self.assertEqual(self.shape('io:println()'),
                         ['plain', 'plain', 'op'] + ['func'] * 7 + ['plain'] * 2)
        self.assertEqual(self.shape('public function main()')[-6:],
                         ['func'] * 4 + ['plain'] * 2)
        for text in ('foo()', 'foo2()', 'obj.method()', 'foo   ()'):
            with self.subTest(text=text):
                roles = self.shape(text)
                start = text.rfind('.') + 1
                self.assertTrue(all(r == 'func' for r in roles[start:text.index('(')]))
        self.assertRole('println', 'plain')
        self.assertEqual(self.shape('if (ready)')[:2], ['kw'] * 2)
        self.assertEqual(self.shape('42()')[:2], ['num'] * 2)

    def test_calls_inside_strings_and_comments(self):
        self.assertRole('// io:println()', 'comment')
        text = '"io:println()"'
        self.assertEqual(self.shape(text), ['str'] * (len(text) - 1) + ['end'])

    def test_official_github_light_palette(self):
        # Literal colors checked against Shiki 4.0.2 github-light, not build.py.
        for glyph, rgb in {
            'p.func': (111, 66, 193),
            'i.type': (0, 92, 197),
            'p.kw': (215, 58, 73),
            'p.str': (3, 47, 98),
            'p.comment': (106, 115, 125),
            'one.num': (0, 92, 197),
            'backslash.esc': (0, 92, 197),
            'plus.docpunct': (215, 58, 73),
        }.items():
            with self.subTest(glyph=glyph):
                self.assertIn(glyph, self.tt['COLR'].ColorLayers)
                index = self.tt['COLR'].ColorLayers[glyph][0].colorID
                color = self.tt['CPAL'].palettes[0][index]
                self.assertEqual((color.red, color.green, color.blue), rgb)

    def test_documentation_labels_and_overflow_use_foreground(self):
        for glyph in ('n.doclabel', 'r.overflow'):
            self.assertEqual(self.tt['COLR'].ColorLayers[glyph][0].colorID, 0xFFFF)

    def test_ascii_comment_length(self):
        self.assertRole("// " + "check " * 500, "comment")

    def test_line_boundary_resets_in_one_run(self):
        # The control glyph has zero advance, so use HarfBuzz directly here.
        buffer = hb.Buffer()
        buffer.add_str('// comment\ncheck')
        buffer.guess_segment_properties()
        hb.shape(self.font, buffer)
        names = [self.order[i.codepoint] for i in buffer.glyph_infos]
        self.assertTrue(all(n.endswith('.kw') for n in names[-5:]))

    def test_color_tables_and_webfont(self):
        self.assertEqual(self.tt["COLR"].version, 0)
        self.assertEqual(len(self.tt["CPAL"].palettes[0]), 5)
        web = TTFont(ROOT / "BallerinaHighlight-Regular.woff2")
        self.assertEqual(web.getGlyphOrder(), self.order)
        self.assertEqual(web["GSUB"].compile(web), self.tt["GSUB"].compile(self.tt))

    def test_known_unicode_context_limit(self):
        # Record the unsupported case explicitly, rather than claiming Unicode support.
        self.assertEqual(self.shape('// café check')[-5:], ["kw"] * 5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
