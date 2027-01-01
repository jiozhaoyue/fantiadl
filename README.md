# fantiadl-next

**[中文版 README](README_CN.md)**

Download media and other data from Fantia fanclubs and posts. A session cookie must be provided with the -c/--cookie argument directly or by passing the path to a legacy Netscape cookies file. Please see the [About Session Cookies](#about-session-cookies) section.

## Highlights

- **Microkernel Modular Architecture & Parallel Transfers (`-j/--concurrency`)**: Decoupled into `transport` (HTTP session, fast-fail 4xx, 429 backoff, `.part` resumable streams), `extractor` (HTML/API parsing & declarative `MediaTask` planning), `scheduler` (thread-pool parallel execution, default 4 workers), `db` (thread-safe WAL SQLite ledger), and `fs` (path sanitization & atomic metadata).
- **Resilient by Default**: Exponential backoff on HTTP `429` / transient errors, configurable retries & jitter, and HTTP `Range` `.part` resumable downloads so long archival runs finish instead of aborting on the first blip.
- **SQLite Global Download Ledger**: Tracks every completed post/file across runs (`--rate-report`, `--db-bypass-post-check`), with opt-out via `--no-global-db`.
- **Precision Filtering & Clean Layout**: Filter by post publish month (`-d/--download-month YYYY-MM`), customize folder templates (`--dir-template {fanclub}/{post_id}`), dump post metadata (`-m`) and thumbnails (`-t`) while keeping fanclub banners/icons opt-in (`--download-fanclub-assets`).
- **Global Config & English-First CLI**: Automatically falls back to `~/.config/fantiadl/config.json` (`%APPDATA%\fantiadl\config.json` on Windows) when no local `config.json` is present. CLI defaults to English (`--lang en`) with optional Simplified Chinese (`--lang zh` or `FANTIADL_LANG=zh`).

## Install
 
### Method 1: Cross-Platform One-Line Install Script (Recommended)

- **Windows (PowerShell)**:
  ```powershell
  irm https://raw.githubusercontent.com/jiozhaoyue/fantiadl-next/master/scripts/install.ps1 | iex
  # Or run locally from cloned repo:
  .\scripts\install.ps1
  ```
- **Linux / macOS**:
  ```bash
  curl -fsSL https://raw.githubusercontent.com/jiozhaoyue/fantiadl-next/master/scripts/install.sh | bash
  # Or run locally from cloned repo:
  chmod +x ./scripts/install.sh && ./scripts/install.sh
  ```

### Method 2: Standalone Prebuilt Binaries (Windows `.exe` / Linux / macOS)

No Python or Node.js required! Download the standalone executable directly from [GitHub Releases](https://github.com/jiozhaoyue/fantiadl-next/releases) (e.g. `fantiadl-next-windows-x86_64.exe`), place it in your PATH, and run `fantiadl`.

### Method 3: Via npm

- **Global install from GitHub repository (Recommended, no registry wait)**:
  ```bash
  npm install -g github:jiozhaoyue/fantiadl
  ```
- **From official npm registry** (when published):
  ```bash
  npm install -g fantiadl-next
  ```
  Publishing to the npm registry is automated: pushing a `v*` tag triggers a CI job in `.github/workflows/release.yml` that runs `npm publish`. It requires the `NPM_TOKEN` repository secret (an npm automation token) to be configured once under Settings > Secrets and variables > Actions.
- **From local clone**:
  ```bash
  npm install -g .
  ```

### Method 4: Via pip / pipx

- **Via pipx in isolated global environment (Recommended for Python users)**:
  ```bash
  pipx install git+https://github.com/jiozhaoyue/fantiadl-next.git
  ```
- **Via pip directly from GitHub**:
  ```bash
  pip install git+https://github.com/jiozhaoyue/fantiadl-next.git
  ```
- **From local clone**:
  ```bash
  pip install -r requirements.txt
  pip install -e .
  fantiadl --help
  ```

## Usage

```
usage: fantiadl [options] url

positional arguments:
  url                   fanclub or post URL

options:
  -h, --help            show this help message and exit
  -c SESSION_COOKIE, --cookie SESSION_COOKIE
                        _session_id cookie or cookies.txt
  -q, --quiet           suppress output
  -v, --version         show program's version number and exit
  --db DB_PATH          database to track post download state (creates tables when first specified); downloads are also recorded in the global ledger unless --no-global-db is given
  --db-bypass-post-check
                        bypass checking a post for new content if it's marked as completed on the database
  --no-global-db        disable the machine-wide download ledger (default: every run is recorded)
  -N, --non-interactive never prompt for input; always use defaults (for unattended/CI runs)

download options:
  -i, --ignore-errors   continue on download errors
  -l #, --limit #       limit the number of posts to process per fanclub (excludes -n)
  -o OUTPUT_PATH, --output-directory OUTPUT_PATH
                        directory to download to (defaults to the current directory)
  --dir-template TEMPLATE
                        directory layout template per post, e.g. {fanclub}/{post_id}/{title} (default: {fanclub}/{post_id})
  -s, --use-server-filenames
                        download using server defined filenames
  -r, --mark-incomplete-posts
                        add .incomplete file to post directories that are incomplete
  -m, --dump-metadata   store metadata to file (including fanclub icon, header, and background)
  -x, --parse-for-external-links
                        parse posts for external links
  -t, --download-thumbnail
                        download post thumbnails
  -f, --download-fanclubs
                        download posts from all followed fanclubs
  -p, --download-paid-fanclubs
                        download posts from all fanclubs backed on a paid plan
  -n #, --download-new-posts #
                        download a specified number of new posts from your fanclub timeline
  -d %Y-%m, --download-month %Y-%m
                        download posts only from a specific posted_at month, e.g. 2007-08 (excludes -n)
  --exclude EXCLUDE_FILE
                        file containing a list of filenames to exclude from downloading

rate limiting and tuning:
  --request-min-delay SECONDS   minimum delay before each HTTP request
  --request-max-delay SECONDS   maximum delay before each HTTP request
  --post-min-delay SECONDS      minimum delay after each post is processed
  --post-max-delay SECONDS      maximum delay after each post is processed
  --file-min-delay SECONDS      minimum delay after each file download
  --file-max-delay SECONDS      maximum delay after each file download
  --request-jitter SECONDS      extra random jitter [0, N] added to every request
  --max-retries N               max retries per request/download (0 = unlimited)
  --retry-wait-time SECONDS     sleep between retry attempts
  --rate-limit-wait SECONDS     how long to sleep when Fantia returns HTTP 429
  --interactive-429-threshold N ask before sleeping after this many consecutive 429s (0 disables prompting)
  --proxy PROXY                 e.g. socks5://127.0.0.1:10808, http://proxy:8080 or "direct" to disable
  --timeout SECONDS             HTTP timeout
  --user-agent UA               custom User-Agent header

behavior:
  --max-external-links N        skip writing .crawljob if more than N external links are found in a single post
  --timeline-per-page N         page size for the timeline API (default 24)
  --chunk-size BYTES            download chunk size (default 5 MiB)
  --keep-partial-files          keep .part files on failed downloads so they can resume (default)
  --no-keep-partial-files       delete .part files on failure instead
  --skip-paid-content           mark posts with only paid content as complete (the default)
  --include-paid-content        attempt to download paid content (overrides skip_paid_content in config)
  --per-post-output {full,summary}
                                control per-post console output: 'full' prints all per-post messages, 'summary' collapses them to one line per post (default: full)
  --rate-report                 print a download summary report from the SQLite database (--db, or the global ledger) instead of downloading
  --verify-level {off,quick,full}
                        post-download integrity check: full=ffmpeg full decode (default), quick=ffprobe header only, off=disabled
  --no-verify                   disable post-download integrity verification (not recommended)
```

## Integrity verification

Every downloaded file is verified after download. This guards against corrupted `.part` files (e.g. multiple processes appending to the same partial file, producing files larger than the server's original and H.264 `Invalid NAL unit size` errors). On failure the bad file is deleted and re-downloaded from scratch; corrupt partials are never resumed.

- **full** (default): videos are fully decoded with `ffmpeg -v error -i <file> -f null -`; any error output marks the file as damaged. Images are decoded via PIL / ffmpeg.
- **quick**: `ffprobe` header-only check; fast but cannot detect data-stream corruption.
- Requires `ffmpeg` / `ffprobe` on PATH for video verification.

Verify existing files without downloading:

```
python -m fantiadl.verify <dir|file> [...]          # full decode check
python -m fantiadl.verify --quick <dir|file>        # quick header check
```

Output: `[OK  ] video ...` or `[FAIL] ... <- reason`; exit code 1 when any file fails (CI-friendly).

## Default output directory

If `-o/--output-directory` is omitted, all downloads land in the current working directory (`./`).

To change the default globally, set the `FANTIADL_OUTPUT_DIR` environment variable.

## Download ledger

By default every run is also recorded in a machine-wide SQLite ledger, independent of `--db`. This only adds recording — skip/resume judgment is untouched: with `--db` it still reads only that file, and without `--db` download behavior is unchanged.

| Platform | Default ledger location |
| --- | --- |
| Windows | `%LOCALAPPDATA%\fantiadl\fantiadl.db` |
| macOS | `~/Library/Application Support/fantiadl/fantiadl.db` |
| Linux | `${XDG_DATA_HOME:-~/.local/share}/fantiadl/fantiadl.db` |

- Set the `FANTIADL_GLOBAL_DB` environment variable to override the ledger path.
- Pass `--no-global-db` to disable the ledger entirely (no file created, no writes) — useful for portable or locked-down setups.
- Ledger write failures never break a download: the first failure prints a warning, after which the ledger is skipped for the rest of the run.
- `--rate-report` works without `--db`: it reads the global ledger (with `--db` it reads that file).

## Configuration file

By default FantiaDL reads `config.json` from the current working directory. Point `--config` somewhere else to override. Any key in the file maps directly onto a command line argument (dashes become underscores). A ready-made starting point is provided as `config.json.example` in the repository root — copy it and edit the values you need.

```json
{
  "cookie": "your _session_id",
  "output_path": ".",
  "use_server_filenames": true,
  "dump_metadata": true,
  "proxy": "socks5://127.0.0.1:10808",
  "skip_paid_content": true,
  "request_min_delay": 0,
  "request_max_delay": 0,
  "max_retries": 3,
  "non_interactive": false
}
```

### Environment variables

| Variable | Effect |
| --- | --- |
| `FANTIADL_COOKIE` | `_session_id` cookie (or path to a cookies.txt file) |
| `FANTIADL_OUTPUT_DIR` | Default download directory |
| `FANTIADL_PROXY` | Proxy URL |
| `FANTIADL_USER_AGENT` | Override User-Agent header |
| `FANTIADL_DB` | Default database path |
| `FANTIADL_GLOBAL_DB` | Override the global download ledger path |
| `FANTIADL_NON_INTERACTIVE` | `1` to suppress all prompts |
| `FANTIADL_PYTHON` | (npm wrapper only) Override which Python interpreter to use |

## About Session Cookies

Due to recent changes imposed by Fantia, providing an email and password to login from the command line is no longer supported. In order to login, you will need to provide the `_session_id` cookie for your Fantia login session using -c/--cookie. After logging in normally on your browser, this value can then be extracted and used with FantiaDL. This value expires and may need to be updated with some regularity.

### Mozilla Firefox
1. On https://fantia.jp, press Ctrl + Shift + I to open Developer Tools.
2. Select the Storage tab at the top. In the sidebar, select https://fantia.jp under the Cookies heading.
3. Locate the `_session_id` cookie name. Click on the value to copy it.

### Google Chrome
1. On https://fantia.jp, press Ctrl + Shift + I to open DevTools.
2. Select the Application tab at the top. In the sidebar, expand Cookies under the Storage heading and select https://fantia.jp.
3. Locate the `_session_id` cookie name. Click on the value to copy it.

### Third-Party Extensions (cookies.txt)
You may instead pass a legacy Netscape cookies file with -c/--cookie, e.g. `-c ~/cookies.txt`. Using an extension like [cookies.txt](https://chrome.google.com/webstore/detail/cookiestxt/njabckikapfpffapmjgojcnbfjonfjfg), create a text file matching the accepted format:

```
# Netscape HTTP Cookie File
# https://curl.haxx.se/rfc/cookie_spec.html
# This is a generated file! Do not edit.

fantia.jp	FALSE	/	FALSE	1595755239	_session_id	a1b2c3d4...
```

Only the `_session_id` cookie is required.

## Build Requirements

 - Python >= 3.8
 - requests[socks]
 - beautifulsoup4

## Roadmap

 - More robust logging
 - Optional metadata accompanying downloaded files
 - Rate-limit dashboards (`--rate-report`)
 - macOS / Linux single-file binaries

## Credits & Acknowledgements

This project is a maintained fork and enhanced version of previous open-source works:
 - [bitbybyte/fantiadl](https://github.com/bitbybyte/fantiadl) (Original project core architecture and protocol parser by [bitbybyte](https://github.com/bitbybyte))
 - [sawakage/fantiadl](https://github.com/sawakage/fantiadl) (Contributed duplicate URL DB fixes and improvements)

Special thanks to the original authors and all community contributors!

## License

MIT
