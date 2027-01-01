#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Reusable interactive prompt helpers for fantiadl.

These helpers respect a global "non-interactive" switch so the tool can run
unattended (CI, cron, npm-spawned shells) without blocking on stdin.
"""

import sys
import threading

from . import i18n

_lock = threading.Lock()

_non_interactive = False


def set_non_interactive(value):
    """Enable or disable non-interactive mode globally.

    When enabled, every ask*() returns the provided default immediately
    without reading from stdin.
    """
    global _non_interactive
    _non_interactive = bool(value)


def is_non_interactive():
    """Return True if prompts should not block on user input."""
    return _non_interactive


def _stdin_is_usable():
    """Heuristic check that reading from stdin would not immediately EOF/error."""
    try:
        if sys.stdin is None:
            return False
        if sys.stdin.closed:
            return False
        is_tty = getattr(sys.stdin, "isatty", None)
        if callable(is_tty) and not sys.stdin.isatty():
            # Piped stdin (e.g. `fantiadl < urls.txt`) — treat as non-interactive
            # because there is no human at the other end.
            return False
        return True
    except Exception:
        return False


def ask(prompt, default=True, allow_empty=True):
    """Ask the user a yes/no question.

    Returns True for yes, False for no. When non-interactive mode is on or
    stdin is not usable, the default is returned immediately.

    prompt: shown to the user, should not include the trailing [y/n] hint.
    default: boolean returned for empty input / non-interactive runs.
    allow_empty: if True, pressing Enter accepts the default. If False, the
        user must answer explicitly (non-interactive runs still fall back to
        default to avoid infinite re-prompts).
    """
    if _non_interactive or not _stdin_is_usable():
        return default

    hint = "[Y/n]" if default else "[y/N]"
    full_prompt = "{} {} ".format(prompt, hint)

    with _lock:
        while True:
            try:
                sys.stdout.write(full_prompt)
                sys.stdout.flush()
                raw = sys.stdin.readline()
            except (EOFError, OSError, KeyboardInterrupt):
                sys.stdout.write("\n")
                return default
            if raw == "":
                # EOF (e.g. shell redirected /dev/null)
                return default
            answer = raw.strip().lower()
            if answer == "":
                if allow_empty:
                    return default
                continue
            if answer in ("y", "yes", "on", "1", "true"):
                return True
            if answer in ("n", "no", "off", "0", "false"):
                return False
            sys.stdout.write(i18n.t("prompt_yes_no_invalid"))
