// biome-ignore-all lint/suspicious/noTemplateCurlyInString: Fixtures contain literal Ballerina interpolation, not JavaScript interpolation.
import assert from "node:assert/strict";
import { mkdtemp, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { chromium } from "@playwright/test";

// Regression: partial reshaping used to color the suffix "in" in typed "strin".
// Compare actual keystrokes with fresh full-line shaping, not just DOM values.
const output = await mkdtemp(join(tmpdir(), "ballerina-editing-"));
const browser = await chromium.launch({ headless: true });
try {
	const context = await browser.newContext({
		viewport: { width: 1200, height: 1000 },
	});
	const edited = await context.newPage();
	const reference = await context.newPage();
	for (const page of [edited, reference]) {
		await page.goto(new URL("./index.html", import.meta.url).href);
		await page.evaluate(() => document.fonts.ready);
		// Exclude caret blinking, outlines, and textarea resize-handle rasterization
		// from the comparison. This does not change text shaping or font settings.
		await page.addStyleTag({
			content: "textarea { caret-color: transparent !important; }",
		});
		await page.locator("textarea").fill("");
	}
	const editor = edited.locator("textarea");
	let checks = 0;
	async function assertFreshRendering(label) {
		const value = await editor.inputValue();
		// Replace the reference node to avoid its own incremental shape history.
		await reference.locator("textarea").evaluate((node, text) => {
			const fresh = node.cloneNode();
			fresh.value = text;
			node.replaceWith(fresh);
		}, value);
		const images = [];
		for (const page of [edited, reference]) {
			const bounds = await page.locator("textarea").boundingBox();
			images.push(
				await page.screenshot({
					clip: {
						x: bounds.x + 10,
						y: bounds.y + 10,
						width: bounds.width - 20,
						height: 150,
					},
				}),
			);
		}
		if (!images[0].equals(images[1])) {
			await writeFile(join(output, "edited.png"), images[0]);
			await writeFile(join(output, "fresh.png"), images[1]);
		}
		assert.ok(
			images[0].equals(images[1]),
			`${label}: incremental rendering differs from fresh text ${JSON.stringify(value)}. Screenshots: ${output}`,
		);
		checks++;
	}
	const text =
		'string s = "check return // hello"; // public function return 123';
	for (const character of text) {
		await editor.pressSequentially(character);
		await assertFreshRendering("append character");
	}
	for (let i = 0; i < text.length; i++) {
		await editor.press("Backspace");
		await assertFreshRendering("backspace");
	}
	const call = 'io:println("check");';
	for (const character of call) {
		await editor.pressSequentially(character);
		await assertFreshRendering("type function call");
	}
	for (let i = 0; i < call.length; i++) {
		await editor.press("Backspace");
		await assertFreshRendering("backspace function call");
	}
	const documentation = '# + return - "hello" as string';
	for (const character of documentation) {
		await editor.pressSequentially(character);
		await assertFreshRendering("type documentation");
	}
	for (let i = 0; i < documentation.length; i++) {
		await editor.press("Backspace");
		await assertFreshRendering("backspace documentation");
	}
	for (const snippet of ["`${f(1e-2)}`", String.raw`"\u{41}"`, "0x1.fp+2"]) {
		for (const character of snippet) {
			await editor.pressSequentially(character);
			await assertFreshRendering("type template, escape, or numeric literal");
		}
		for (let i = 0; i < snippet.length; i++) {
			await editor.press("Backspace");
			await assertFreshRendering(
				"backspace template, escape, or numeric literal",
			);
		}
	}
	for (const [source, start, end, replacement] of [
		['string s = "check return";', 11, 12, ""],
		['string s = check return";', 11, 11, '"'],
		["// public function return 42", 0, 1, ""],
		["/ public function return 42", 0, 0, "/"],
		["int checkResult2 = 42;", 9, 16, ""],
		["int check = 42;", 9, 9, "Result2"],
		["io:println()", 10, 11, ""],
		["io:println", 10, 10, "("],
		["io:println ()", 10, 10, "  "],
		["# return string\npublic function hello() {}", 0, 1, ""],
		[" return string\npublic function hello() {}", 0, 0, "#"],
		['string s = "a"; check value;', 13, 13, "\\"],
	]) {
		await editor.fill(source);
		await editor.evaluate(
			(node, range) => node.setSelectionRange(...range),
			[start, end],
		);
		if (replacement) await editor.pressSequentially(replacement);
		else await editor.press("Backspace");
		await assertFreshRendering("edit in middle");
	}
	for (const [source, needle, replacement] of [
		["string s = `Hello ${name}`;", "${", ""],
		["string s = `Hello $name}`;", "$", "${"],
		['string s = `${f("}")} rest`;', '"}"', '"x"'],
		["string s = `${{value: 1}.value} rest`;", "{value: 1}", "name"],
		["string s = `${string `nested ${name}`} rest`;", "${name}", "plain"],
		["# + name - return string", "+", ""],
		["# name - return string", "# ", "# + "],
		["float n = 1.2e-3;", "e-", ""],
		["float n = 0x1.fp+2;", "p+", ""],
		[String.raw`string s = "\u{41} check";`, "}", ""],
	]) {
		await editor.fill(source);
		const start = source.indexOf(needle);
		assert.ok(start >= 0);
		await editor.evaluate(
			(node, range) => node.setSelectionRange(...range),
			[start, start + needle.length],
		);
		if (replacement) await editor.pressSequentially(replacement);
		else await editor.press("Backspace");
		await assertFreshRendering("edit new syntax in middle");
	}
	const multiline = '// check\nstring s = "return";\npublic function main() {}';
	await editor.fill(multiline);
	await editor.evaluate((node) => node.setSelectionRange(0, 0));
	await editor.press("Delete");
	assert.equal(await editor.inputValue(), multiline.slice(1));
	await assertFreshRendering("delete comment opener on first line");
	await editor.press("ControlOrMeta+z");
	assert.equal(await editor.inputValue(), multiline);
	await assertFreshRendering("undo comment deletion");
	await editor.press("ControlOrMeta+Shift+z");
	assert.equal(await editor.inputValue(), multiline.slice(1));
	await assertFreshRendering("redo comment deletion");
	await editor.press("Home");
	await editor.press("Enter");
	await assertFreshRendering("insert newline");
	await editor.press("Backspace");
	await assertFreshRendering("join lines");
	console.log(`Editing regression passed: ${checks} pixel comparisons.`);
} finally {
	await browser.close();
}
