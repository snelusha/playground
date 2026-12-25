"""Build the bounded, font-only Ballerina highlighting feasibility experiment."""
from copy import deepcopy
from pathlib import Path
import string

from fontTools.colorLib.builder import buildCOLR, buildCPAL
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.ttLib import TTFont

from syntax_rules import ASCII, Rules, lexical_rules, number_rules

ROOT = Path(__file__).resolve().parent
VERSION = '0.5'
# Lexical spellings cross-checked against Ballerina's LexerTerminals.java.
KEYWORDS = """public private function return returns external type record object remote
abstract client if else while panic check fail checkpanic continue break import as on
resource listener const final typeof is lock annotation source worker parameter field
isolated xmlns fork trap in foreach table key error let stream new readonly distinct
from where select start flush default wait do transaction transactional commit retry
rollback enum base16 base64 match conflict limit join outer equals order by ascending
descending class configurable natural service var""".split()
TYPES = 'int float string boolean decimal xml json handle any anydata never map future typedesc byte re'.split()
CONSTANTS = 'true false null'.split()
# Official Shiki github-light: keyword, string, comment, constant/type, function.
COLORS = ['d73a49', '032f62', '6a737d', '005cc5', '6f42c1']
# COLR palette index 0xFFFF uses the application's foreground (CSS color).
ROLES = {'kw': 0, 'str': 1, 'esc': 3, 'end': 1, 'comment': 2, 'num': 3,
         'type': 3, 'op': 0, 'const': 3, 'func': 4, 'docpunct': 0,
         'doclabel': 0xFFFF, 'overflow': 0xFFFF}


def build():
    font = TTFont(ROOT / 'vendor/JetBrainsMono-Regular.ttf')
    for tag in ('GSUB', 'GPOS', 'GDEF', 'DSIG'):
        if tag in font:
            del font[tag]
    cmap = font.getBestCmap()
    rules = Rules(cmap)
    glyph = rules.glyph
    base = [glyph(c) for c in ASCII]
    assert len(set(base)) == len(ASCII)
    features = rules.lines
    features.extend(['languagesystem DFLT dflt;', 'languagesystem latn dflt;',
                     f"@base = [{' '.join(base)}];"])
    for role in ROLES:
        features.append(f"@{role} = [{' '.join(n + '.' + role for n in base)}];")
        features.append(f'lookup to_{role} {{ sub @base by @{role}; }} to_{role};')
    identifiers = {n for cp, n in cmap.items() if chr(cp).isidentifier() or chr(cp).isdigit()}
    identifiers.update((glyph("'"), glyph('\\')))
    for c in string.ascii_letters + string.digits + '_':
        identifiers.update(glyph(c) + '.' + role for role in ROLES)
    features.append(f"@ident = [{' '.join(sorted(identifiers))}];")
    # Contextual identity matches mark adjacent ASCII unsafe to break, preventing
    # Chromium's partial reshaping from coloring stale suffixes during typing.
    features.append('''lookup keep_glyph { sub @base by @base; } keep_glyph;
      lookup editing_context { sub @base @base' lookup keep_glyph; } editing_context;''')
    calls = ['editing_context'] + lexical_rules(rules)
    for role, words in (('kw', KEYWORDS), ('type', TYPES), ('const', CONSTANTS)):
        for word in words:
            seq = [glyph(c) for c in word]
            marked = ' '.join(n + "'" for n in seq)
            lookup = f'word_{word}'
            features.append(f'''lookup {lookup} {{
              ignore sub @ident {marked};
              ignore sub {marked} @ident;
              sub {' '.join(n + "' lookup to_" + role for n in seq)};
            }} {lookup};''')
            calls.append(lookup)
    calls += number_rules(rules)
    features.append(f'''lookup operators {{
      sub [{' '.join(glyph(c) for c in '=+-*/%<>!&|^~?:')}]' lookup to_op;
    }} operators;''')
    callable_chars = [glyph(c) for c in string.ascii_letters + string.digits + '_']
    features.append(f'''@callable = [{' '.join(callable_chars)}];
      @callable_color = [{' '.join(n + '.func' for n in callable_chars)}];
      lookup call_spacing {{
        rsub {glyph(' ')}' [{glyph('(')} {glyph(' ')}.func] by {glyph(' ')}.func;
      }} call_spacing;
      lookup function_names {{
        rsub @callable' [{glyph('(')} {glyph(' ')}.func @callable_color] by @callable_color;
      }} function_names;''')
    calls += ['operators', 'call_spacing', 'function_names']
    features.append('feature ccmp { ' + ' '.join('lookup ' + n + ';' for n in calls) + ' } ccmp;')

    order = list(font.getGlyphOrder())
    layers = {}
    variants = {f'{name}.{role}': (name, role) for role in ROLES for name in base}
    variants.update(rules.variants)
    for variant, (name, role) in variants.items():
        font['glyf'][variant] = deepcopy(font['glyf'][name])
        font['hmtx'][variant] = font['hmtx'][name]
        order.append(variant)
        if role != 'plain':
            layers[variant] = [(name, ROLES[role])]
    assert len(order) < 65536, 'OpenType glyph limit exceeded'
    font.setGlyphOrder(order)
    font['COLR'] = buildCOLR(layers, version=0)
    font['CPAL'] = buildCPAL([[tuple(int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)) + (1.0,) for c in COLORS]])
    names = {1: 'Ballerina Highlight Prototype', 2: 'Regular',
             3: f'BallerinaHighlightPrototype-{VERSION}', 4: 'Ballerina Highlight Prototype Regular',
             5: f'Version {VERSION}; based on JetBrains Mono 2.304',
             6: 'BallerinaHighlightPrototype-Regular', 16: 'Ballerina Highlight Prototype', 17: 'Regular'}
    for record in font['name'].names:
        if record.nameID in names:
            record.string = names[record.nameID].encode(record.getEncoding())
    font['post'].formatType = 2.0
    source = '\n'.join(features)
    (ROOT / 'generated.fea').write_text(source)
    addOpenTypeFeaturesFromString(font, source)
    font.save(ROOT / 'BallerinaHighlight-Regular.ttf')
    font.flavor = 'woff2'
    font.save(ROOT / 'BallerinaHighlight-Regular.woff2')
    print(f'Built v{VERSION} TTF and WOFF2 ({len(order)} glyphs)')


if __name__ == '__main__':
    build()
