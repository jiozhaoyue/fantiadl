# Logging Guidelines

> How logging is done in this project.

---

## Overview

No `logging` module — output is **console-only** via the single funnel
`FantiaDownloader.output()`. `quiet=True` silences everything except
`generate_report()` and fatal `sys.exit` messages.

---

## Output Levels

`output(text, level=None)` where `level` is one of:

- **`"detail"`** — per-file/per-content lines (suppressed when
  `--per-post-output summary`).
- **`"summary"`** (or untyped) — one-line-per-post summaries, headers,
  status lines that always print unless `--quiet`.

```python
def output(self, output, level=None):
    if self.per_post_output == "summary" and level == "detail":
        return
    if not self.quiet:
        sys.stdout.write(output.encode(sys.stdout.encoding, errors="backslashreplace").decode(sys.stdout.encoding))
        sys.stdout.flush()
```

---

## Structured Logging

- **No structured/JSON logs.** Human-readable console lines with
  bracketed tags: `[SLEEP]`, `[RATE LIMIT]`, `[NETWORK ERROR]`, `[ERROR]`.
- Progress bars use `\r` + unicode blocks (e.g. `\r|████| 45%`).
- `generate_report()` prints a fixed-width table (bare `print`) — this is the
  one deliberate exception to the `self.output()` funnel.

---

## What to Log

- Per-post decisions: skipped (already complete), re-checking, new content
  found, all marked `level="detail"`.
- Errors with `traceback.print_exc()` in batch loops for diagnosability.
- Fatal errors to `sys.stderr` via `sys.exit("Error: ...")`.

## What NOT to Log

- **Never log the session cookie** (`_session_id`) or cookies.txt contents.
- Never log full request URLs containing tokens/query secrets (log path only).
- Never write to files other than the download targets; no debug log files.


<!-- Important events to log -->

(To be filled by the team)

---

## What NOT to Log

<!-- Sensitive data, PII, secrets -->

(To be filled by the team)
