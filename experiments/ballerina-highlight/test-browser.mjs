import assert from "node:assert/strict";
import { mkdtemp, readFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { chromium } from "@playwright/test";

const output = await mkdtemp(join(tmpdir(), "ballerina-highlight-"));
const browser = await chromium.launch({ headless: true });
try {
	const page = await browser.newPage({
		viewport: { width: 1200, height: 1000 },
	});
	const errors = [];
	page.on("pageerror", (error) => errors.push(error.message));
	page.on("console", (message) => {
		if (message.type() === "error") errors.push(message.text());
	});
	await page.goto(new URL("./index.html", import.meta.url).href);
	await page.evaluate(() => document.fonts.ready);
	const state = await page.evaluate(() => ({
		fontLoaded: [...document.fonts].some(
			(font) =>
				font.family === "Ballerina Highlight" && font.status === "loaded",
		),
		scripts: document.scripts.length,
		textareas: document.querySelectorAll("textarea").length,
	}));
	assert.deepEqual(state, { fontLoaded: true, scripts: 0, textareas: 1 });
	await page.screenshot({ path: join(output, "desktop.png"), fullPage: true });
	const editor = page.getByRole("textbox", { name: "main.bal" });
	const source = [
		"public function main() {",
		'    string s = "check // return";',
		"    // check return 42",
		"    int checkResult2 = 42;",
		"}",
	].join("\n");
	await editor.fill(source);
	await editor.press("End");
	await editor.pressSequentially(" // typed");
	assert.equal(await editor.inputValue(), `${source} // typed`);
	await page.screenshot({ path: join(output, "edited.png"), fullPage: true });
	await page.setViewportSize({ width: 390, height: 844 });
	await page.screenshot({ path: join(output, "mobile.png"), fullPage: true });
	assert.ok(
		await page.evaluate(
			() => document.documentElement.scrollWidth <= window.innerWidth,
		),
		"The page should fit the mobile viewport",
	);
	await page.setViewportSize({ width: 1200, height: 1000 });
	const documentation = await readFile(
		new URL("./fixtures/documentation.bal", import.meta.url),
		"utf8",
	);
	await editor.fill(documentation);
	assert.equal(await editor.inputValue(), documentation);
	await page.screenshot({
		path: join(output, "documentation.png"),
		fullPage: true,
	});
	assert.deepEqual(errors, []);
	console.log(`Browser smoke checks passed. Screenshots: ${output}`);
} finally {
	await browser.close();
}
