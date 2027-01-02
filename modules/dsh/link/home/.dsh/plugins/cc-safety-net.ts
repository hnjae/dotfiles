// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 KIM Hyunjae

/**
 * cc-safety-net's own dsh plugin, loaded from the package on PATH.
 *
 * `cc-safety-net install --deepseek-harness` would instead download a second
 * copy from npm, and only into the web profile.
 */
import { accessSync, constants, realpathSync } from "node:fs";
import { delimiter, join } from "node:path";
import { pathToFileURL } from "node:url";

function findExecutable(name: string): string {
  for (const dir of (process.env.PATH ?? "").split(delimiter)) {
    if (!dir) continue;
    const path = join(dir, name);
    try {
      accessSync(path, constants.X_OK);
      return realpathSync(path);
    } catch {}
  }
  throw new Error(`${name} is not on PATH; tool calls are not checked`);
}

// The executable is `dist/bin/cc-safety-net.js`.
const entry = new URL(
  "../deepseek-harness/index.js",
  pathToFileURL(findExecutable("cc-safety-net")),
);

export default (await import(entry.href)).default;
