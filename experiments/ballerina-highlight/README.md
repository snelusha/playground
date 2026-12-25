# Ballerina Highlight — feasibility prototype

A **throwaway, rule-based color-font experiment**, based on JetBrains Mono 2.304 with GitHub Light syntax colors. This is not a complete Ballerina highlighter or a production font.

## Try it

Open `index.html` in a modern browser. Keep `BallerinaHighlight-Regular.woff2` beside it. The HTML has one native textarea and **no JavaScript**. Font downloads are linked below the editor.

Alternatively, serve this directory:

```sh
python3 -m http.server 8080 --directory experiments/ballerina-highlight
```

Then visit <http://localhost:8080>.

Deliverables:

- `index.html`: self-contained markup and CSS; the font is a separate local asset.
- `BallerinaHighlight-Regular.woff2`: browser font (about 148 KiB for v0.5).
- `BallerinaHighlight-Regular.ttf`: installable font; desktop application compatibility is not established.
- `build.py`: font generation, palette, keywords, and callable-name rules.
- `syntax_rules.py`: bounded lexical-state and numeric-rule compiler; runs only at build time.
- `test_font.py` / `test_syntax.py`: HarfBuzz shaping checks, including explicitly documented unsupported cases.
- `test-editing.mjs`: pixel comparisons between real keystrokes and fresh text rendering.
- `vendor/`: unmodified JetBrains Mono Regular and its SIL Open Font License.

## What works in the tested scope

- Ballerina keyword and primitive-type spellings; booleans and null.
- ASCII identifier boundaries: `check` colors, `checkResult2` does not.
- Double-quoted ASCII strings, with blue escape sequences (`\n`, `\t`, `\r`, `\"`, `\\`, `\u{1F600}`) distinct from dark-blue string text. Closing quotes recover correctly after incomplete Unicode escapes.
- Same-line backtick templates: text is string-colored, `${…}` contains normally highlighted code, and quoted strings inside an interpolation do not terminate it at a literal `}`. Up to **two nested template levels and four brace levels per interpolation** are supported.
- `//` comments and `#` documentation prose stay gray. Documentation `+`/`-` markers are red; parameter and `return` labels use the foreground. Inline backtick code stays gray, matching the official Ballerina grammar's treatment, rather than becoming executable code.
- Decimal fractions (`.5`, `1.25`), decimal exponents (`1.25e-3`), `d`/`D`/`f`/`F` suffixes, hexadecimal integers (`0xCAFE`), and hexadecimal fractions/exponents (`0x1.fp+2`). Exponent signs are part of the number; ordinary subtraction and range dots remain separate.
- ASCII function names before `(` (including intervening spaces): `io:println()`, `obj.method()`, and `function main()`. Strings/comments and classified keywords retain their own colors.
- One glyph per character with the base font's fixed advance; no word ligatures.

Palette, verified against Shiki 4.0.2's official `github-light`: keywords/operators `#d73a49`, strings `#032f62`, comments `#6a737d`, numbers/constants/types/escapes `#005cc5`, functions `#6f42c1`; foreground `#24292e` on white. This matches the theme colors, not every semantic classification in its TextMate grammar. Ordinary identifiers remain foreground-colored.

## How it works

The build makes color variants of printable ASCII glyphs. OpenType GSUB rules in the normally enabled `ccmp` feature select those variants. A forward contextual lookup carries a **bounded lexical state** through intermediate glyphs: strings/escapes, template frames and interpolation brace depth, comments, and documentation labels. A normalization pass maps those states back to visual roles (or ordinary glyphs for embedded code), after which keyword and numeric lookups can classify code without recoloring literal text. Numeric states distinguish decimal/hexadecimal fractions, exponents, and suffixes. Increasing the stack limits would increase the state/glyph count, so they are intentionally fixed. Reverse contextual lookups walk left from `(` through optional spaces and an ASCII identifier to color a function name, stopping at module/member separators. COLRv0/CPAL supplies the colors.

Before coloring, a contextual identity substitution matches adjacent printable ASCII characters. Although it leaves the glyphs unchanged, it tells HarfBuzz those boundaries are **unsafe to break**. This prevents Chromium's incremental text shaping from retaining stale colors or treating a newly typed suffix as a separate word (for example, coloring `in` inside `strin`). The complete dependent ASCII run can then be reshaped after an edit. This deliberately trades incremental reuse for correctness; very long lines may be more expensive to edit.

This is hand-authored lexical behavior, **not** a generic compiler for TextMate or arbitrary regex grammars. There is no gpu-lexer, model, GPU requirement, tokenizer script, overlay, or generated HTML span per token. Original programming ligature/positioning features are removed from the derivative to avoid interference with these rules.

## Known limits

- **ASCII and spaces only for state propagation.** A tab, non-ASCII character, fallback font, or shaping-run split can interrupt a string/comment. For example, `// café check` can incorrectly color `check` as a keyword. This failure is recorded in a test rather than hidden.
- Non-ASCII identifier glyphs are considered for simple keyword boundaries, but Unicode/escaped identifiers are not fully supported.
- **No context across separately shaped runs.** The demo disables soft wrapping (`wrap="off"`) and scrolls horizontally. This reduces, but does not eliminate, browser shaping boundaries. It does not make multiline constructs work.
- **Bounded templates, not a parser stack.** Opening a third nested template or a fifth nested brace inside an interpolation makes the rest of that ASCII line neutral-colored. This avoids a misleading guess about where to resume. Newlines reset state. Multiline templates/interpolations are not supported.
- Backslashes are literal in Ballerina backtick text, unlike double-quoted string escapes. Use interpolation (for example, `` ${"`"} ``) for a literal backtick.
- XML/regex-specific internal syntax, documentation reference links/fenced-code parsing, and escaped documentation identifiers are not implemented. Backtick text is treated generically, not parsed as XML or regex.
- Literal coloring follows Ballerina's lexical forms but does not validate suffix combinations, leading zeros, Unicode scalar ranges, or malformed escapes. Some valid numeric forms are deliberately colored more completely than the current Shiki Ballerina grammar.
- Keywords and function names are classified lexically, not according to parser/semantic context. An ASCII identifier before `(` is treated as a function name; this is not full call/declaration analysis. Module qualifiers remain ordinary foreground text.
- Color-font support and shaping behavior differ between applications. Only Chromium was browser-tested for this prototype; Safari, Firefox, and installed desktop usage remain unverified.
- Incorrect or incomplete code may produce misleading colors. This cannot validate Ballerina code.
- Changing text color in ordinary CSS does not override the embedded colored glyphs. A production design could expose configurable palettes.

## Rebuild and check

Python dependencies are isolated; no frontend dependencies or workspace configuration are changed.

```sh
python3 -m venv /tmp/ballerina-font-venv
/tmp/ballerina-font-venv/bin/pip install -r experiments/ballerina-highlight/requirements.txt
/tmp/ballerina-font-venv/bin/python experiments/ballerina-highlight/build.py
/tmp/ballerina-font-venv/bin/python -m unittest discover -s experiments/ballerina-highlight -p 'test_*.py' -v
```

The build also writes ignored `generated.fea` for inspecting the actual OpenType rules. The base font is vendored, so rebuilding does not fetch mutable upstream data.

Browser smoke check (using this repository's existing Playwright dependency):

```sh
bun experiments/ballerina-highlight/test-browser.mjs
```

The smoke check verifies local font loading, native editing, no scripts, and mobile page width; it saves desktop/mobile screenshots in a temporary directory for visual review.

Editing regression (Chromium):

```sh
bun experiments/ballerina-highlight/test-editing.mjs
```

This compares pixels between native keystrokes and a freshly created textarea containing identical text. It covers typing each character, backspacing, changing quotes/comment/documentation openers in the middle, identifier boundaries, function-call parentheses and spacing, template/interpolation delimiters, nested templates, documentation labels, numeric exponents, Unicode escapes, multiline edits, and undo/redo. The original font fails at `strin`; the corrected font passes. Only the caret and non-text chrome are excluded from comparison. This establishes consistency with fresh shaping, not correctness of every Ballerina construct; the separate shaping tests check expected token roles.

Some color transitions are intentional: typing `in` and then extending it to `int` changes a keyword into a type. The regression targets history-dependent rendering of **identical text**, not those legitimate changes.

## References and licensing

- [JetBrains Mono 2.304](https://github.com/JetBrains/JetBrainsMono/tree/v2.304), [original Regular TTF](https://github.com/JetBrains/JetBrainsMono/blob/v2.304/fonts/ttf/JetBrainsMono-Regular.ttf). Distributed under the SIL OFL 1.1 in `vendor/OFL.txt`. The derivative is renamed **Ballerina Highlight Prototype**, preserves original copyright/license name records, and is distributed under the same OFL. Ship the OFL with either generated font.
- [Official Ballerina highlighting grammar](https://github.com/ballerina-platform/ballerina-grammar/blob/master/syntaxes/ballerina.tmLanguage): reference only, not compiled or copied into this build.
- [Ballerina lexer terminal spellings](https://github.com/ballerina-platform/ballerina-lang/blob/master/compiler/ballerina-parser/src/main/java/io/ballerina/compiler/internal/parser/LexerTerminals.java): reference for the curated keyword/type lists. The snapshot lists in `build.py` exclude BFM-only terminals; not a promise of completeness for every Ballerina version.
- [`cli/templates/lib.bal` on GitHub](https://github.com/ballerina-nutcracker/ballerina/blob/main/cli/templates/lib.bal): documentation regression example supplied by the user and stored in `fixtures/documentation.bal`. Browser smoke checks save `documentation.png` for visual review. Its documentation labels and same-line string interpolation are now supported; this is not a claim of full-file semantic parity with GitHub. GitHub's current live colors also differ from the pinned Shiki `github-light` palette used here.
- [Ballerina specification](https://github.com/ballerina-platform/ballerina-spec/blob/master/lang/spec.html): lexical behavior reference.

## Prototype checklist

- [x] Generate renamed JetBrains Mono derivative with GitHub Light color tables.
- [x] Demonstrate font-only highlighting in one native textarea.
- [x] Check keyword boundaries, strings, escapes, comments, advances, and line resets with HarfBuzz.
- [x] Inspect Chromium rendering and editing on desktop and mobile viewport sizes.
- [x] Document unsupported syntax and shaping limitations.
- [x] Reproduce incremental typing color jumps and verify the font-level context fix with pixel comparisons.
- [x] Add bounded same-line templates/interpolation with neutral overflow handling.
- [x] Style documentation labels while keeping prose and inline code comment-colored.
- [x] Color decimal/hexadecimal literals, exponents, suffixes, and quoted-string escapes.
- [x] Extend real-keystroke pixel comparisons to the new syntax.

Keeping or expanding this experiment into a production font is a separate design decision.
