// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 KIM Hyunjae

// Call cc-safety-net's command API for maki.
//
// Usage: node check.mjs <cc-safety-net executable> <json>
// json: { "commands": [{ "command": "...", "cwd": "/abs/path" }] }
//
// Prints one JSON decision and exits 0: the first deny, or {kind:"allow"}.
// The Lua plugin treats an error decision according to its fail mode.
//
// The API is located through the package the executable belongs to, so any
// install method that puts the cc-safety-net bin on PATH works (nix, bun).
// Only package.json's declared "./api" export is relied on, not dist layout.

import { readFileSync, realpathSync } from "node:fs";
import { dirname, join } from "node:path";
import { pathToFileURL } from "node:url";

function findApi(executable) {
	let dir = dirname(realpathSync(executable));
	for (;;) {
		const manifestPath = join(dir, "package.json");
		try {
			const manifest = JSON.parse(readFileSync(manifestPath, "utf8"));
			if (manifest.name === "cc-safety-net") {
				return join(dir, manifest.exports["./api"].import);
			}
		} catch (error) {
			if (error.code !== "ENOENT") {
				throw error;
			}
		}
		const parent = dirname(dir);
		if (parent === dir) {
			throw new Error(`no cc-safety-net package.json above ${executable}`);
		}
		dir = parent;
	}
}

try {
	const payload = JSON.parse(process.argv[3]);
	const { checkCommand } = await import(
		pathToFileURL(findApi(process.argv[2])).href
	);
	let decision = { kind: "allow" };
	for (const item of payload.commands) {
		const result = checkCommand({ command: item.command, cwd: item.cwd });
		if (result.kind === "deny") {
			decision = result;
			break;
		}
	}
	process.stdout.write(JSON.stringify(decision));
} catch (error) {
	process.stdout.write(
		JSON.stringify({ kind: "error", reason: String(error) }),
	);
}
