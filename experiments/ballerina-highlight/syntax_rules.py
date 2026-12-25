"""Compile bounded ASCII lexical states into OpenType substitutions.

These are build-time rules, not a runtime tokenizer. Newlines, fallback fonts and
other shaping boundaries reset context. Overflow is deliberately neutral-colored.
"""
from collections import deque
import string

MAX_TEMPLATE_DEPTH = 2
MAX_BRACE_DEPTH = 4
ASCII = ''.join(chr(c) for c in range(32, 127))
HEX = string.hexdigits
IDENT = string.ascii_letters + string.digits + '_'
ROOT_STATE = ('code', ())


class Rules:
    def __init__(self, cmap):
        self.cmap = cmap
        self.lines = []
        self.variants = {}  # intermediate glyph -> (base glyph, final visual role)

    def glyph(self, char):
        return self.cmap[ord(char)]

    def variant(self, char, tag, role):
        base = self.glyph(char)
        name = f'{base}.{tag}'
        self.variants[name] = (base, role)
        return name

    def normalize(self, name, variants):
        pairs = [(source, base if role == 'plain' else f'{base}.{role}')
                 for source, (base, role) in variants.items()]
        self.lines.append(f"lookup {name} {{ sub [{' '.join(a for a, _ in pairs)}] "
                          f"by [{' '.join(b for _, b in pairs)}]; }} {name};")


def step(state, char):
    mode, stack = state
    if mode == 'overflow':
        return state, 'overflow'
    if mode == 'comment':
        return state, 'comment'
    if mode == 'doc_lead':
        if char == ' ':
            return state, 'comment'
        if char == '+':
            return ('doc_gap', ()), 'docpunct'
        return ('doc_text', ()), 'comment'
    if mode == 'doc_gap':
        if char == ' ':
            return state, 'docpunct'
        if char in IDENT:
            return ('doc_name', ()), 'doclabel'
        return ('doc_text', ()), 'comment'
    if mode == 'doc_name':
        if char in IDENT:
            return state, 'doclabel'
        if char == ' ':
            return ('doc_separator', ()), 'docpunct'
        if char == '-':
            return ('doc_after_dash', ()), 'docpunct'
        return ('doc_text', ()), 'comment'
    if mode == 'doc_separator':
        if char == ' ':
            return state, 'docpunct'
        if char == '-':
            return ('doc_after_dash', ()), 'docpunct'
        return ('doc_text', ()), 'comment'
    if mode == 'doc_after_dash':
        if char == ' ':
            return state, 'docpunct'
        return ('doc_text', ()), 'comment'
    if mode == 'doc_text':
        # GitHub's Ballerina grammar leaves inline backtick code comment-colored.
        return state, 'comment'
    if mode == 'quoted':
        if char == '\\':
            return ('escape', stack), 'esc'
        if char == '"':
            return ('code', stack), 'end'
        return state, 'str'
    if mode == 'escape':
        if char == 'u':
            return ('unicode_open', stack), 'esc'
        return ('quoted', stack), 'esc'
    if mode == 'unicode_open':
        if char == '{':
            return ('unicode_hex', stack), 'esc'
        return step(('quoted', stack), char)
    if mode == 'unicode_hex':
        if char in HEX:
            return state, 'esc'
        if char == '}':
            return ('quoted', stack), 'esc'
        # Incomplete/invalid escapes must still permit a closing double quote.
        return step(('quoted', stack), char)
    if mode == 'dollar':
        if char == '{':
            return ('code', stack[:-1] + (0,)), 'str'
        return step(('template', stack), char)
    if mode == 'template':
        if char == '`':
            return ('code', stack[:-1]), 'str'
        return state, 'str'
    assert mode == 'code', state
    if char == '"':
        return ('quoted', stack), 'str'
    if char == '#':
        return ('doc_lead', ()), 'comment'
    if char == '`':
        if len(stack) == MAX_TEMPLATE_DEPTH:
            return ('overflow', ()), 'overflow'
        return ('template', stack + (-1,)), 'str'
    if stack and char == '{':
        if stack[-1] == MAX_BRACE_DEPTH:
            return ('overflow', ()), 'overflow'
        return ('code', stack[:-1] + (stack[-1] + 1,)), 'plain'
    if stack and char == '}':
        if stack[-1] == 0:
            return ('template', stack[:-1] + (-1,)), 'str'
        return ('code', stack[:-1] + (stack[-1] - 1,)), 'plain'
    return state, 'plain'


def lexical_rules(rules):
    """Enumerate the bounded state graph; one forward lookup carries its state."""
    ids = {ROOT_STATE: 0}
    queue = deque([ROOT_STATE])
    previous = {}
    rows = {}
    special = {}

    def output(char, state, role):
        if state not in ids:
            ids[state] = len(ids)
            queue.append(state)
        if state == ROOT_STATE and role == 'plain':
            return rules.glyph(char)
        name = rules.variant(char, f'lx{ids[state]}_{role}', role)
        previous.setdefault(state, set()).add(name)
        return name

    while queue:
        state = queue.popleft()
        rows[state] = [output(char, *step(state, char)) for char in ASCII]
        mode, stack = state
        if mode == 'code':
            special[state] = ('/', '/', output('/', ('comment', ()), 'comment'))
        elif mode == 'template':
            special[state] = ('$', '{', output('$', ('dollar', stack), 'str'))

    for state, targets in rows.items():
        index = ids[state]
        rules.lines.append(f"lookup lex_step{index} {{ sub @base by [{' '.join(targets)}]; }} lex_step{index};")
        if state in special:
            char, _, target = special[state]
            rules.lines.append(f'lookup lex_special{index} {{ sub {rules.glyph(char)} by {target}; }} lex_special{index};')
        if state != ROOT_STATE:
            rules.lines.append(f"@lex_state{index} = [{' '.join(sorted(previous[state]))}];")

    # Context-specific transitions must precede the no-context root fallback.
    clauses = []
    for state in [s for s in rows if s != ROOT_STATE] + [ROOT_STATE]:
        index = ids[state]
        context = '' if state == ROOT_STATE else f'@lex_state{index} '
        if state in special:
            char, ahead, _ = special[state]
            clauses.append(f"sub {context}{rules.glyph(char)}' lookup lex_special{index} {rules.glyph(ahead)};")
        clauses.append(f"sub {context}@base' lookup lex_step{index};")
    rules.lines.append('lookup lexical useExtension {\n' + '\n'.join(clauses) + '\n} lexical;')
    rules.normalize('normalize_lexical', dict(rules.variants))
    return ['lexical', 'normalize_lexical']


def number_rules(rules):
    """Color valid literal forms; this is not numeric-literal validation."""
    states = ('int', 'fraction', 'exp_start', 'exp_sign', 'exp', 'suffix',
              'hex_zero', 'hex_prefix', 'hex_int', 'hex_fraction',
              'hex_exp_start', 'hex_exp_sign', 'hex_exp')
    start = set(rules.variants)
    all_numbers = []
    for state in states:
        names = [rules.variant(c, f'n_{state}', 'num') for c in ASCII]
        all_numbers.extend(names)
        rules.lines.append(f"@n_{state} = [{' '.join(names)}];")
        rules.lines.append(f'lookup to_n_{state} {{ sub @base by @n_{state}; }} to_n_{state};')
    g = rules.glyph
    cls = lambda chars: '[' + ' '.join(g(c) for c in chars) + ']'
    digit, hexdigit = cls(string.digits), cls(HEX)
    sign, suffix = cls('+-'), cls('dDfF')
    rules.lines.append(f"@number_ident = [@ident {' '.join(all_numbers)}];")
    lines = []

    def consume(before, chars, target, ahead=''):
        lines.append(f"sub {before} {chars}' lookup to_n_{target} {ahead};")

    for state in ('int', 'fraction', 'exp'):
        consume(f'@n_{state}', digit, state)
    consume('@n_int', g('.'), 'fraction', digit)
    for state in ('int', 'fraction'):
        consume(f'@n_{state}', cls('eE'), 'exp_start', digit)
        consume(f'@n_{state}', cls('eE'), 'exp_start', f'{sign} {digit}')
    consume('@n_exp_start', sign, 'exp_sign')
    consume('[@n_exp_start @n_exp_sign]', digit, 'exp')
    lines.append(f"ignore sub [@n_int @n_fraction @n_exp] {suffix}' @ident;")
    consume('[@n_int @n_fraction @n_exp]', suffix, 'suffix')

    consume('@n_hex_zero', cls('xX'), 'hex_prefix')
    consume('[@n_hex_prefix @n_hex_int]', hexdigit, 'hex_int')
    consume('[@n_hex_prefix @n_hex_int]', g('.'), 'hex_fraction', hexdigit)
    consume('@n_hex_fraction', hexdigit, 'hex_fraction')
    for state in ('hex_int', 'hex_fraction'):
        consume(f'@n_{state}', cls('pP'), 'hex_exp_start', digit)
        consume(f'@n_{state}', cls('pP'), 'hex_exp_start', f'{sign} {digit}')
    consume('@n_hex_exp_start', sign, 'hex_exp_sign')
    consume('[@n_hex_exp_start @n_hex_exp_sign @n_hex_exp]', digit, 'hex_exp')

    # Start rules come after continuation rules. Reject identifiers and range dots.
    lines.append(f"ignore sub @number_ident {digit}';")
    consume('', g('0'), 'hex_zero', f'{cls("xX")} {hexdigit}')
    consume('', g('0'), 'hex_zero', f'{cls("xX")} {g(".")} {hexdigit}')
    consume('', digit, 'int')
    lines.append(f"ignore sub [@number_ident {g('.')} ] {g('.')}';")
    consume('', g('.'), 'fraction', digit)
    rules.lines.append('lookup numbers useExtension {\n' + '\n'.join(lines) + '\n} numbers;')
    rules.normalize('normalize_numbers', {k: v for k, v in rules.variants.items() if k not in start})
    return ['numbers', 'normalize_numbers']
