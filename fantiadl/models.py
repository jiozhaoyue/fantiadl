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

TIMELINES_API = "https://fantia.jp/api/v1/me/timelines/posts?page={}&per=24"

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
    def __init__(self, session_arg, chunk_size=1024 * 1024 * 5, dump_metadata=False, parse_for_external_links=False, download_thumb=False, directory=None, quiet=True, continue_on_error=False, use_server_filenames=False, mark_incomplete_posts=False, month_limit=None, exclude_file=None, db_path=None, db_bypass_post_check=False, request_min_delay=0, request_max_delay=0, post_min_delay=0, post_max_delay=0, file_min_delay=0, file_max_delay=0, max_retries=15, proxy=None, timeout=30, retry_wait_time=3, skip_paid_content=True):
        # self.email = email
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

        self.initialize_session()
        self.login()
        self.create_exclusions()

    def _sleep(self, min_d, max_d, reason=""):
        if min_d > 0 or max_d > 0:
            import random
            delay = random.uniform(min_d, max(min_d, max_d))
            if delay > 0:
                self.output(f"[SLEEP] Waiting {delay:.2f}s {reason}...\n")
                time.sleep(delay)

    def output(self, output):
        """Write output to the console."""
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

        self.session.headers.update({"User-Agent": USER_AGENT})
        # Using a very high retry count to survive network outages / proxy switching
        retries = Retry(
            total=self.max_retries,
            connect=self.max_retries,
            read=self.max_retries,
            status_forcelist=[408, 429, 500, 502, 503, 504, 507, 508],
            backoff_factor=0, # Removed the exponential backoff delay at the urllib3 level
            raise_on_status=True
        )
        self.session.mount("http://", HTTPAdapter(max_retries=retries))
        self.session.mount("https://", HTTPAdapter(max_retries=retries))

        # Wrap requests to inject delay
        original_request = self.session.request
        def _delayed_request(method, url, **kwargs):
            self._sleep(self.request_min_delay, self.request_max_delay, reason="before HTTP request")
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

    def download_new_posts(self, post_limit=24):
        all_new_post_ids = []
        total_pages = math.ceil(post_limit / 24)
        page_number = 1
        has_next = True
        self.output("Downloading {} new posts...\n".format(post_limit))

        while has_next and not len(all_new_post_ids) >= post_limit:
            response = self._robust_request("GET", TIMELINES_API.format(page_number))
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

    def fetch_post_metadata(self, post_id):
        """Fetch a post's API metadata without downloading its contents."""
        post_id = str(post_id)
        if post_id in self.post_metadata_cache:
            return self.post_metadata_cache[post_id]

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

    def fetch_fanclub_posts(self, fanclub):
        """Iterate over a fanclub's HTML pages to fetch all post IDs."""
        all_posts = []
        page_number = 1
        oldest_month_start = None
        if self.month_limits:
            oldest_year, oldest_month = min(self.month_limits)
            oldest_month_start = dt(oldest_year, oldest_month, 1)

        self.output("Collecting fanclub posts...\n")
        while True:
            response = self._robust_request("GET", FANCLUB_POSTS_HTML.format(fanclub.id, page_number))
            response.raise_for_status()
            response_page = BeautifulSoup(response.text, "html.parser")
            posts = response_page.select("div.post")
            new_post_ids = []
            stop_after_page = False
            for post in posts:
                link = post.select_one("a.link-block")["href"]
                post_id = link.lstrip(POST_RELATIVE_URL)
                if self.month_limits:
                    date_node = post.select_one(".post-date .mr-5") or post.select_one(".post-date")
                    if date_node:
                        card_date = dt.strptime(date_node.text.strip(), "%Y-%m-%d %H:%M")
                        if card_date < oldest_month_start:
                            stop_after_page = True
                            continue
                    try:
                        post_metadata = self.fetch_post_metadata(post_id)
                        posted_at = parsedate_to_datetime(post_metadata["posted_at"])
                    except Exception as e:
                        if self.continue_on_error:
                            self.output(f"Encountered an error checking post date for {post_id}. Skipping... ({e})\n")
                            traceback.print_exc()
                            continue
                        raise
                    if (posted_at.year, posted_at.month) in self.month_limits:
                        new_post_ids.append(post_id)
                else:
                    new_post_ids.append(post_id)
            all_posts += new_post_ids
            if not posts or stop_after_page:
                self.output("Collected {} posts.\n".format(len(all_posts)))
                return all_posts
            else:
                page_number += 1

    def perform_download(self, url, filepath, use_server_filename=False, append_server_extension=False):
        """Perform a download for the specified URL while showing progress."""
        attempt = 0
        while True:
            try:
                self._perform_download_internal(url, filepath, use_server_filename, append_server_extension)
                return True  # Success
            except Exception as e:
                attempt += 1
                self.output(f"\n[NETWORK ERROR] Download failed (attempt {attempt}): {e}\n")
                if self.max_retries == 0 or attempt < self.max_retries:
                    wait_time = self.retry_wait_time  # 使用配置中的重试等待时间
                    self.output(f"[SLEEP] Retrying in {wait_time}s...\n")
                    time.sleep(wait_time)
                else:
                    self.output("[ERROR] Max retries reached. Failing this download.\n")
                    return False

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
                self.output(f"Leaving partial file {incomplete_filename} to be resumed next time.\n")
            raise  # Re-raise so the post-level error handler can catch it or retry it
            
        if downloaded != file_size_total:
            raise Exception("Downloaded file size mismatch (expected {}, got {})".format(file_size_total, downloaded))
            raise Exception("Downloaded file size mismatch (expected {}, got {})".format(file_size, downloaded))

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

        self.output("Downloading post {}...\n".format(post_id))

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
                self.output("Post was previously downloaded with skip_paid_content=True, but now it is False. Re-checking post...\n")
                self.db.update_post_download_complete(post_id, download_complete=0, skip_paid_content=int(self.skip_paid_content))
                
            # Check if the post date changed, which may indicate new contents were added
            has_new_visible_content = False
            for content in post_contents:
                if content["visible_status"] == "visible" and not self.db.is_post_content_downloaded(content["id"]):
                    has_new_visible_content = True
                    break

            if not self.db_bypass_post_check and db_post["converted_at"] != post_converted_at:
                self.output("Post date does not match date in database. Checking for new contents...\n")
                self.db.update_post_download_complete(post_id, download_complete=0, skip_paid_content=int(self.skip_paid_content))
                self.db.update_post_converted_at(post_id, post_converted_at)
            elif has_new_visible_content:
                self.output("Found new visible content not present in database. Re-checking post...\n")
                self.db.update_post_download_complete(post_id, download_complete=0, skip_paid_content=int(self.skip_paid_content))
            else:
                self.output("Post appears to have been downloaded completely. Skipping...\n")
                self._sleep(self.post_min_delay, self.post_max_delay, reason="after processing post")
                return
        if self.db.conn and not db_post:
            self.db.insert_post(post_id, post_title, post_json["fanclub"]["id"], post_posted_at, post_converted_at, skip_paid_content=int(self.skip_paid_content))

        post_directory_title = sanitize_for_path(str(post_id))

        post_directory = os.path.join(self.directory, sanitize_for_path(post_creator), post_directory_title)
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
            self.output("All post content appears to have been downloaded. Marking as complete in database...\n")
            self.db.update_post_download_complete(post_id, skip_paid_content=int(self.skip_paid_content))

        if not os.listdir(post_directory):
            self.output("No content downloaded for post {}. Deleting directory.\n".format(post_id))
            os.rmdir(post_directory)
            
        self._sleep(self.post_min_delay, self.post_max_delay, reason="after processing post")

    def parse_external_links(self, post_description, post_directory):
        """Parse the post description for external links, e.g. Mega and Google Drive links."""
        link_matches = EXTERNAL_LINKS_RE.findall(post_description)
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
    if not extension:
        try:
            path = urlparse(download_url).path
            extension = os.path.splitext(path)[1]
        except IndexError:
            extension = ".unknown"
    return extension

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
