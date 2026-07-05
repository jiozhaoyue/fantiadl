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
    from .__version__ import __version__
except ImportError:
    from models import FantiaDownloader, FantiaClub, FANTIA_URL_RE
    from __version__ import __version__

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
cmdl_parser.add_argument("--db", dest="db_path", help="database to track post download state (creates tables when first specified)")
cmdl_parser.add_argument("--db-bypass-post-check", action="store_true", dest="db_bypass_post_check", help="bypass checking a post for new content if it's marked as completed on the database")
cmdl_parser.add_argument("--skip-paid-content", action="store_true", dest="skip_paid_content", help="skip fetching content from paid plans and mark post as completed if only free content was downloaded (default true via json)")
cmdl_parser.add_argument("url", action="store", nargs="*", help="fanclub or post URL")

dl_group = cmdl_parser.add_argument_group("download options")
dl_group.add_argument("-i", "--ignore-errors", action="store_true", dest="continue_on_error", help="continue on download errors")
dl_group.add_argument("-l", "--limit", dest="limit", metavar="#", type=int, default=0, help="limit the number of posts to process per fanclub (excludes -n)")
dl_group.add_argument("-o", "--output-directory", dest="output_path", help="directory to download to")
dl_group.add_argument("-s", "--use-server-filenames", action="store_true", dest="use_server_filenames", help="download using server defined filenames")
dl_group.add_argument("-r", "--mark-incomplete-posts", action="store_true", dest="mark_incomplete_posts", help="add .incomplete file to post directories that are incomplete")
dl_group.add_argument("-m", "--dump-metadata", action="store_true", dest="dump_metadata", help="store metadata to file (including fanclub icon, header, and background)")
dl_group.add_argument("-x", "--parse-for-external-links", action="store_true", dest="parse_for_external_links", help="parse posts for external links")
dl_group.add_argument("-t", "--download-thumbnail", action="store_true", dest="download_thumb", help="download post thumbnails")
dl_group.add_argument("-f", "--download-fanclubs", action="store_true", dest="download_fanclubs", help="download posts from all followed fanclubs")
dl_group.add_argument("-p", "--download-paid-fanclubs", action="store_true", dest="download_paid_fanclubs", help="download posts from all fanclubs backed on a paid plan")
dl_group.add_argument("-n", "--download-new-posts", dest="download_new_posts", metavar="#", type=int, help="download a specified number of new posts from your fanclub timeline")
dl_group.add_argument("-d", "--download-month", dest="month_limit", action="append", metavar="%Y-%m", help="download posts only from specific posted_at months, e.g. 2007-08 or 200708. Can be specified multiple times (excludes -n)")
dl_group.add_argument("--exclude", dest="exclude_file", metavar="EXCLUDE_FILE", help="file containing a list of filenames to exclude from downloading")
cmdl_parser.add_argument("--config", dest="config_file", default="config.json", help="path to config file (default: config.json)")

cmdl_opts = cmdl_parser.parse_args()

def load_config(args):
    config_path = args.config_file
    if os.path.isfile(config_path):
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                config_data = json.load(f)
                for key, value in config_data.items():
                    # Only override if the config key exists in args and is not explicitly set in CLI
                    # or just set it in args.
                    setattr(args, CONFIG_ALIASES.get(key, key), value)
                print(f"Loaded config from {config_path}")
        except Exception as e:
            print(f"Error loading config {config_path}: {e}")
    return args

def main():
    global cmdl_opts
    cmdl_opts = load_config(cmdl_opts)
    
    session_arg = cmdl_opts.session_arg or getattr(cmdl_opts, "cookie", None)
    email = cmdl_opts.email
    password = cmdl_opts.password

    if (email or password or cmdl_opts.netrc) and not session_arg:
        sys.exit("Logging in from the command line is no longer supported. Please provide a session cookie using -c/--cookie. See the README for more information.")

    if not (cmdl_opts.download_fanclubs or cmdl_opts.download_paid_fanclubs or cmdl_opts.download_new_posts) and not cmdl_opts.url:
        sys.exit("Error: No valid input provided")

    if not session_arg:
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
        downloader = FantiaDownloader(
            session_arg=session_arg,
            dump_metadata=cmdl_opts.dump_metadata,
            parse_for_external_links=cmdl_opts.parse_for_external_links,
            download_thumb=cmdl_opts.download_thumb,
            directory=cmdl_opts.output_path,
            quiet=cmdl_opts.quiet,
            continue_on_error=cmdl_opts.continue_on_error,
            use_server_filenames=cmdl_opts.use_server_filenames,
            mark_incomplete_posts=cmdl_opts.mark_incomplete_posts,
            month_limit=cmdl_opts.month_limit,
            exclude_file=cmdl_opts.exclude_file,
            db_path=cmdl_opts.db_path,
            db_bypass_post_check=cmdl_opts.db_bypass_post_check,
            # Rate limiting parameters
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
            skip_paid_content=getattr(cmdl_opts, "skip_paid_content", True)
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