#!/usr/bin/env python
# -*- coding: utf-8 -*-

from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter, Retry
import requests

from datetime import datetime as dt
from email.utils import parsedate_to_datetime
from urllib.parse import unquote
from urllib.parse import urljoin
from urllib.parse import urlparse
import hashlib
import http.cookiejar
import json
import math
import mimetypes
import os
import re
import sys
import time
import traceback

from .__version__ import __version__
from .db import FantiaDlDatabase
from . import prompt as _prompt_mod

FANTIA_URL_RE = re.compile(r"(?:https?://(?:(?:www\.)?(?:fantia\.jp/(fanclubs|posts)/)))([0-9]+)")
EXTERNAL_LINKS_RE = re.compile(r"(?:[\s]+)?((?:(?:https?://)?(?:(?:www\.)?(?:mega\.nz|mediafire\.com|(?:drive|docs)\.google\.com|youtube.com|dropbox.com)\/))[^\s]+)")

DOMAIN = "fantia.jp"
BASE_URL = "https://fantia.jp/"

LOGIN_SIGNIN_URL = "https://fantia.jp/sessions/signin"
LOGIN_SESSION_URL = "https://fantia.jp/sessions"

ME_API = "https://fantia.jp/api/v1/me"

FANCLUB_API = "https://fantia.jp/api/v1/fanclubs/{}"
FANCLUBS_FOLLOWING_API = "https://fantia.jp/api/v1/me/fanclubs"
FANCLUBS_PAID_HTML = "https://fantia.jp/mypage/users/plans?type=not_free&page={}"
FANCLUB_POSTS_HTML = "https://fantia.jp/fanclubs/{}/posts?page={}"

POST_API = "https://fantia.jp/api/v1/posts/{}"
POST_URL = "https://fantia.jp/posts/{}"
POSTS_URL = "https://fantia.jp/posts"
POST_RELATIVE_URL = "/posts/"

TIMELINES_API = "https://fantia.jp/api/v1/me/timelines/posts?page={}&per={}"

USER_AGENT = "fantiadl/{}".format(__version__)

CRAWLJOB_FILENAME = "external_links.crawljob"

MIMETYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/gif": ".gif",
    "video/mp4": ".mp4",
    "video/webm": ".webm"
}

UNICODE_CONTROL_MAP = dict.fromkeys(range(32))


class FantiaClub:
    def __init__(self, fanclub_id):
        self.id = fanclub_id


class FantiaDownloader:
    def __init__(self, session_arg, chunk_size=1024 * 1024 * 5, dump_metadata=False, parse_for_external_links=False, download_thumb=False, directory=None, quiet=True, continue_on_error=False, use_server_filenames=False, mark_incomplete_posts=False, month_limit=None, exclude_file=None, db_path=None, db_mirror=None, db_bypass_post_check=False, request_min_delay=0, request_max_delay=0, post_min_delay=0, post_max_delay=0, file_min_delay=0, file_max_delay=0, max_retries=15, proxy=None, timeout=30, retry_wait_time=3, skip_paid_content=True,
                 interactive_429_threshold=3, rate_limit_wait=180, max_external_links=0, user_agent=None, timeline_per_page=24, interactive=True,
                 request_jitter=0, per_post_output=None, keep_partial_files=True, dir_template=None, skip_login=False,
                 verify_downloads=True, verify_level="full"):
        # self.email = email
        self.verify_downloads = verify_downloads
        self.verify_level = verify_level
        # self.password = password
        self.session_arg = session_arg
        self.chunk_size = chunk_size
        self.dump_metadata = dump_metadata
        self.parse_for_external_links = parse_for_external_links
        self.download_thumb = download_thumb
        self.directory = directory or ""
        self.quiet = quiet
        self.continue_on_error = continue_on_error
        self.use_server_filenames = use_server_filenames
        self.mark_incomplete_posts = mark_incomplete_posts
        
        self.month_limits = []
        if month_limit:
            month_limits_raw = [month_limit] if isinstance(month_limit, str) else month_limit
            for m in month_limits_raw:
                try:
                    if "-" in m:
                        parsed = dt.strptime(m, "%Y-%m")
                    else:
                        parsed = dt.strptime(m, "%Y%m")
                    self.month_limits.append((parsed.year, parsed.month))
                except ValueError:
                    print(f"Warning: Invalid month format {m}. Use YYYY-MM or YYYYMM.")
        
        self.exclude_file = exclude_file
        self.exclusions = []
        self.db = FantiaDlDatabase(db_path)
        if db_mirror is not None:
            self.db.mirror = db_mirror
        self.db_bypass_post_check = db_bypass_post_check
        
        self.request_min_delay = request_min_delay
        self.request_max_delay = request_max_delay
        self.post_min_delay = post_min_delay
        self.post_max_delay = post_max_delay
        self.file_min_delay = file_min_delay
        self.file_max_delay = file_max_delay
        self.max_retries = max_retries
        self.proxy = proxy
        self.timeout = timeout
        self.retry_wait_time = retry_wait_time
        self.skip_paid_content = skip_paid_content
        self.post_metadata_cache = {}

        # Interactive prompt controls
        self.interactive_429_threshold = max(0, int(interactive_429_threshold))
        self.rate_limit_wait = max(0, float(rate_limit_wait))
        self._consecutive_429 = 0
        self.interactive = bool(interactive)

        # Misc tunables
        self.max_external_links = max(0, int(max_external_links))
        self.user_agent = user_agent  # None -> default UA
        self.timeline_per_page = max(1, int(timeline_per_page))
        self.request_jitter = max(0.0, float(request_jitter))
        self.per_post_output = per_post_output  # None, or "summary" to reduce verbosity
        self.keep_partial_files = bool(keep_partial_files)
        self.dir_template = dir_template  # optional "{fanclub}/{post_id}/{title}" style template

        self.initialize_session()
        if not skip_login:
            self.login()
        self.create_exclusions()

    def _sleep(self, min_d, max_d, reason=""):
        if min_d > 0 or max_d > 0:
            import random
            delay = random.uniform(min_d, max(min_d, max_d))
            if delay > 0:
                self.output(f"[SLEEP] Waiting {delay:.2f}s {reason}...\n")
                time.sleep(delay)

    def output(self, output, level=None):
        """Write output to the console.

        ``level`` may be ``"detail"`` or ``"summary"``. When ``per_post_output``
        is ``"summary"``, lines marked ``level="detail"`` are suppressed while
        ``level="summary"`` (or untyped) lines still print.
        """
        if self.per_post_output == "summary" and level == "detail":
            return
        if not self.quiet:
            try:
                sys.stdout.write(output.encode(sys.stdout.encoding, errors="backslashreplace").decode(sys.stdout.encoding))
                sys.stdout.flush()
            except (UnicodeEncodeError, UnicodeDecodeError):
                sys.stdout.buffer.write(output.encode("utf-8"))
                sys.stdout.flush()

    def initialize_session(self):
        """Initialize session with necessary headers and config."""

        self.session = requests.session()
        
        # Configure proxy or direct connection
        if self.proxy:
            if self.proxy.lower() in ["direct", "none", ""]:
                self.session.trust_env = False  # Ignore system proxies (HTTP_PROXY / HTTPS_PROXY)
                self.session.proxies = {"http": None, "https": None}
            else:
                self.session.proxies = {"http": self.proxy, "https": self.proxy}

        self.session.headers.update({"User-Agent": self.user_agent or USER_AGENT})
        # Note: 429 is excluded here — rate limiting is handled at the application
        # level so we can ask the user before burning retries.
        retries = Retry(
            total=self.max_retries,
            connect=self.max_retries,
            read=self.max_retries,
            status_forcelist=[408, 500, 502, 503, 504, 507, 508],
            backoff_factor=0,
            raise_on_status=True
        )
        self.session.mount("http://", HTTPAdapter(max_retries=retries))
        self.session.mount("https://", HTTPAdapter(max_retries=retries))

        # Wrap requests to inject delay (and optional jitter)
        original_request = self.session.request
        def _delayed_request(method, url, **kwargs):
            self._sleep(self.request_min_delay, self.request_max_delay, reason="before HTTP request")
            if self.request_jitter > 0:
                import random as _rand
                time.sleep(_rand.uniform(0, self.request_jitter))
            return original_request(method, url, **kwargs)
        self.session.request = _delayed_request

    def login(self):
        """Login to Fantia using the provided email and password."""
        try:
            with open(self.session_arg, "r") as cookies_file:
                cookies = http.cookiejar.MozillaCookieJar(self.session_arg)
                cookies.load()
                self.session.cookies = cookies
        except FileNotFoundError:
            login_cookie = requests.cookies.create_cookie(domain=DOMAIN, name="_session_id", value=self.session_arg)
            self.session.cookies.set_cookie(login_cookie)

        check_user = self.session.get(ME_API)
        if not (check_user.ok or check_user.status_code == 304):
            sys.exit("Error: Invalid session. Please verify your session cookie")

        # Login flow, requires reCAPTCHA token

        # login_json = {
        #     "utf8": "✓",
        #     "button": "",
        #     "user[email]": self.email,
        #     "user[password]": self.password,
        # }

        # login_session = self.session.get(LOGIN_SIGNIN_URL)
        # login_page = BeautifulSoup(login_session.text, "html.parser")
        # authenticity_token = login_page.select_one("input[name=\"authenticity_token\"]")["value"]
        # print(login_page.select_one("input[name=\"recaptcha_response\"]"))
        # login_json["authenticity_token"] = authenticity_token
        # login_json["recaptcha_response"] = ...

        # create_session = self.session.post(LOGIN_SESSION_URL, data=login_json)
        # if not create_session.headers.get("Location"):
        #     sys.exit("Error: Bad login form data")
        # elif create_session.headers["Location"] == LOGIN_SIGNIN_URL:
        #     sys.exit("Error: Failed to login. Please verify your username and password")

        # check_user = self.session.get(ME_API)
        # if not (check_user.ok or check_user.status_code == 304):
        #     sys.exit("Error: Invalid session")

    def create_exclusions(self):
        """Read files to exclude from downloading."""
        if self.exclude_file:
            with open(self.exclude_file, "r") as file:
                self.exclusions = [line.rstrip("\n") for line in file]

    def _render_dir_template(self, template, **kwargs):
        """Render a directory template string.

        Supports tokens like ``{fanclub}``, ``{post_id}``, ``{title}`` and a
        ``{post_json}`` object. Slashes inside a token value are sanitized so a
        single template cannot escape the output root. Path separators between
        tokens (``/``) are preserved so users can nest directories, e.g.
        ``{fanclub}/{post_id}/{title}``.
        """
        def _replace(match):
            token = match.group(1)
            value = kwargs.get(token, "")
            if isinstance(value, dict):
                return ""
            return sanitize_for_path(str(value))
        rendered = re.sub(r"\{(\w+)\}", _replace, template)
        # Collapse any accidental duplicate separators / empty path segments.
        # Use a replacement function: os.sep may contain a backslash on
        # Windows, which re.sub would interpret as an escape sequence.
        rendered = re.sub(r"[\/\\]+", lambda m: os.sep, rendered)
        return os.path.join(self.directory, rendered.strip(os.sep))

    def process_content_type(self, url):
        """Process the Content-Type from a request header and use it to build a filename."""
        url_header = self.session.head(url, allow_redirects=True)
        mimetype = url_header.headers["Content-Type"]
        extension = guess_extension(mimetype, url)
        return extension

    def collect_post_titles(self, post_metadata):
        """Collect all post titles to check for duplicate names and rename as necessary by appending a counter."""
        post_titles = []
        for post in post_metadata["post_contents"]:
            try:
                potential_title = post["title"] or post["parent_post"]["title"]
                if not potential_title:
                    potential_title = str(post["id"])
            except KeyError:
                potential_title = str(post["id"])

            title = potential_title
            counter = 2
            while title in post_titles:
                title = potential_title + "_{}".format(counter)
                counter += 1
            post_titles.append(title)

        return post_titles

    def download_fanclub_metadata(self, fanclub):
        """Download fanclub header, icon, and custom background."""
        response = self._robust_request("GET", FANCLUB_API.format(fanclub.id))
        response.raise_for_status()
        fanclub_json = json.loads(response.text)

        fanclub_creator = fanclub_json["fanclub"]["creator_name"]
        fanclub_directory = os.path.join(self.directory, sanitize_for_path(fanclub_creator))
        os.makedirs(fanclub_directory, exist_ok=True)

        self.save_metadata(fanclub_json, fanclub_directory)

        header_url = fanclub_json["fanclub"]["cover"]["original"]
        if header_url:
            header_filename = os.path.join(fanclub_directory, "header" + self.process_content_type(header_url))
            self.output("Downloading fanclub header...\n")
            self.perform_download(header_url, header_filename, use_server_filename=self.use_server_filenames)

        fanclub_icon_url = fanclub_json["fanclub"]["icon"]["original"]
        if fanclub_icon_url:
            fanclub_icon_filename = os.path.join(fanclub_directory, "icon" + self.process_content_type(fanclub_icon_url))
            self.output("Downloading fanclub icon...\n")
            self.perform_download(fanclub_icon_url, fanclub_icon_filename, use_server_filename=self.use_server_filenames)

        background_url = fanclub_json["fanclub"]["background"]
        if background_url:
            background_filename = os.path.join(fanclub_directory, "background" + self.process_content_type(background_url))
            self.output("Downloading fanclub background...\n")
            self.perform_download(background_url, background_filename, use_server_filename=self.use_server_filenames)

    def download_fanclub(self, fanclub, limit=0):
        """Download a fanclub."""
        self.output("Downloading fanclub {}...\n".format(fanclub.id))
        post_ids = self.fetch_fanclub_posts(fanclub)

        if self.dump_metadata:
            self.download_fanclub_metadata(fanclub)

        for post_id in post_ids if limit == 0 else post_ids[:limit]:
            try:
                self.download_post(post_id)
            except KeyboardInterrupt:
                raise
            except Exception as e:
                self.output(f"Encountered an error downloading post. Skipping... ({e})\n")
                traceback.print_exc()
                continue

    def _post_summary_line(self, post_id, post_title, status):
        """Emit a single-line summary for the current post when in summary mode."""
        self.output("  Post {}: {} [{}]\n".format(post_id, post_title, status), level="summary")

    def download_followed_fanclubs(self, limit=0):
        """Download all followed fanclubs."""
        response = self.session.get(FANCLUBS_FOLLOWING_API)
        response.raise_for_status()
        fanclub_ids = json.loads(response.text)["fanclub_ids"]

        for fanclub_id in fanclub_ids:
            try:
                fanclub = FantiaClub(fanclub_id)
                self.download_fanclub(fanclub, limit)
            except KeyboardInterrupt:
                raise
            except Exception as e:
                self.output(f"Encountered an error downloading fanclub. Skipping... ({e})\n")
                traceback.print_exc()
                continue

    def download_paid_fanclubs(self, limit=0):
        """Download all fanclubs backed on a paid plan."""
        all_paid_fanclubs = []
        page_number = 1
        self.output("Collecting paid fanclubs...\n")
        while True:
            response = self.session.get(FANCLUBS_PAID_HTML.format(page_number))
            response.raise_for_status()
            response_page = BeautifulSoup(response.text, "html.parser")
            fanclub_links = response_page.select("div.mb-5-children > div:nth-of-type(1) a[href^=\"/fanclubs\"]")

            for fanclub_link in fanclub_links:
                fanclub_id = fanclub_link["href"].lstrip("/fanclubs/")
                all_paid_fanclubs.append(fanclub_id)
            if not fanclub_links:
                self.output("Collected {} fanclubs.\n".format(len(all_paid_fanclubs)))
                break
            else:
                page_number += 1

        for fanclub_id in all_paid_fanclubs:
            try:
                fanclub = FantiaClub(fanclub_id)
                self.download_fanclub(fanclub, limit)
            except:
                if self.continue_on_error:
                    self.output("Encountered an error downloading fanclub. Skipping...\n")
                    traceback.print_exc()
                    continue
                else:
                    raise

    def generate_report(self):
        """Print a download summary report from the SQLite database."""
        stats = self.db.get_report_stats()
        if stats is None:
            sys.stderr.write("Error: No database connection for --rate-report.\n")
            return

        o = stats["overall"]
        print("=" * 60)
        print("  FantiaDL Download Report")
        print("=" * 60)
        print("  Total posts:        {}".format(o["total_posts"]))
        print("  Completed:          {} ({}%)".format(o["completed_posts"],
            round(o["completed_posts"] / max(o["total_posts"], 1) * 100)))
        print("  Incomplete:         {}".format(o["incomplete_posts"]))
        print("  Total contents:     {}".format(o["total_contents"]))
        print("  Total URLs tracked: {}".format(o["total_urls"]))
        if o["earliest_posted"]:
            print("  Earliest post:      {}".format(
                dt.fromtimestamp(o["earliest_posted"]).strftime("%Y-%m-%d %H:%M")))
        if o["latest_posted"]:
            print("  Latest post:        {}".format(
                dt.fromtimestamp(o["latest_posted"]).strftime("%Y-%m-%d %H:%M")))
        if o["last_updated"]:
            print("  Last DB update:     {}".format(
                dt.fromtimestamp(o["last_updated"]).strftime("%Y-%m-%d %H:%M")))
        print("-" * 60)
        if stats["per_fanclub"]:
            print("  Per-fanclub breakdown:")
            print("  {:>6}  {:>10}  {:>10}  {}".format(
                "Posts", "Completed", "Incomplete", "Fanclub ID"))
            for fc in stats["per_fanclub"]:
                print("  {:>6}  {:>10}  {:>10}  {:>10}".format(
                    fc["total_posts"], fc["completed_posts"], fc["incomplete_posts"], fc["fanclub"]))
        print("=" * 60)

    def download_new_posts(self, post_limit=24):
        all_new_post_ids = []
        per_page = self.timeline_per_page
        total_pages = math.ceil(post_limit / per_page)
        page_number = 1
        has_next = True
        self.output("Downloading {} new posts...\n".format(post_limit))

        while has_next and not len(all_new_post_ids) >= post_limit:
            response = self._robust_request("GET", TIMELINES_API.format(page_number, per_page))
            response.raise_for_status()
            json_response = json.loads(response.text)

            posts = json_response["posts"]
            has_next = json_response["has_next"]
            for post in posts:
                if len(all_new_post_ids) >= post_limit:
                    break
                post_id = post["id"]
                all_new_post_ids.append(post_id)
            page_number += 1

        for post_id in all_new_post_ids:
            try:
                self.download_post(post_id)
            except KeyboardInterrupt:
                raise
            except Exception as e:
                self.output(f"Encountered an error downloading post. Skipping... ({e})\n")
                traceback.print_exc()
                continue

    def _robust_request(self, method, url, **kwargs):
        """Wrapper around requests to handle unexpected network disconnections and block-read failures."""
        if 'timeout' not in kwargs:
            kwargs['timeout'] = self.timeout  # 使用配置中的全局无响应超时限制

        attempt = 0
        while True:
            try:
                # We do not use self.session.request directly here because it is wrapped with _delayed_request.
                # Just call the wrapped one via self.session.get / post
                if method.upper() == "GET":
                    response = self.session.get(url, **kwargs)
                elif method.upper() == "HEAD":
                    response = self.session.head(url, **kwargs)
                else:
                    response = getattr(self.session, method.lower())(url, **kwargs)

                # Application-level rate-limit handling: ask the user when the
                # server-start throttling us instead of silently burning through
                # urllib3 retries (which would quickly exhaust and abort).
                if response.status_code == 429:
                    self._consecutive_429 += 1
                    attempt += 1
                    self.output("\n[RATE LIMIT] HTTP 429 Too Many Requests ({} consecutive).\n".format(self._consecutive_429))
                    if self.interactive and self.interactive_429_threshold > 0 and self._consecutive_429 >= self.interactive_429_threshold:
                        should_continue = _prompt_mod.ask(
                            "Fantia is rate-limiting requests. Keep waiting? (Default: continue)",
                            default=True,
                        )
                        if should_continue:
                            self._consecutive_429 = 0  # Reset since user confirmed
                        else:
                            raise SystemExit("Aborted by user due to persistent rate limiting.")
                    self.output("[SLEEP] Sleeping {}s before retrying...\n".format(self.rate_limit_wait))
                    time.sleep(self.rate_limit_wait)
                    if self.max_retries and attempt >= self.max_retries:
                        raise Exception("Max retries reached after rate limiting.")
                    continue

                self._consecutive_429 = 0

                # If there's content to evaluate, touching .content or .text will trigger the chunked read,
                # which can throw ChunkedEncodingError if the connection is cut halfway through parsing HTML.
                _ = response.content

                return response
            except requests.exceptions.RequestException as e:
                attempt += 1
                self.output(f"\n[NETWORK ERROR] Request failed (attempt {attempt}): {e}\n")
                if self.max_retries == 0 or attempt < self.max_retries:
                    wait_time = self.retry_wait_time
                    self.output(f"[SLEEP] Retrying request to {url} in {wait_time}s...\n")
                    time.sleep(wait_time)
                else:
                    self.output("[ERROR] Max retries reached for request.\n")
                    raise

    def fetch_post_metadata(self, post_id, csrf_token=None):
        """Fetch a post's API metadata without downloading its contents."""
        post_id = str(post_id)
        if post_id in self.post_metadata_cache:
            return self.post_metadata_cache[post_id]

        if csrf_token is None:
            post_html_response = self._robust_request("GET", POST_URL.format(post_id))
            post_html_response.raise_for_status()
            post_html = BeautifulSoup(post_html_response.text, "html.parser")
            csrf_token = post_html.select_one("meta[name=\"csrf-token\"]")["content"]

        response = self._robust_request("GET", POST_API.format(post_id), headers={
            "X-CSRF-Token": csrf_token,
            "X-Requested-With": "XMLHttpRequest"
        })
        response.raise_for_status()
        post_json = json.loads(response.text)["post"]
        self.post_metadata_cache[str(post_json["id"])] = post_json
        return post_json

    def build_fanclub_crawl_key(self, fanclub):
        payload = {
            "fanclub": str(fanclub.id),
            "month_limits": sorted(f"{year:04d}-{month:02d}" for year, month in self.month_limits),
        }
        digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
        return f"fanclub_posts:{digest}"

    def _row_get(self, row, key, default=None):
        try:
            return row[key]
        except (KeyError, IndexError, TypeError):
            return default

    def fetch_fanclub_posts(self, fanclub):
        """Iterate over a fanclub's HTML pages to fetch all post IDs."""
        all_posts = []
        page_number = 1
        oldest_month_start = None
        if self.month_limits:
            oldest_year, oldest_month = min(self.month_limits)
            oldest_month_start = dt(oldest_year, oldest_month, 1)

        self.output("Collecting fanclub posts...\n")
        crawl_key = None
        matched_post_ids = set()
        if self.month_limits:
            months = ", ".join(f"{year:04d}-{month:02d}" for year, month in self.month_limits)
            self.output(f"Filtering by post published month: {months}\n")
            if self.db.conn:
                crawl_key = self.build_fanclub_crawl_key(fanclub)
                state = self.db.find_crawl_state(crawl_key)
                all_posts = self.db.get_crawl_matched_post_ids(crawl_key)
                matched_post_ids = set(all_posts)
                if state and self._row_get(state, "completed"):
                    self.output(f"Found completed fanclub collection cache. Collected {len(all_posts)} posts.\n")
                    return all_posts
                if state:
                    page_number = max(1, int(self._row_get(state, "next_page", 1) or 1))
                    self.output(f"Resuming fanclub collection from page {page_number} ({len(all_posts)} matched cached).\n")
        while True:
            if crawl_key:
                self.db.update_crawl_state(crawl_key, fanclub.id, page_number, completed=0)
            response = self._robust_request("GET", FANCLUB_POSTS_HTML.format(fanclub.id, page_number))
            response.raise_for_status()
            response_page = BeautifulSoup(response.text, "html.parser")
            posts = response_page.select("div.post")
            csrf_node = response_page.select_one("meta[name=\"csrf-token\"]")
            csrf_token = csrf_node["content"] if csrf_node else None
            new_post_ids = []
            stop_after_page = False
            if self.month_limits and posts:
                self.output(f"Checking fanclub page {page_number} ({len(posts)} posts, {len(all_posts)} matched so far)...\n")
            for post_index, post in enumerate(posts, start=1):
                link = post.select_one("a.link-block")["href"]
                post_id = link.lstrip(POST_RELATIVE_URL)
                if self.month_limits:
                    if post_index == 1 or post_index % 10 == 0:
                        self.output(f"  Checking post metadata {post_index}/{len(posts)} on page {page_number}...\n")
                    date_node = post.select_one(".post-date .mr-5") or post.select_one(".post-date")
                    if date_node:
                        card_date = dt.strptime(date_node.text.strip(), "%Y-%m-%d %H:%M")
                        if card_date < oldest_month_start:
                            stop_after_page = True
                            continue
                    try:
                        cached_metadata = self.db.find_crawl_post_metadata(crawl_key, post_id) if crawl_key else None
                        if cached_metadata:
                            if self._row_get(cached_metadata, "error"):
                                continue
                            posted_at_string = self._row_get(cached_metadata, "posted_at")
                            matched_month = bool(self._row_get(cached_metadata, "matched_month"))
                        else:
                            post_metadata = self.fetch_post_metadata(post_id, csrf_token=csrf_token)
                            posted_at_string = post_metadata["posted_at"]
                            posted_at = parsedate_to_datetime(posted_at_string)
                            matched_month = (posted_at.year, posted_at.month) in self.month_limits
                            if crawl_key:
                                self.db.insert_crawl_post_metadata(
                                    crawl_key,
                                    post_id,
                                    page_number,
                                    post_index,
                                    posted_at_string,
                                    post_metadata.get("converted_at"),
                                    int(matched_month),
                                )
                    except Exception as e:
                        if self.continue_on_error:
                            self.output(f"Encountered an error checking post date for {post_id}. Skipping... ({e})\n")
                            if crawl_key:
                                self.db.insert_crawl_post_metadata(crawl_key, post_id, page_number, post_index, None, None, 0, error=str(e))
                            traceback.print_exc()
                            continue
                        raise
                    if matched_month and post_id not in matched_post_ids:
                        new_post_ids.append(post_id)
                        matched_post_ids.add(post_id)
                else:
                    new_post_ids.append(post_id)
            all_posts += new_post_ids
            if not posts or stop_after_page:
                if crawl_key:
                    self.db.update_crawl_state(crawl_key, fanclub.id, page_number, completed=1)
                self.output("Collected {} posts.\n".format(len(all_posts)))
                return all_posts
            else:
                if crawl_key:
                    self.db.update_crawl_state(crawl_key, fanclub.id, page_number + 1, completed=0)
                page_number += 1

    def perform_download(self, url, filepath, use_server_filename=False, append_server_extension=False):
        """Perform a download for the specified URL while showing progress.

        下载完成后按 verify_level 做完整性校验；校验失败则删除坏文件并重新下载，
        与网络错误共用同一重试计数。可用 --no-verify 关闭校验。
        """
        attempt = 0
        while True:
            try:
                self._perform_download_internal(url, filepath, use_server_filename, append_server_extension)
                # 下载成功，执行完整性校验
                if self.verify_downloads:
                    self._verify_downloaded_file(url, filepath, use_server_filename)
                return True  # Success
            except Exception as e:
                attempt += 1
                self.output(f"\n[DOWNLOAD ERROR] attempt {attempt}: {e}\n")
                # 校验失败会留下损坏文件，删除以便下次从零重下（而非续传坏分片）
                bad = getattr(e, "_bad_file", None)
                if bad:
                    self._remove_bad_file(bad)
                if self.max_retries == 0 or attempt < self.max_retries:
                    wait_time = self.retry_wait_time
                    self.output(f"[SLEEP] Retrying in {wait_time}s...\n")
                    time.sleep(wait_time)
                else:
                    self.output("[ERROR] Max retries reached. Failing this download.\n")
                    return False

    def _resolve_filepath(self, url, filepath, use_server_filename):
        """计算实际落盘路径（use_server_filename 时 _perform_download_internal 会用服务器文件名）。"""
        if not use_server_filename:
            return filepath
        url_path = unquote(url.split("?", 1)[0])
        return os.path.join(os.path.dirname(filepath), os.path.basename(url_path))

    def _remove_bad_file(self, target):
        """删除校验失败的文件及其分片，避免坏分片被继续追加。"""
        for p in (target, target + ".part"):
            try:
                if os.path.isfile(p):
                    os.remove(p)
                    self.output(f"[VERIFY] 已删除损坏文件 {p}\n")
            except OSError:
                pass

    def _verify_downloaded_file(self, url, filepath, use_server_filename):
        """对刚下载的文件做完整性校验，损坏则抛出带标记异常。"""
        try:
            from .verify import verify_file
        except ImportError:
            from verify import verify_file
        target = self._resolve_filepath(url, filepath, use_server_filename)
        if not os.path.isfile(target):
            return
        result = verify_file(target, level=self.verify_level)
        if not result.ok:
            self.output(f"[VERIFY FAIL] {target}: {result.reason}\n")
            err = Exception(f"完整性校验失败: {result.reason}")
            err._bad_file = target
            raise err
        self.output(f"[VERIFY OK] {target} ({result.size} B, {result.kind})\n")

    def _perform_download_internal(self, url, filepath, use_server_filename=False, append_server_extension=False):
        """Internal download logic."""
        url_path = unquote(url.split("?", 1)[0])
        server_filename = os.path.basename(url_path)
        filename = os.path.basename(filepath)
        if use_server_filename:
            filepath = os.path.join(os.path.dirname(filepath), server_filename)

        # Check if filename is in exclusion list
        if server_filename in self.exclusions:
            self.output("Server filename in exclusion list (skipping): {}\n".format(server_filename))
            return
        elif filename in self.exclusions:
            self.output("Filename in exclusion list (skipping): {}\n".format(filename))
            return

        if self.db.conn and self.db.is_url_downloaded(url_path):
            self.output("URL already downloaded. Skipping...\n")
            return

        # Start making requests later
        request = self._robust_request("HEAD", url, allow_redirects=True)
        if request.status_code == 404:
            self.output("Download URL returned 404. Skipping...\n")
            return
        request.raise_for_status()

        # Handle redirects so we can properly catch an excluded filename
        # Attachments typically route from fantia.jp/posts/#/download/#
        # Images typically are served directly from cc.fantia.jp
        # Metadata images typically are served from c.fantia.jp
        if request.url != url:
            url_path = unquote(request.url.split("?", 1)[0])
            server_filename = os.path.basename(url_path)
            if server_filename in self.exclusions:
                self.output("Server filename in exclusion list (skipping): {}\n".format(server_filename))
                return
            if use_server_filename:
                filepath = os.path.join(os.path.dirname(filepath), server_filename)

        if not use_server_filename and append_server_extension:
            filepath += guess_extension(request.headers["Content-Type"], url)

        file_size = int(request.headers.get("Content-Length", 0))
        
        incomplete_filename = filepath + ".part"
        
        # Cleanup interrupted/zombie files before comparing sizes
        if os.path.exists(incomplete_filename):
            self.output(f"Found orphaned partial file {incomplete_filename}. Resuming/overwriting.\n")
            
        if os.path.isfile(filepath):
            if os.stat(filepath).st_size == file_size:
                self.output("File found (skipping): {}\n".format(filepath))
                self.db.insert_url(url_path)
                return
            else:
                self.output(f"File size mismatch (local: {os.stat(filepath).st_size} bytes, remote: {file_size} bytes). Re-downloading...\n")
                os.remove(filepath)

        self.output("File: {}\n".format(filepath))

        downloaded = 0
        try:
            with open(incomplete_filename, "wb" if not os.path.exists(incomplete_filename) else "ab") as file:
                # Calculate how much is already downloaded to resume using Range header
                initial_size = 0
                if os.path.exists(incomplete_filename):
                    initial_size = os.path.getsize(incomplete_filename)
                
                headers = {}
                if initial_size > 0:
                    headers['Range'] = f'bytes={initial_size}-'
                    self.output(f"Resuming download from {initial_size} bytes...\n")
                    
                request = self.session.get(url, stream=True, headers=headers, timeout=self.timeout)
                request.raise_for_status()
                
                # Configure low-level socket timeout to prevent iter_content from hanging indefinitely
                # when proxies switch nodes or connection stalls during stream transfer.
                try:
                    if request.raw and request.raw.connection and request.raw.connection.sock:
                        request.raw.connection.sock.settimeout(self.timeout)
                except Exception:
                    pass
                
                # Check if server actually supports Range
                if initial_size > 0 and request.status_code != 206:
                    self.output("Server doesn't support resume. Restarting from scratch...\n")
                    file.seek(0)
                    file.truncate()
                    initial_size = 0
                
                downloaded = initial_size
                file_size_total = file_size if initial_size == 0 else (initial_size + int(request.headers.get("Content-Length", 0)))
                
                for chunk in request.iter_content(self.chunk_size):
                    if chunk:
                        downloaded += len(chunk)
                        file.write(chunk)
                        done = int(25 * downloaded / file_size_total)
                        percent = int(100 * downloaded / file_size_total)
                        self.output("\r|{0}{1}| {2}% ".format("\u2588" * done, " " * (25 - done), percent))
            self.output("\n")
        except Exception as e:
            self.output("\n[ERROR] Connection broken or network error during file download: {}\n".format(e))
            if os.path.exists(incomplete_filename):
                if self.keep_partial_files:
                    self.output(f"Leaving partial file {incomplete_filename} to be resumed next time.\n")
                else:
                    try:
                        os.remove(incomplete_filename)
                        self.output(f"Removed partial file {incomplete_filename} (keep_partial_files=False).\n")
                    except OSError:
                        pass
            raise  # Re-raise so the post-level error handler can catch it or retry it
            
        if downloaded != file_size_total:
            raise Exception("Downloaded file size mismatch (expected {}, got {})".format(file_size_total, downloaded))

        if os.path.exists(filepath):
            os.remove(filepath)
        os.rename(incomplete_filename, filepath)

        self.db.insert_url(url_path)

        modification_time_string = request.headers["Last-Modified"]
        modification_time = int(dt.strptime(modification_time_string, "%a, %d %b %Y %H:%M:%S %Z").timestamp())
        if modification_time:
            access_time = int(time.time())
            os.utime(filepath, times=(access_time, modification_time))
            
        self._sleep(self.file_min_delay, self.file_max_delay, reason="after file download")

    def download_photo(self, photo_url, photo_counter, gallery_directory):
        """Download a photo to the post's directory."""
        try:
            extension = self.process_content_type(photo_url)
            filename = os.path.join(gallery_directory, str(photo_counter) + extension) if gallery_directory else str()
            return self.perform_download(photo_url, filename, use_server_filename=self.use_server_filenames)
        except Exception as e:
            self.output(f"\n[ERROR] Failed to download photo: {e}\n")
            return False

    def download_file(self, download_url, filename, post_directory):
        """Download a file to the post's directory."""
        try:
            return self.perform_download(download_url, filename, use_server_filename=True) # Force serve filenames to prevent duplicate collision
        except Exception as e:
            self.output(f"\n[ERROR] Failed to download file: {e}\n")
            return False

    def download_post_content(self, post_json, post_directory, post_title):
        """Parse the post's content to determine whether to save the content as a photo gallery or file."""
        self.output(f"> Content {post_json['id']}\n")

        if self.db.conn and self.db.is_post_content_downloaded(post_json["id"]):
            self.output("Post content already downloaded. Skipping...\n")
            return True

        if post_json["visible_status"] != "visible":
            self.output("Post content not available on current plan. Skipping...\n")
            # If we are explicitly skipping paid content via config, we consider this post_content skipped successfully
            # so the rest of the post can still be marked as "complete" under the skip_paid_content rules.
            # But if skip_paid_content is False (we WANT paid content), then we must return False here
            # so the post is NOT marked complete and we retry it next time.
            return self.skip_paid_content

        content_complete = True
        try:
            if post_json.get("category"):
                if post_json["category"] == "photo_gallery":
                    photo_gallery = post_json["post_content_photos"]
                    photo_counter = 0
                    gallery_directory = os.path.join(post_directory, sanitize_for_path(post_title))
                    os.makedirs(gallery_directory, exist_ok=True)
                    for photo in photo_gallery:
                        photo_url = photo["url"]["original"]
                        if not self.download_photo(photo_url, photo_counter, gallery_directory):
                            content_complete = False
                        photo_counter += 1
                elif post_json["category"] == "file":
                    filename = os.path.join(post_directory, post_json["filename"])
                    download_url = urljoin(POSTS_URL, post_json["download_uri"])
                    if not self.download_file(download_url, filename, post_directory):
                        content_complete = False
                elif post_json["category"] == "embed":
                    if self.parse_for_external_links:
                        # TODO: Check what URLs are allowed as embeds
                        link_as_list = [post_json["embed_url"]]
                        self.output("Adding embedded link {0} to {1}.\n".format(post_json["embed_url"], CRAWLJOB_FILENAME))
                        build_crawljob(link_as_list, self.directory, post_directory)
                elif post_json["category"] == "blog":
                    blog_comment = post_json["comment"]
                    blog_json = json.loads(blog_comment)
                    photo_counter = 0
                    gallery_directory = os.path.join(post_directory, sanitize_for_path(post_title))
                    os.makedirs(gallery_directory, exist_ok=True)
                    for op in blog_json["ops"]:
                        if type(op["insert"]) is dict and op["insert"].get("fantiaImage"):
                            photo_url = urljoin(BASE_URL, op["insert"]["fantiaImage"]["original_url"])
                            if not self.download_photo(photo_url, photo_counter, gallery_directory):
                                content_complete = False
                            photo_counter += 1
                else:
                    self.output("Post content category \"{}\" is not supported. Skipping...\n".format(post_json.get("category")))
                    return True
        except Exception as e:
            self.output(f"\n[ERROR] Exception processing post content {post_json['id']}: {e}\n")
            traceback.print_exc()
            content_complete = False

        if content_complete:
            self.db.insert_post_content(post_json["id"], post_json["parent_post"]["url"].rsplit("/", 1)[1], post_json["title"], post_json["category"], post_json["foreign_plan_price"], post_json["currency_code"])

        if self.parse_for_external_links:
            post_description = post_json["comment"] or ""
            self.parse_external_links(post_description, os.path.abspath(post_directory))

        return content_complete

    def download_thumbnail(self, thumb_url, post_directory):
        """Download a thumbnail to the post's directory."""
        try:
            extension = self.process_content_type(thumb_url)
            filename = os.path.join(post_directory, "thumb" + extension)
            return self.perform_download(thumb_url, filename, use_server_filename=self.use_server_filenames)
        except Exception as e:
            self.output(f"\n[ERROR] Failed to download thumbnail: {e}\n")
            return False

    def download_post(self, post_id):
        """Download a post to its own directory."""
        db_post = self.db.find_post(post_id) if self.db.conn else None
        
        # If the bypass flag is true and the post is completely downloaded, skip making ANY HTTP requests
        if self.db_bypass_post_check and db_post and db_post["download_complete"]:
            # Optionally keep it quiet or just print a brief skip message
            self.output(f"Post {post_id} already marked complete in DB. Fast skipping...\n")
            return

        self.output("Downloading post {}...\n".format(post_id), level="detail")

        post_json = self.fetch_post_metadata(post_id)

        post_id = post_json["id"]
        post_creator = post_json["fanclub"]["creator_name"]
        post_title = post_json["title"]
        post_contents = post_json["post_contents"]

        post_posted_at = int(parsedate_to_datetime(post_json["posted_at"]).timestamp())
        post_converted_at = int(dt.fromisoformat(post_json["converted_at"]).timestamp()) if post_json["converted_at"] else post_posted_at

        if self.db.conn and db_post and db_post["download_complete"]:
            # Check if we were skipping paid content previously, but now we are not
            db_skip_paid_content = db_post["skip_paid_content"] if "skip_paid_content" in db_post.keys() else 1
            if not self.skip_paid_content and db_skip_paid_content:
                self.output("Post was previously downloaded with skip_paid_content=True, but now it is False. Re-checking post...\n", level="detail")
                self.db.update_post_download_complete(post_id, download_complete=0, skip_paid_content=int(self.skip_paid_content))
                
            # Check if the post date changed, which may indicate new contents were added
            has_new_visible_content = False
            for content in post_contents:
                if content["visible_status"] == "visible" and not self.db.is_post_content_downloaded(content["id"]):
                    has_new_visible_content = True
                    break

            if not self.db_bypass_post_check and db_post["converted_at"] != post_converted_at:
                self.output("Post date does not match date in database. Checking for new contents...\n", level="detail")
                self.db.update_post_download_complete(post_id, download_complete=0, skip_paid_content=int(self.skip_paid_content))
                self.db.update_post_converted_at(post_id, post_converted_at)
            elif has_new_visible_content:
                self.output("Found new visible content not present in database. Re-checking post...\n", level="detail")
                self.db.update_post_download_complete(post_id, download_complete=0, skip_paid_content=int(self.skip_paid_content))
            else:
                self.output("Post appears to have been downloaded completely. Skipping...\n", level="detail")
                self._sleep(self.post_min_delay, self.post_max_delay, reason="after processing post")
                return
        if self.db.conn and not db_post:
            self.db.insert_post(post_id, post_title, post_json["fanclub"]["id"], post_posted_at, post_converted_at, skip_paid_content=int(self.skip_paid_content))

        post_directory_title = sanitize_for_path(str(post_id))
        post_creator = sanitize_for_path(post_creator)

        # Build the per-post directory (either from a template or the default layout).
        if self.dir_template:
            post_directory = self._render_dir_template(self.dir_template, fanclub=post_creator, post_id=post_id, title=post_title, post_json=post_json)
        else:
            post_directory = os.path.join(self.directory, post_creator, post_directory_title)
        os.makedirs(post_directory, exist_ok=True)

        post_titles = self.collect_post_titles(post_json)

        if self.dump_metadata:
            self.save_metadata(post_json, post_directory)
        if self.mark_incomplete_posts:
            self.mark_incomplete_post(post_json, post_directory)
        if self.download_thumb and post_json["thumb"]:
            self.download_thumbnail(post_json["thumb"]["original"], post_directory)
        if self.parse_for_external_links:
            # Main post
            post_description = post_json["comment"] or ""
            self.parse_external_links(post_description, os.path.abspath(post_directory))

        download_complete_counter = 0
        for post_index, post in enumerate(post_contents):
            post_title = post_titles[post_index]
            if self.download_post_content(post, post_directory, post_title):
                download_complete_counter += 1
        if self.db.conn and download_complete_counter == len(post_contents):
            self.output("All post content appears to have been downloaded. Marking as complete in database...\n", level="detail")
            self.db.update_post_download_complete(post_id, skip_paid_content=int(self.skip_paid_content))

        if not os.listdir(post_directory):
            self.output("No content downloaded for post {}. Deleting directory.\n".format(post_id), level="detail")
            os.rmdir(post_directory)

        self._post_summary_line(post_id, post_title, "complete")
        self._sleep(self.post_min_delay, self.post_max_delay, reason="after processing post")

    def parse_external_links(self, post_description, post_directory):
        """Parse the post description for external links, e.g. Mega and Google Drive links."""
        link_matches = EXTERNAL_LINKS_RE.findall(post_description)
        if self.max_external_links and len(link_matches) > self.max_external_links:
            self.output("Skipping external link collection: found {} links but max_external_links is {}.\n".format(len(link_matches), self.max_external_links))
            return
        if link_matches:
            self.output("Found {} external link(s) in post. Saving...\n".format(len(link_matches)))
            build_crawljob(link_matches, self.directory, post_directory)

    def save_metadata(self, metadata, directory):
        """Save the metadata for a post to the post's directory."""
        filename = os.path.join(directory, "metadata.json")
        with open(filename, "w", encoding='utf-8') as file:
            json.dump(metadata, file, sort_keys=True, ensure_ascii=False, indent=4)

    def mark_incomplete_post(self, post_metadata, post_directory):
        """Mark incomplete posts with a .incomplete file."""
        is_incomplete = False
        incomplete_filename = os.path.join(post_directory, ".incomplete")
        for post in post_metadata["post_contents"]:
            if post["visible_status"] != "visible":
                is_incomplete = True
                break
        if is_incomplete:
            if not os.path.exists(incomplete_filename):
                open(incomplete_filename, 'a').close()
        else:
            if os.path.exists(incomplete_filename):
                os.remove(incomplete_filename)


def guess_extension(mimetype, download_url):
    """
    Guess the file extension from the mimetype or force a specific extension for certain mimetypes.
    If the mimetype returns no found extension, guess based on the download URL.
    """
    extension = MIMETYPES.get(mimetype) or mimetypes.guess_extension(mimetype, strict=True)
    # Generic/binary mimetypes ("application/octet-stream", "application/zip",
    # etc.) map to unhelpful extensions like ".bin" — prefer the URL path's
    # extension when one exists.
    if extension in (".bin", ".zip"):
        try:
            path = urlparse(download_url).path
            url_extension = os.path.splitext(path)[1]
            extension = url_extension or ".unknown"
        except IndexError:
            extension = ".unknown"
    return extension or ".unknown"

def sanitize_for_path(value, replace=' '):
    """Remove potentially illegal characters from a path."""
    sanitized = re.sub(r'[<>\"\?\\\/\*:|]', replace, value)
    sanitized = sanitized.translate(UNICODE_CONTROL_MAP)
    return re.sub(r'[\s.]+$', '', sanitized)

def build_crawljob(links, root_directory, post_directory):
    """Append to a root .crawljob file with external links gathered from a post."""
    filename = os.path.join(root_directory, CRAWLJOB_FILENAME)
    with open(filename, "a", encoding="utf-8") as file:
        for link in links:
            crawl_dict = {
                "packageName": "Fantia",
                "text": link,
                "downloadFolder": post_directory,
                "enabled": "true",
                "autoStart": "true",
                "forcedStart": "true",
                "autoConfirm": "true",
                "addOfflineLink": "true",
                "extractAfterDownload": "false"
            }

            for key, value in crawl_dict.items():
                file.write(key + "=" + value + "\n")
            file.write("\n")
