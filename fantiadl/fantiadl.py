#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Download media and other data from Fantia"""

import argparse
import getpass
import netrc
import sys
import traceback
import json
import os

try:
    from .models import FantiaDownloader, FantiaClub, FANTIA_URL_RE
    from .db import FantiaDlDatabase, get_global_db_path
    from .__version__ import __version__
    from . import i18n
    from . import prompt as _prompt_mod
except ImportError:
    from models import FantiaDownloader, FantiaClub, FANTIA_URL_RE
    from db import FantiaDlDatabase, get_global_db_path
    from __version__ import __version__
    import i18n
    import prompt as _prompt_mod

__author__ = "bitbybyte"
__copyright__ = "Copyright 2024 bitbybyte"

__license__ = "MIT"

BASE_HOST = "fantia.jp"
CONFIG_ALIASES = {
    "ignore_errors": "continue_on_error",
}

cmdl_usage = "%(prog)s [options] url"
cmdl_version = __version__
cmdl_parser = argparse.ArgumentParser(usage=cmdl_usage, conflict_handler="resolve")

cmdl_parser.add_argument("-c", "--cookie", dest="session_arg", metavar="SESSION_COOKIE", help="_session_id cookie or cookies.txt")
cmdl_parser.add_argument("-e", "--email", dest="email", metavar="EMAIL", help=argparse.SUPPRESS)
cmdl_parser.add_argument("-p", "--password", dest="password", metavar="PASSWORD", help=argparse.SUPPRESS)
cmdl_parser.add_argument("-n", "--netrc", action="store_true", dest="netrc", help=argparse.SUPPRESS)
cmdl_parser.add_argument("-q", "--quiet", action="store_true", dest="quiet", help="suppress output")
cmdl_parser.add_argument("-v", "--version", action="version", version=cmdl_version)
cmdl_parser.add_argument("--db", dest="db_path", help="database to track post download state (creates tables when first specified); downloads are also recorded in the global ledger unless --no-global-db is given")
cmdl_parser.add_argument("--db-bypass-post-check", action="store_true", dest="db_bypass_post_check", help="bypass checking a post for new content if it's marked as completed on the database")
cmdl_parser.add_argument("--no-global-db", action="store_true", dest="no_global_db", help="disable the machine-wide download ledger (default: every run is recorded)")
cmdl_parser.add_argument("url", action="store", nargs="*", help="fanclub or post URL")

dl_group = cmdl_parser.add_argument_group("download options")
dl_group.add_argument("-i", "--ignore-errors", action="store_true", dest="continue_on_error", help="continue on download errors")
dl_group.add_argument("-l", "--limit", dest="limit", metavar="#", type=int, default=0, help="limit the number of posts to process per fanclub (excludes -n)")
dl_group.add_argument("-o", "--output-directory", dest="output_path", help="directory to download to")
dl_group.add_argument("--dir-template", dest="dir_template", metavar="TEMPLATE", help="directory layout template per post, e.g. {fanclub}/{post_id}/{title} (default: {fanclub}/{post_id})")
dl_group.add_argument("-s", "--use-server-filenames", action="store_true", dest="use_server_filenames", help="download using server defined filenames")
dl_group.add_argument("-r", "--mark-incomplete-posts", action="store_true", dest="mark_incomplete_posts", help="add .incomplete file to post directories that are incomplete")
dl_group.add_argument("-m", "--dump-metadata", action="store_true", dest="dump_metadata", help="store post metadata to file")
dl_group.add_argument("--download-fanclub-assets", action="store_true", dest="download_fanclub_assets", help="also download fanclub icon, header, background, and fanclub-level metadata when -m is enabled (default: disabled)")
dl_group.add_argument("-x", "--parse-for-external-links", action="store_true", dest="parse_for_external_links", help="parse posts for external links")
dl_group.add_argument("-t", "--download-thumbnail", action="store_true", dest="download_thumb", help="download post thumbnails")
dl_group.add_argument("-f", "--download-fanclubs", action="store_true", dest="download_fanclubs", help="download posts from all followed fanclubs")
dl_group.add_argument("-p", "--download-paid-fanclubs", action="store_true", dest="download_paid_fanclubs", help="download posts from all fanclubs backed on a paid plan")
dl_group.add_argument("-n", "--download-new-posts", dest="download_new_posts", metavar="#", type=int, help="download a specified number of new posts from your fanclub timeline")
dl_group.add_argument("-d", "--download-month", dest="month_limit", action="append", metavar="%Y-%m", help="download posts only from specific posted_at months, e.g. 2007-08 or 200708. Can be specified multiple times (excludes -n)")
dl_group.add_argument("--exclude", dest="exclude_file", metavar="EXCLUDE_FILE", help="file containing a list of filenames to exclude from downloading")
cmdl_parser.add_argument("--config", dest="config_file", default="config.json", help="path to config file (default: config.json)")
cmdl_parser.add_argument("--non-interactive", "-N", action="store_true", dest="non_interactive", help="never prompt for input; always use defaults (useful for unattended/CI runs)")
cmdl_parser.add_argument("--lang", dest="lang", choices=list(i18n.SUPPORTED_LANGS), default=None, help="CLI output language: en (default) or zh")

rate_group = cmdl_parser.add_argument_group("rate limiting and tuning")
rate_group.add_argument("--request-min-delay", dest="request_min_delay", type=float, default=0, help="minimum delay (seconds) before each HTTP request")
rate_group.add_argument("--request-max-delay", dest="request_max_delay", type=float, default=0, help="maximum delay (seconds) before each HTTP request")
rate_group.add_argument("--post-min-delay", dest="post_min_delay", type=float, default=0, help="minimum delay (seconds) after each post is processed")
rate_group.add_argument("--post-max-delay", dest="post_max_delay", type=float, default=0, help="maximum delay (seconds) after each post is processed")
rate_group.add_argument("--file-min-delay", dest="file_min_delay", type=float, default=0, help="minimum delay (seconds) after each file download")
rate_group.add_argument("--file-max-delay", dest="file_max_delay", type=float, default=0, help="maximum delay (seconds) after each file download")
rate_group.add_argument("--request-jitter", dest="request_jitter", type=float, default=0, help="add extra random jitter [0, N] seconds to every request delay")
rate_group.add_argument("--max-retries", dest="max_retries", type=int, default=15, help="max retries per request/download (0 = unlimited)")
rate_group.add_argument("--retry-wait-time", dest="retry_wait_time", type=float, default=3, help="sleep between retry attempts in seconds")
rate_group.add_argument("--rate-limit-wait", dest="rate_limit_wait", type=float, default=180, help="sleep duration in seconds whenever we're rate-limited (HTTP 429)")
rate_group.add_argument("--interactive-429-threshold", dest="interactive_429_threshold", type=int, default=3, help="ask the user after this many consecutive 429 responses (0 disables prompting)")
rate_group.add_argument("--proxy", dest="proxy", default=None, help="HTTP/S proxy (e.g. socks5://127.0.0.1:10808 or http://proxy:8080); 'direct' disables proxies entirely")
rate_group.add_argument("--timeout", dest="timeout", type=float, default=30, help="HTTP timeout in seconds")
rate_group.add_argument("--user-agent", dest="user_agent", default=None, help="override the HTTP User-Agent header")

behavior_group = cmdl_parser.add_argument_group("behavior")
behavior_group.add_argument("--max-external-links", dest="max_external_links", type=int, default=0, help="if a post contains more external links than this, skip writing them to the .crawljob file (0 = unlimited)")
behavior_group.add_argument("--timeline-per-page", dest="timeline_per_page", type=int, default=24, help="page size for the /me/timelines/posts API used by --download-new-posts")
behavior_group.add_argument("-j", "--concurrency", dest="concurrency", type=int, default=4, help="parallel download worker threads per post/gallery (default: 4; use 1 for sequential)")
behavior_group.add_argument("--chunk-size", dest="chunk_size", type=int, default=1024 * 1024 * 5, help="download chunk size in bytes (default 5 MiB)")
behavior_group.add_argument("--keep-partial-files", action="store_true", default=True, dest="keep_partial_files", help="keep .part files when a download fails so it can be resumed (default)")
behavior_group.add_argument("--no-keep-partial-files", action="store_false", dest="keep_partial_files", help="delete .part files on download failure")
behavior_group.add_argument("--skip-paid-content", action="store_true", default=True, dest="skip_paid_content", help="skip content locked behind paid plans (keeps mark as complete). Overrides config.json.")
behavior_group.add_argument("--include-paid-content", action="store_false", dest="skip_paid_content", help="attempt to download paid content (overrides skip_paid_content in config).")
behavior_group.add_argument("--per-post-output", dest="per_post_output", choices=["full", "summary"], default=None, help="control per-post console output: 'full' prints all per-post messages, 'summary' collapses them to one line per post (default: full)")
behavior_group.add_argument("--rate-report", action="store_true", dest="rate_report", help="print a download summary report from the SQLite database (--db, or the global ledger) instead of downloading")

cmdl_opts = None

def get_global_config_path():
    """Return the platform-appropriate global config.json path."""
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Roaming")
        return os.path.join(base, "fantiadl", "config.json")
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "fantiadl", "config.json")

def load_config(args):
    """Load config.json values into args, but only for options the user did
    NOT set explicitly on the command line (CLI > config > defaults).

    If --config was left at its default ("config.json") and no local file
    exists in CWD, falls back to the user's global config file
    (~/.config/fantiadl/config.json on Linux/macOS).
    """
    config_path = args.config_file
    if not os.path.isfile(config_path) and config_path == cmdl_parser.get_default("config_file"):
        global_cfg = get_global_config_path()
        if os.path.isfile(global_cfg):
            config_path = global_cfg
    if os.path.isfile(config_path):
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                config_data = json.load(f)
                for key, value in config_data.items():
                    dest = CONFIG_ALIASES.get(key, key)
                    if hasattr(args, dest) and cmdl_parser.get_default(dest) is not None:
                        # Option exists on the parser with a non-None default:
                        # a value different from the default means explicit CLI
                        # usage, so config must not override it.
                        if getattr(args, dest) != cmdl_parser.get_default(dest):
                            continue
                    elif hasattr(args, dest):
                        # default is None (store_true flags): any non-None value
                        # means explicit CLI usage.
                        if getattr(args, dest) is not None:
                            continue
                    setattr(args, dest, value)
                print(i18n.t("loaded_config", path=config_path))
        except Exception as e:
            print(i18n.t("error_loading_config", path=config_path, err=e))
    return args

def resolve_db_targets(opts):
    """Returns (primary_path, ledger_db_or_None)."""
    primary = opts.db_path or None
    ledger = None
    if not opts.no_global_db:
        global_path = get_global_db_path()
        # normcase: on Windows a differently-cased --db still names the same
        # file, so it must resolve to a single connection (no mirror).
        if primary and os.path.normcase(os.path.abspath(primary)) == os.path.normcase(os.path.abspath(global_path)):
            pass                      # same file: single connection, no mirror
        else:
            ledger = FantiaDlDatabase(global_path)
    return primary, ledger

def main():
    global cmdl_opts
    if cmdl_opts is None:
        cmdl_opts = cmdl_parser.parse_args()
    # Pre-apply CLI --lang before config load so messages honor it immediately.
    i18n.set_lang(i18n.resolve_lang(cli_lang=getattr(cmdl_opts, "lang", None)))
    cmdl_opts = load_config(cmdl_opts)
    i18n.set_lang(i18n.resolve_lang(cli_lang=getattr(cmdl_opts, "lang", None)))

    # Environment fallbacks: config.json > env vars > defaults.
    env_mapping = [
        ("session_arg", "FANTIADL_COOKIE"),
        ("output_path", "FANTIADL_OUTPUT_DIR"),
        ("proxy", "FANTIADL_PROXY"),
        ("user_agent", "FANTIADL_USER_AGENT"),
        ("db_path", "FANTIADL_DB"),
    ]
    for attr, env_name in env_mapping:
        if getattr(cmdl_opts, attr, None) in (None, "") and os.environ.get(env_name):
            setattr(cmdl_opts, attr, os.environ[env_name])

    # Non-interactive mode: CLI flag > config.json > FANTIADL_NON_INTERACTIVE env var
    non_interactive = bool(getattr(cmdl_opts, "non_interactive", False))
    if os.environ.get("FANTIADL_NON_INTERACTIVE", "").lower() in ("1", "true", "yes", "on"):
        non_interactive = True
    _prompt_mod.set_non_interactive(non_interactive)

    session_arg = cmdl_opts.session_arg or getattr(cmdl_opts, "cookie", None)
    email = cmdl_opts.email
    password = cmdl_opts.password

    if (email or password or cmdl_opts.netrc) and not session_arg:
        sys.exit(i18n.t("login_deprecated"))

    # Report mode reads only the local DB, so no session cookie is required.
    if getattr(cmdl_opts, "rate_report", False):
        primary = getattr(cmdl_opts, "db_path", None) or get_global_db_path()
        if not os.path.isfile(primary):
            sys.exit(i18n.t("no_db_found", path=primary))
        downloader = FantiaDownloader(session_arg="", db_path=primary, skip_login=True)
        downloader.generate_report()
        return

    if not (cmdl_opts.download_fanclubs or cmdl_opts.download_paid_fanclubs or cmdl_opts.download_new_posts) and not cmdl_opts.url:
        sys.exit("Error: No valid input provided")

    if not session_arg:
        if non_interactive:
            sys.exit("Error: No session cookie provided (and running in non-interactive mode)")
        session_arg = input("Fantia session cookie (_session_id or cookies.txt path): ")

    # if cmdl_opts.netrc:
    #     login = netrc.netrc().authenticators(BASE_HOST)
    #     if login:
    #         email = login[0]
    #         password = login[2]
    #     else:
    #         sys.exit("Error: No Fantia login found in .netrc")
    # else:
    #     if not email:
    #         email = input("Email: ")
    #     if not password:
    #         password = getpass.getpass("Password: ")

    try:
        primary_db, ledger_db = resolve_db_targets(cmdl_opts)
        downloader = FantiaDownloader(
            session_arg=session_arg,
            dump_metadata=cmdl_opts.dump_metadata,
            download_fanclub_assets=getattr(cmdl_opts, "download_fanclub_assets", False),
            parse_for_external_links=cmdl_opts.parse_for_external_links,
            download_thumb=cmdl_opts.download_thumb,
            directory=cmdl_opts.output_path or ".",
            quiet=cmdl_opts.quiet,
            continue_on_error=cmdl_opts.continue_on_error,
            use_server_filenames=cmdl_opts.use_server_filenames,
            mark_incomplete_posts=cmdl_opts.mark_incomplete_posts,
            month_limit=cmdl_opts.month_limit,
            exclude_file=cmdl_opts.exclude_file,
            db_path=primary_db,
            db_mirror=ledger_db,
            db_bypass_post_check=cmdl_opts.db_bypass_post_check,
            interactive=not getattr(cmdl_opts, "non_interactive", False),
            request_min_delay=getattr(cmdl_opts, "request_min_delay", 0),
            request_max_delay=getattr(cmdl_opts, "request_max_delay", 0),
            post_min_delay=getattr(cmdl_opts, "post_min_delay", 0),
            post_max_delay=getattr(cmdl_opts, "post_max_delay", 0),
            file_min_delay=getattr(cmdl_opts, "file_min_delay", 0),
            file_max_delay=getattr(cmdl_opts, "file_max_delay", 0),
            max_retries=getattr(cmdl_opts, "max_retries", 15),
            proxy=getattr(cmdl_opts, "proxy", None),
            timeout=getattr(cmdl_opts, "timeout", 30),
            retry_wait_time=getattr(cmdl_opts, "retry_wait_time", 3),
            skip_paid_content=getattr(cmdl_opts, "skip_paid_content", True),
            request_jitter=getattr(cmdl_opts, "request_jitter", 0),
            interactive_429_threshold=getattr(cmdl_opts, "interactive_429_threshold", 3),
            rate_limit_wait=getattr(cmdl_opts, "rate_limit_wait", 180),
            max_external_links=getattr(cmdl_opts, "max_external_links", 0),
            user_agent=getattr(cmdl_opts, "user_agent", None),
            timeline_per_page=getattr(cmdl_opts, "timeline_per_page", 24),
            keep_partial_files=getattr(cmdl_opts, "keep_partial_files", True),
            per_post_output=getattr(cmdl_opts, "per_post_output", None),
            dir_template=getattr(cmdl_opts, "dir_template", None),
            concurrency=getattr(cmdl_opts, "concurrency", 4),
        )
        if getattr(cmdl_opts, "download_fanclubs", False):
            try:
                downloader.download_followed_fanclubs(limit=cmdl_opts.limit)
            except KeyboardInterrupt:
                raise
            except Exception as e:
                downloader.output(f"Encountered an error downloading followed fanclubs. Skipping... ({e})\n")
                traceback.print_exc()
                pass
        elif cmdl_opts.download_paid_fanclubs:
            try:
                downloader.download_paid_fanclubs(limit=cmdl_opts.limit)
            except KeyboardInterrupt:
                raise
            except Exception as e:
                downloader.output(f"Encountered an error downloading paid fanclubs. Skipping... ({e})\n")
                traceback.print_exc()
                pass
        elif cmdl_opts.download_new_posts:
            try:
                downloader.download_new_posts(post_limit=cmdl_opts.download_new_posts)
            except KeyboardInterrupt:
                raise
            except Exception as e:
                downloader.output(f"Encountered an error downloading new posts from timeline. Skipping... ({e})\n")
                traceback.print_exc()
                pass
        if cmdl_opts.url:
            for url in cmdl_opts.url:
                    url_match = FANTIA_URL_RE.match(url)
                    if url_match:
                        try:
                            url_groups = url_match.groups()
                            if url_groups[0] == "fanclubs":
                                fanclub = FantiaClub(url_groups[1])
                                downloader.download_fanclub(fanclub, cmdl_opts.limit)
                            elif url_groups[0] == "posts":
                                downloader.download_post(url_groups[1])
                        except KeyboardInterrupt:
                            raise
                        except Exception as e:
                            downloader.output(f"Encountered an error downloading URL. Skipping... ({e})\n")
                            traceback.print_exc()
                            continue
                    else:
                        sys.stderr.write("Error: {} is not a valid URL. Please provide a fully qualified Fantia URL (https://fantia.jp/posts/[id], https://fantia.jp/fanclubs/[id])\n".format(url))
    except KeyboardInterrupt:
        sys.exit("Interrupted by user. Exiting...")


def cli():
    global cmdl_opts
    cmdl_opts = cmdl_parser.parse_args()
    main()

if __name__ == "__main__":
    cli()