# Error Handling

> How errors are handled in this project.

---

## Overview

Three-layer strategy:

1. **Network layer** (`_robust_request`, `perform_download`): retry loops with
   `max_retries` (0 = infinite), backoff, and app-level 429 handling that can
   prompt the user (`interactive_429_threshold`).
2. **Unit layer** (single download helpers): catch `Exception` → log via
   `self.output("[ERROR] ...")` → **return `False`** (boolean, not exception
   propagation).
3. **Batch layer** (fanclub loops): `except KeyboardInterrupt: raise` first,
   then `except Exception: output("... Skipping...") + traceback.print_exc()`
   and `continue` (or `raise` when not `continue_on_error`).

---

## Error Types

- **No custom exception classes** — built-in `Exception` / `SystemExit` only.
- Fatal, user-facing errors: `sys.exit("Error: ...")` (invalid session, bad
  URL, no input, `--rate-report` without `--db`).
- User abort: `raise SystemExit("Aborted by user...")` (prompt cancel).
- Download integrity: size mismatch vs `Content-Length` → `raise Exception`
  (caught by retry loop).

### Common Mistake: None flowing into type coercion

`int(self.skip_paid_content)` crashed with `TypeError: int() argument must be
... not 'NoneType'` when the CLI default for a store_true flag was `None`.
Rule: any flag whose value is later coerced (`int()`, `bool()`, `max()`) must
have a non-None argparse default, or the downloader must normalize it.
Verify new flags with a real (non-mocked) run — unit tests that bypass
`__init__` will not catch this.

---

## Error Handling Patterns

- **Always re-raise `KeyboardInterrupt` first** in any loop:

```python
try:
    ...
except KeyboardInterrupt:
    raise
except Exception as e:
    downloader.output(f"Encountered an error downloading fanclub. Skipping... ({e})\n")
    traceback.print_exc()
    continue
```

- Single-file downloads return `False` on failure instead of raising, so the
  caller can count successes (`download_complete_counter`).
- `continue_on_error` controls batch-level continue-vs-raise. Note: its exact
  semantics differ slightly between `download_paid_fanclubs` (respects it) and
  `download_fanclub` (always skips) — keep new code consistent with
  `download_paid_fanclubs`.

---

## API Error Responses

- HTTP 429 (rate limit) is handled at the app level (never in urllib3 Retry
  `status_forcelist`): after `interactive_429_threshold` consecutive 429s the
  user is asked whether to sleep `rate_limit_wait` seconds; in non-interactive
  mode it sleeps silently.
- Other retryable statuses (408/5xx) go through urllib3 Retry.
- API JSON failures surface as exceptions from `_robust_request` — callers
  decide skip-vs-raise via `continue_on_error`.


<!-- Standard error response format -->

(To be filled by the team)

---

## Common Mistakes

<!-- Error handling mistakes your team has made -->

(To be filled by the team)
