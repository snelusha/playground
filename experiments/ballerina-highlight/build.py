"""Throwaway Ballerina color-font experiment; not a general TextMate compiler."""
from copy import deepcopy
from pathlib import Path
import string

from fontTools.colorLib.builder import buildCOLR, buildCPAL
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent
# Lexical spellings cross-checked against Ballerina's LexerTerminals.java.
KEYWORDS = """public private function return returns external type record object remote
abstract client if else while panic check fail checkpanic continue break import as on
resource listener const final typeof is lock annotation source worker parameter field
isolated xmlns fork trap in foreach table key error let stream new readonly distinct
from where select start flush default wait do transaction transactional commit retry
rollback enum base16 base64 match conflict limit join outer equals order by ascending
descending class configurable natural service var""".split()
TYPES = "int float string boolean decimal xml json handle any anydata never map future typedesc byte re".split()
CONSTANTS = "true false null".split()
# Official Shiki github-light: keyword, string, comment, constant/type, function.
COLORS = ["d73a49", "032f62", "6a737d", "005cc5", "6f42c1"]
ROLES = {"kw": 0, "str": 1, "esc": 1, "end": 1, "comment": 2, "num": 3, "type": 3, "op": 0, "const": 3, "func": 4}


def build():
    font = TTFont(ROOT / "vendor/JetBrainsMono-Regular.ttf")
    # Remove base-font substitutions so programming ligatures cannot consume tokens.
    for tag in ("GSUB", "GPOS", "GDEF", "DSIG"):
        if tag in font:
            del font[tag]
    cmap = font.getBestCmap()
    chars = string.printable[:95]  # digits, letters, punctuation, and space; no controls
    base = list(dict.fromkeys(cmap[ord(c)] for c in chars))
    glyph = lambda c: cmap[ord(c)]
    order = list(font.getGlyphOrder())
    layers = {}
    for role, color in ROLES.items():
        for name in base:
            variant = f"{name}.{role}"
            font["glyf"][variant] = deepcopy(font["glyf"][name])
            font["hmtx"][variant] = font["hmtx"][name]
            order.append(variant)
            layers[variant] = [(name, color)]
    font.setGlyphOrder(order)
    font["COLR"] = buildCOLR(layers, version=0)
    font["CPAL"] = buildCPAL([[tuple(int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)) + (1.0,) for c in COLORS]])
    # Preserve upstream copyright/license records, but rename the derivative.
    names = {1: "Ballerina Highlight Prototype", 2: "Regular", 3: "BallerinaHighlightPrototype-0.4",
             4: "Ballerina Highlight Prototype Regular", 5: "Version 0.4; based on JetBrains Mono 2.304",
             6: "BallerinaHighlightPrototype-Regular",
             16: "Ballerina Highlight Prototype", 17: "Regular"}
    for record in font["name"].names:
        if record.nameID in names:
            record.string = names[record.nameID].encode(record.getEncoding())
    font["post"].formatType = 2.0
    features = ["languagesystem DFLT dflt;", "languagesystem latn dflt;", f"@base = [{' '.join(base)}];"]
    for role in ROLES:
        features.append(f"@{role} = [{' '.join(n + '.' + role for n in base)}];")
        features.append(f"lookup to_{role} {{ sub @base by @{role}; }} to_{role};")
    # Include non-ASCII identifier characters for keyword-boundary rejection, even
    # though state propagation inside strings/comments is ASCII-only in this spike.
    identifiers = {n for cp, n in cmap.items() if chr(cp).isidentifier() or chr(cp).isdigit()}
    identifiers.add(glyph("'"))  # Ballerina quoted identifier prefix
    identifiers.add(glyph("\\"))  # escaped identifier prefix: conservative guard
    for c in string.ascii_letters + string.digits + "_":
        identifiers.update(glyph(c) + "." + role for role in ROLES)
    features.append(f"@ident = [{' '.join(sorted(identifiers))}];")
    q, slash, backslash = (glyph(c) for c in ('"', '/', '\\'))
    # Even uncolored ASCII depends on its neighbors: a later edit can complete a
    # keyword or change the string/comment state of the rest of the line. Match
    # every adjacent pair without changing glyphs so HarfBuzz marks those edges
    # unsafe to break. Otherwise Blink's incremental shaping can reuse a stale
    # prefix and incorrectly color the suffix "in" while typing "strin".
    features.append("""lookup keep_glyph { sub @base by @base; } keep_glyph;
      lookup editing_context {
        sub @base @base' lookup keep_glyph;
      } editing_context;""")
    # One forward contextual lookup carries state in already-substituted glyphs.
    # Closing quotes have a separate glyph state so they do not reopen strings.
    features.append(f"""lookup lexical {{
      sub @comment @base' lookup to_comment;
      sub @esc @base' lookup to_str;
      sub @str {backslash}' lookup to_esc;
      sub @str {q}' lookup to_end;
      sub @str @base' lookup to_str;
      sub {slash}' lookup to_comment {slash};
      sub {glyph('#')}' lookup to_comment;
      sub {q}' lookup to_str;
    }} lexical;""")
    for role, words in (("kw", KEYWORDS), ("type", TYPES), ("const", CONSTANTS)):
        for word in words:
            seq = [glyph(c) for c in word]
            marked = " ".join(n + "'" for n in seq)
            lookup = f"word_{word}"
            features.append(f"""lookup {lookup} {{
              ignore sub @ident {marked};
              ignore sub {marked} @ident;
              sub {' '.join(n + "' lookup to_" + role for n in seq)};
            }} {lookup};""")
    digits = " ".join(glyph(c) for c in string.digits)
    features.append(f"""@digits = [{digits}];
      lookup numbers {{
        sub @num @digits' lookup to_num;
        ignore sub @ident @digits';
        sub @digits' lookup to_num;
      }} numbers;
      lookup operators {{
        sub [{' '.join(glyph(c) for c in '=+-*/%<>!&|^~?:')}]' lookup to_op;
      }} operators;""")
    # Scan backwards from '(' through optional spaces and an ASCII identifier.
    # Strings/comments/keywords/numbers were already classified, so these rules
    # cannot turn those glyphs into function names. ':' and '.' stop propagation.
    callable_chars = [glyph(c) for c in string.ascii_letters + string.digits + '_']
    features.append(f"""@callable = [{' '.join(callable_chars)}];
      @callable_color = [{' '.join(n + '.func' for n in callable_chars)}];
      lookup call_spacing {{
        rsub {glyph(' ')}' [{glyph('(')} {glyph(' ')}.func] by {glyph(' ')}.func;
      }} call_spacing;
      lookup function_names {{
        rsub @callable' [{glyph('(')} {glyph(' ')}.func @callable_color] by @callable_color;
      }} function_names;""")
    # ccmp is normally enabled for native browser text rendering, including textareas.
    calls = ["editing_context", "lexical"] + ["word_" + w for w in KEYWORDS + TYPES + CONSTANTS] + ["numbers", "operators", "call_spacing", "function_names"]
    features.append("feature ccmp { " + " ".join("lookup " + n + ";" for n in calls) + " } ccmp;")
    source = "\n".join(features)
    (ROOT / "generated.fea").write_text(source)
    addOpenTypeFeaturesFromString(font, source)
    font.save(ROOT / "BallerinaHighlight-Regular.ttf")
    font.flavor = "woff2"
    font.save(ROOT / "BallerinaHighlight-Regular.woff2")
    print("Built TTF and WOFF2")


if __name__ == "__main__":
    build()
