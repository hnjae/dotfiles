// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 KIM Hyunjae

const MAX_DETAIL = 56;

function trimFraction(value: string): string {
  return value.replace(/\.0$/, "");
}

function compact(value: number, unit: string): string {
  const digits = value < 100 ? 1 : 0;
  return `${trimFraction(value.toFixed(digits))}${unit}`;
}

export function compactNumber(value: number): string {
  if (!Number.isFinite(value) || value <= 0) return "0";
  if (value < 1_000) return String(Math.round(value));
  if (value < 1_000_000) return compact(value / 1_000, "k");
  return compact(value / 1_000_000, "m");
}

export function formatDuration(milliseconds: number): string {
  const total = Math.max(0, Math.floor(milliseconds / 1_000));
  if (total < 60) return `${total}s`;
  const minutes = Math.floor(total / 60);
  const seconds = total % 60;
  if (minutes < 60)
    return seconds === 0 ? `${minutes}m` : `${minutes}m ${seconds}s`;
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  return rest === 0 ? `${hours}h` : `${hours}h ${rest}m`;
}

export function firstLine(value: string): string {
  return value.split(/\r?\n/, 1)[0]?.trim() ?? "";
}

export function basename(value: string): string {
  const trimmed = value.replace(/[\\/]+$/, "");
  const parts = trimmed.split(/[\\/]/);
  return parts[parts.length - 1] || trimmed;
}

export function clip(value: string, max = MAX_DETAIL): string {
  const single = value.replace(/\s+/g, " ").trim();
  return single.length > max ? `${single.slice(0, max - 1)}…` : single;
}

function record(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};
}

function text(value: unknown): string | undefined {
  return typeof value === "string" && value.trim() ? value.trim() : undefined;
}

function host(value: string | undefined): string | undefined {
  if (!value) return undefined;
  try {
    return new URL(value).host;
  } catch {
    return undefined;
  }
}

export function describeTool(name: string, input: unknown): string {
  const args = record(input);
  const path = text(args.path) ?? text(args.filePath) ?? text(args.file_path);
  const pattern = text(args.pattern);
  const command = text(args.command);
  const query = text(args.query);
  const url = text(args.url);
  const description = text(args.description);

  switch (name) {
    case "read":
      return `Reading ${path ? basename(path) : "a file"}`;
    case "glob":
      return pattern ? `Finding ${clip(pattern)}` : "Finding files";
    case "grep":
      return pattern ? `Searching for ${clip(pattern)}` : "Searching";
    case "edit":
      return `Editing ${path ? basename(path) : "a file"}`;
    case "write":
      return `Writing ${path ? basename(path) : "a file"}`;
    case "patch":
      return "Patching files";
    case "shell":
    case "bash":
      return command
        ? `Running ${clip(firstLine(command))}`
        : "Running a command";
    case "webfetch":
      return `Fetching ${host(url) ?? "a URL"}`;
    case "websearch":
      return query
        ? `Searching the web for ${clip(query)}`
        : "Searching the web";
    case "subagent":
    case "task":
      return description
        ? `Waiting for agent: ${clip(description, 40)}`
        : "Waiting for an agent";
    case "question":
      return "Asking a question";
    case "skill":
      return "Loading a skill";
    case "execute":
      return "Running code";
    case "generate_image":
      return "Generating an image";
    default:
      return `Running ${clip(name)}`;
  }
}
