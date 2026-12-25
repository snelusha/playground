"""Literal expectations for the expanded font-only Ballerina syntax subset."""
from pathlib import Path
import unittest

import uharfbuzz as hb
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent


class SyntaxTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = ROOT / 'BallerinaHighlight-Regular.ttf'
        cls.font = hb.Font(hb.Face(path.read_bytes()))
        cls.order = TTFont(path).getGlyphOrder()

    def roles(self, text):
        buffer = hb.Buffer()
        buffer.add_str(text)
        buffer.guess_segment_properties()
        hb.shape(self.font, buffer, {'ccmp': True, 'liga': False, 'calt': False})
        self.assertEqual(len(buffer.glyph_infos), len(text))
        self.assertTrue(all(p.x_advance == 600 for p in buffer.glyph_positions))
        return [self.order[i.codepoint].rsplit('.', 1)[1]
                if '.' in self.order[i.codepoint] else 'plain'
                for i in buffer.glyph_infos]

    def assertParts(self, *parts):
        text = ''.join(s for s, _ in parts)
        expected = [role for s, role in parts for _ in s]
        self.assertEqual(self.roles(text), expected, text)

    def test_template_text_and_interpolation(self):
        self.assertParts(('string', 'type'), (' ', 'plain'),
                         ('`Hello, ${', 'str'), ('name', 'plain'), ('}!`', 'str'))
        self.assertParts(('`literal return 42 io:println() # //`', 'str'))
        self.assertParts(('`a ${', 'str'), ('true', 'const'), ('} b ${', 'str'),
                         ('42', 'num'), ('}`', 'str'), ('; ', 'plain'), ('return', 'kw'))

    def test_interpolation_is_code_not_a_second_string(self):
        self.assertParts(('`${', 'str'), ('check', 'kw'), (' ', 'plain'),
                         ('f', 'func'), ('(', 'plain'), ('1.2e-3', 'num'), (', ', 'plain'),
                         ('"}', 'str'), ('"', 'end'), (')', 'plain'), ('}`', 'str'))
        self.assertParts(('`${', 'str'), ('{value', 'plain'), (':', 'op'), (' ', 'plain'),
                         ('1', 'num'), ('}.value', 'plain'), ('}`', 'str'))

    def test_nested_template_returns_to_outer_expression(self):
        self.assertParts(('`outer ${', 'str'), ('string', 'type'), (' ', 'plain'),
                         ('`inner ${', 'str'), ('name', 'plain'), ('}`', 'str'),
                         (' ', 'plain'), ('+', 'op'), (' ', 'plain'),
                         ('"!', 'str'), ('"', 'end'), ('} done`', 'str'))

    def test_backslashes_are_literal_in_backtick_text(self):
        self.assertParts((r'`a\n\t\u{41} ${', 'str'), ('name', 'plain'), ('}`', 'str'))
        # Ballerina uses an interpolated double-quoted string for a literal backtick.
        self.assertParts(('`${', 'str'), ('"`', 'str'), ('"', 'end'), ('}`', 'str'))

    def test_nested_braces_and_overflow_fallback(self):
        self.assertParts(('`${', 'str'), ('{{{{value}}}}', 'plain'), ('}`', 'str'))
        text = '`${{{{{{value}}}}}}` return'
        roles = self.roles(text)
        overflow = text.index('value') - 1
        self.assertTrue(all(role == 'overflow' for role in roles[overflow:]))
        text = '`a ${string `b ${string `c`}`}` return'
        roles = self.roles(text)
        overflow = text.index('`c')
        self.assertTrue(all(role == 'overflow' for role in roles[overflow:]))

    def test_overflow_resets_at_line_boundary(self):
        text = '`a ${string `b ${string `c`}`}`\nreturn'
        buffer = hb.Buffer()
        buffer.add_str(text)
        buffer.guess_segment_properties()
        hb.shape(self.font, buffer)
        names = [self.order[i.codepoint] for i in buffer.glyph_infos]
        self.assertEqual(names[-6:], ['r.kw', 'e.kw', 't.kw', 'u.kw', 'r.kw', 'n.kw'])

    def test_known_multiline_template_limit(self):
        # Native textarea lines are shaped separately; no claim of multiline support.
        buffer = hb.Buffer()
        buffer.add_str('`template text\nreturn')
        buffer.guess_segment_properties()
        hb.shape(self.font, buffer)
        names = [self.order[i.codepoint] for i in buffer.glyph_infos]
        self.assertEqual(names[-6:], ['r.kw', 'e.kw', 't.kw', 'u.kw', 'r.kw', 'n.kw'])

    def test_incomplete_templates_do_not_leak_into_keywords(self):
        self.assertParts(('`hello return check', 'str'))
        self.assertParts(('`${', 'str'), ('check', 'kw'), (' ', 'plain'), ('value', 'plain'))
        self.assertParts(('`${', 'str'), ('"} return', 'str'))

    def test_documentation_parameter_labels(self):
        self.assertParts(('# ', 'comment'), ('+ ', 'docpunct'), ('name', 'doclabel'),
                         (' - ', 'docpunct'), ('name as a string or nil', 'comment'))
        self.assertParts(('# ', 'comment'), ('+ ', 'docpunct'), ('return', 'doclabel'),
                         (' - ', 'docpunct'), ('"Hello" with `string` and io:println()', 'comment'))
        self.assertParts(('  ', 'plain'), ('#   ', 'comment'), ('+  ', 'docpunct'),
                         ('value2', 'doclabel'), ('  -  ', 'docpunct'), ('42 is a number', 'comment'))
        self.assertParts(('# ordinary + return - text', 'comment'))
        self.assertParts(('// + return - text', 'comment'))

    def test_documentation_inline_code_uses_official_comment_color(self):
        self.assertParts(('# Returns the string `Hello` and `io:println()`.', 'comment'))
        self.assertParts(('# `+ return - string`', 'comment'))
        self.assertParts(('# ```string ${return}```', 'comment'))

    def test_floating_point_hex_exponents_and_suffixes(self):
        for literal in ('0', '42', '0xCAFE', '0Xab12', '.5', '1.25', '1e3', '1.5E-3',
                        '12d', '12D', '0.5f', '1F', '0x1.fp+2', '0x.8p-1', '0x1p3'):
            with self.subTest(literal=literal):
                self.assertParts((literal, 'num'))

    def test_number_boundaries_and_operators(self):
        for identifier in ('value42', 'foo0xFF', 'x1e3', 'e10', 'data1f'):
            with self.subTest(identifier=identifier):
                self.assertParts((identifier, 'plain'))
        self.assertParts(('1', 'num'), ('..', 'plain'), ('2', 'num'))
        self.assertParts(('1', 'num'), ('...', 'plain'), ('2', 'num'))
        self.assertParts(('1', 'num'), ('-', 'op'), ('2', 'num'))
        self.assertParts(('-', 'op'), ('1.5e-2', 'num'))
        self.assertParts(('42', 'num'), ('.', 'plain'), ('toString', 'func'), ('()', 'plain'))
        self.assertParts(('0x1e', 'num'), ('-', 'op'), ('2', 'num'))
        self.assertParts(('1', 'num'), ('e', 'plain'), ('+', 'op'))

    def test_numbers_inside_strings_comments_and_docs(self):
        self.assertParts(('"1.25e-3 0xCAFE', 'str'), ('"', 'end'))
        self.assertParts(('// 1.25e-3 0xCAFE', 'comment'))
        self.assertParts(('# 1.25e-3 0xCAFE', 'comment'))
        self.assertParts(('`1.25e-3 0xCAFE`', 'str'))

    def test_string_escapes_and_return_to_string_text(self):
        self.assertParts(('"a', 'str'), (r'\n\t\"\\\u{1F600}', 'esc'),
                         ('z', 'str'), ('"', 'end'), ('; ', 'plain'), ('return', 'kw'))
        self.assertParts(('`${', 'str'), ('"', 'str'), (r'\u{7D}', 'esc'),
                         ('"', 'end'), ('} rest`', 'str'))
        # Bad/incomplete Unicode escapes must not swallow a closing quote.
        self.assertParts(('"', 'str'), (r'\u{', 'esc'), ('"', 'end'),
                         ('; ', 'plain'), ('check', 'kw'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
