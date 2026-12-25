// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 KIM Hyunjae

import type { Plugin } from "@opencode/plugin";
import { spawn } from "node:child_process";
import { randomBytes } from "node:crypto";
import {
  accessSync,
  chmodSync,
  constants,
  mkdirSync,
  readFileSync,
  writeFileSync,
} from "node:fs";
import { homedir } from "node:os";
import { delimiter, join } from "node:path";

const HOST = "127.0.0.1";
const PORT = 5678;

function isExecutable(file: string): boolean {
  try {
    accessSync(file, constants.X_OK);
    return true;
  } catch {
    return false;
  }
}

function findBunx(): string | undefined {
  const local = join(homedir(), ".local", "bin", "bunx");
  if (isExecutable(local)) return local;
  for (const dir of (process.env.PATH ?? "").split(delimiter)) {
    if (!dir) continue;
    const candidate = join(dir, "bunx");
    if (isExecutable(candidate)) return candidate;
  }
  return undefined;
}

function stateDir(): string {
  const base = process.env.XDG_STATE_HOME ?? join(homedir(), ".local", "state");
  const dir = join(base, "violentmonkey-mcp");
  mkdirSync(dir, { recursive: true, mode: 0o700 });
  try {
    chmodSync(dir, 0o700);
  } catch {
    // Keep using an existing directory whose owner/permissions are already fixed.
  }
  return dir;
}

function loadToken(dir: string): string {
  const file = join(dir, "token");
  try {
    const token = readFileSync(file, "utf8").trim();
    if (token) return token;
  } catch {}
  const token = randomBytes(32).toString("base64url");
  try {
    writeFileSync(file, token, { mode: 0o600, flag: "wx" });
    return token;
  } catch {
    return readFileSync(file, "utf8").trim();
  }
}

async function isSharedServer(): Promise<boolean> {
  try {
    const health = await fetch(`http://${HOST}:${PORT}/health`, {
      signal: AbortSignal.timeout(1000),
    });
    if (!health.ok) return false;
    // The stdio bridge also serves /health but has no /mcp route.
    const mcp = await fetch(`http://${HOST}:${PORT}/mcp`, {
      signal: AbortSignal.timeout(1000),
    });
    return mcp.status === 401;
  } catch {
    return false;
  }
}

async function ensureServer(
  bunx: string,
): Promise<{ token: string } | undefined> {
  const dir = stateDir();
  const token = loadToken(dir);
  if (!(await isSharedServer())) {
    const child = spawn(
      bunx,
      [
        "@violentmonkey/mcp",
        "--transport",
        "http",
        "--host",
        HOST,
        "--port",
        String(PORT),
        "--pair-file",
        join(dir, "pairing"),
      ],
      {
        cwd: homedir(),
        detached: true,
        stdio: "ignore",
        env: { ...process.env, VM_MCP_TOKEN: token },
      },
    );
    child.on("error", () => {});
    child.unref();
    let ready = false;
    for (let i = 0; i < 50 && !ready; i++) {
      await new Promise((resolve) => setTimeout(resolve, 100));
      ready = await isSharedServer();
    }
    if (!ready) return undefined;
  }
  return { token };
}

// OpenCode starts a local MCP server per open directory unless the server
// speaks MCP 2026-07-28, which @violentmonkey/mcp does not. Its bridge can
// hold only one extension connection and fixed port, so launch it once in
// HTTP mode and point every directory at that shared server.
export default {
  id: "violentmonkey-mcp",
  async setup(ctx) {
    const bunx = findBunx();
    const server = bunx === undefined ? undefined : await ensureServer(bunx);
    await ctx.mcp.transform((editor) => {
      if (server === undefined) {
        editor.remove("violentmonkey");
        return;
      }
      editor.set("violentmonkey", {
        type: "remote",
        url: `http://${HOST}:${PORT}/mcp`,
        oauth: false,
        headers: { Authorization: `Bearer ${server.token}` },
      });
    });
  },
} satisfies Plugin.Plugin;
