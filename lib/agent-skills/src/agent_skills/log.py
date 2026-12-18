# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

"""Log to stderr in the format of lib/sh/log.sh."""

from __future__ import annotations

import logging
import os
import sys

LOG_FORMAT = "[%(asctime)s] %(display_level)s: %(message)s"
LOG_DATE_FORMAT = "%Y-%m-%dT%H:%M:%S%z"
JOURNAL_FORMAT = "%(display_level)s: %(message)s"
LEVEL_NAMES = {
    logging.CRITICAL: "CRIT",
    logging.ERROR: "ERR",
    logging.WARNING: "WARNING",
    logging.INFO: "INFO",
    logging.DEBUG: "DEBUG",
}
JOURNAL_PRIORITIES = {
    logging.CRITICAL: 2,
    logging.ERROR: 3,
    logging.WARNING: 4,
    logging.INFO: 6,
    logging.DEBUG: 7,
}
LEVEL_COLORS = {
    logging.CRITICAL: "31",
    logging.ERROR: "31",
    logging.WARNING: "33",
    logging.INFO: "34",
    logging.DEBUG: "90",
}


class _Formatter(logging.Formatter):
    """Render the severity as log.sh does, optionally coloured or journald."""

    def __init__(self, *, journal: bool, color: bool) -> None:
        """Choose the journald priority prefix or the timestamped line."""
        if journal:
            super().__init__(JOURNAL_FORMAT)
        else:
            super().__init__(LOG_FORMAT, datefmt=LOG_DATE_FORMAT)
        self.journal = journal
        self.color = color

    def format(self, record: logging.LogRecord) -> str:
        """Format one record.

        Returns:
            The line to write to stderr.
        """
        name = LEVEL_NAMES.get(record.levelno, record.levelname)
        if self.journal:
            priority = JOURNAL_PRIORITIES.get(record.levelno, 6)
            record.display_level = f"<{priority}>{name}"
        elif self.color:
            code = LEVEL_COLORS.get(record.levelno, "0")
            record.display_level = f"\033[{code}m{name}\033[0m"
        else:
            record.display_level = name
        line = super().format(record)
        if self.color and not self.journal:
            line = line.replace("[", "\033[90m[", 1).replace(
                "]", "]\033[0m", 1
            )
        return line


def _is_journal_stream(fd: int) -> bool:
    """Return whether fd is the journal socket named by JOURNAL_STREAM.

    Returns:
        Whether fd matches the device and inode in JOURNAL_STREAM.
    """
    journal_stream = os.environ.get("JOURNAL_STREAM")
    if journal_stream is None:
        return False
    try:
        device, inode = (int(part) for part in journal_stream.split(":", 1))
        stat = os.fstat(fd)
    except (OSError, ValueError):
        return False
    return (stat.st_dev, stat.st_ino) == (device, inode)


def configure_logging() -> None:
    """Install the stderr handler; LOG_SYSTEMD=0/1 overrides detection."""
    handler = logging.StreamHandler(sys.stderr)
    forced = os.environ.get("LOG_SYSTEMD")
    if forced in {"0", "1"}:
        journal = forced == "1"
    else:
        journal = _is_journal_stream(handler.stream.fileno())
    color = (
        not journal
        and handler.stream.isatty()
        and not os.environ.get("NO_COLOR")
    )
    handler.setFormatter(_Formatter(journal=journal, color=color))
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
