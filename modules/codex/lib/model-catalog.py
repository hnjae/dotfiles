#!/usr/bin/env python3

# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

"""Regenerate model-catalog.json from the LiteLLM proxy.

Codex can read a catalog from the proxy itself (`model_catalog_url`), but
LiteLLM serves fallback metadata there for every model Codex does not ship:
no reasoning efforts and no `apply_patch` tool.
"""

from __future__ import annotations

import json
import os
import sys
import tomllib
import urllib.error
import urllib.request
from operator import itemgetter
from pathlib import Path
from typing import NoReturn
from urllib.parse import urljoin

ROOT = Path(__file__).resolve().parents[1] / "link/home/.codex"
CATALOG = ROOT / "model-catalog.json"
CONFIG = ROOT / "config.toml"
KEY_FILE = (
    Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    / "secrets/litellm/api-keys/coding-agents"
)
# Proxy-side single-shot helpers, not models to pick for a coding session.
HIDDEN_PREFIX = "local/oneshot-"
DEFAULT_EFFORT = "high"
EFFORT_DESCRIPTIONS = {
    "none": "No reasoning",
    "minimal": "Shortest reasoning",
    "low": "Minimize reasoning compute for simpler tasks",
    "medium": "Balance reasoning quality with token usage and latency",
    "high": "Greater reasoning depth for complex problems",
    "xhigh": "Extra reasoning depth for complex problems",
    "max": "Maximum reasoning depth",
}


def fail(message: str) -> NoReturn:
    """Print an error message and exit with status 1."""
    print(f"error: {message}", file=sys.stderr)
    sys.exit(1)


def fetch_groups() -> list[dict]:
    """Fetch the proxy's model groups.

    Returns:
        The model groups visible to the coding-agents key.
    """
    config = tomllib.loads(CONFIG.read_text(encoding="utf-8"))
    base_url = config["model_providers"]["litellm"]["base_url"]
    # Lives at the origin root, outside the versioned API.
    url = urljoin(base_url, "/model_group/info")
    try:
        key = KEY_FILE.read_text(encoding="utf-8").strip()
    except OSError as err:
        fail(f"cannot read the LiteLLM key: {err}")
    # Audited open call: the url comes from this repository's config.toml.
    request = urllib.request.Request(  # ruff: ignore[suspicious-url-open-usage]
        url, headers={"Authorization": f"Bearer {key}"}
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:  # ruff: ignore[suspicious-url-open-usage]
            return json.load(response)["data"]
    except urllib.error.HTTPError as err:
        fail(f"GET {url} failed with HTTP {err.code}")
    except urllib.error.URLError as err:
        fail(f"GET {url} failed: {err.reason}")


def build_entry(group: dict, priority: int) -> dict:
    """Build the catalog entry for one model group.

    Returns:
        The catalog entry.
    """
    efforts = group.get("supported_reasoning_efforts") or []
    entry = {
        "slug": group["model_group"],
        "display_name": group["model_group"],
        "supported_reasoning_levels": [
            {
                "effort": effort,
                "description": EFFORT_DESCRIPTIONS.get(effort, ""),
            }
            for effort in efforts
        ],
        "shell_type": "shell_command",
        "visibility": "list",
        "supported_in_api": True,
        "priority": priority,
        "support_verbosity": False,
        "input_modalities": ["text", "image"]
        if group.get("supports_vision")
        else ["text"],
        "truncation_policy": {"mode": "tokens", "limit": 10_000},
        "experimental_supported_tools": [],
        "apply_patch_tool_type": "freeform",
        # Codex rejects an entry without this field; the prompt itself comes
        # from `model_instructions_file`.
        "base_instructions": "",
    }
    if DEFAULT_EFFORT in efforts:
        entry["default_reasoning_level"] = DEFAULT_EFFORT
    # LiteLLM's `max_tokens` counts input plus output, so it only stands in
    # when `max_input_tokens` is absent.
    window = group.get("max_input_tokens") or group.get("max_tokens")
    if window:
        entry["context_window"] = int(window)
    return entry


def main() -> None:
    """Write the catalog and summarize its models."""
    groups = sorted(
        (
            group
            for group in fetch_groups()
            if group.get("mode") == "chat"
            and not group["model_group"].startswith(HIDDEN_PREFIX)
        ),
        key=itemgetter("model_group"),
    )
    if not groups:
        fail("the proxy lists no chat model; keeping the current catalog")
    models = [build_entry(group, i) for i, group in enumerate(groups)]
    CATALOG.write_text(
        json.dumps({"models": models}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    for model in models:
        efforts = [
            level["effort"] for level in model["supported_reasoning_levels"]
        ]
        print(
            f"{model['slug']}: context {model.get('context_window', 'unknown')}, "
            f"efforts {', '.join(efforts) or 'unknown'}"
        )


if __name__ == "__main__":
    main()
