#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""HTTP transport, retry/backoff policy, authentication, and resumable stream downloader."""

from datetime import datetime as dt
import http.cookiejar
import os
import random
import sys
import threading
import time
from urllib.parse import unquote

import requests
from requests.adapters import HTTPAdapter, Retry

from .constants import (
    DEFAULT_CHUNK_SIZE,
    DEFAULT_CONCURRENCY,
    DOMAIN,
    FAST_FAIL_STATUS_CODES,
    ME_API,
    USER_AGENT,
)
from .fs import guess_extension
from . import prompt as _prompt_mod


class PermanentHTTPError(requests.exceptions.HTTPError):
    """Raised on non-retryable HTTP client status codes (401/403/404/410)."""


class FantiaTransport:
    """Encapsulates session management, retries, 429 rate-limit handling, and file streaming."""

    def __init__(
        self,
        session_arg="",
        *,
        proxy=None,
        user_agent=None,
        timeout=30,
        max_retries=15,
        retry_wait_time=3,
        request_min_delay=0,
        request_max_delay=0,
        file_min_delay=0,
        file_max_delay=0,
        request_jitter=0,
        interactive_429_threshold=3,
        rate_limit_wait=180,
        interactive=True,
        chunk_size=DEFAULT_CHUNK_SIZE,
        keep_partial_files=True,
        concurrency=DEFAULT_CONCURRENCY,
        output_fn=None,
    ):
        self.session_arg = session_arg
        self.proxy = proxy
        self.user_agent = user_agent
        self.timeout = timeout
        self.max_retries = max_retries
        self.retry_wait_time = retry_wait_time
        self.request_min_delay = request_min_delay
        self.request_max_delay = request_max_delay
        self.file_min_delay = file_min_delay
        self.file_max_delay = file_max_delay
        self.request_jitter = max(0.0, float(request_jitter))
        self.interactive_429_threshold = max(0, int(interactive_429_threshold))
        self.rate_limit_wait = max(0, float(rate_limit_wait))
        self.interactive = bool(interactive)
        self.chunk_size = chunk_size
        self.keep_partial_files = bool(keep_partial_files)
        self.concurrency = max(1, int(concurrency))
        self._output = output_fn or (lambda msg, level=None: None)

        self._consecutive_429 = 0
        self._rate_limit_lock = threading.Lock()
        self.session = None
        self.initialize_session()

    def sleep(self, min_d, max_d, reason=""):
        if min_d > 0 or max_d > 0:
            delay = random.uniform(min_d, max(min_d, max_d))
            if delay > 0:
                self._output(f"[SLEEP] Waiting {delay:.2f}s {reason}...\n")
                time.sleep(delay)

    def initialize_session(self):
        """Initialize requests.Session with pooled HTTPAdapters, proxy, UA, and delay hook."""
        self.session = requests.session()

        if self.proxy:
            if self.proxy.lower() in ["direct", "none", ""]:
                self.session.trust_env = False
                self.session.proxies = {"http": None, "https": None}
            else:
                self.session.proxies = {"http": self.proxy, "https": self.proxy}

        self.session.headers.update({"User-Agent": self.user_agent or USER_AGENT})
        # 429 is handled at the application level so we can apply rate_limit_wait
        # and interactive prompts rather than burning urllib3 retries.
        retries = Retry(
            total=self.max_retries,
            connect=self.max_retries,
            read=self.max_retries,
            status_forcelist=[408, 500, 502, 503, 504, 507, 508],
            backoff_factor=0,
            raise_on_status=True,
        )
        pool_size = max(16, self.concurrency * 4)
        adapter = HTTPAdapter(
            max_retries=retries,
            pool_connections=pool_size,
            pool_maxsize=pool_size,
        )
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)

        original_request = self.session.request

        def _delayed_request(method, url, **kwargs):
            self.sleep(self.request_min_delay, self.request_max_delay, reason="before HTTP request")
            if self.request_jitter > 0:
                time.sleep(random.uniform(0, self.request_jitter))
            return original_request(method, url, **kwargs)

        self.session.request = _delayed_request

    def login(self):
        """Authenticate session with cookies.txt or raw _session_id cookie."""
        try:
            with open(self.session_arg, "r"):
                cookies = http.cookiejar.MozillaCookieJar(self.session_arg)
                cookies.load()
                self.session.cookies = cookies
        except FileNotFoundError:
            login_cookie = requests.cookies.create_cookie(
                domain=DOMAIN, name="_session_id", value=self.session_arg
            )
            self.session.cookies.set_cookie(login_cookie)

        check_user = self.session.get(ME_API)
        if not (check_user.ok or check_user.status_code == 304):
            sys.exit("Error: Invalid session. Please verify your session cookie")

    def request(self, method, url, **kwargs):
        """Execute an HTTP request with thread-safe 429 handling and resilient retries."""
        if "timeout" not in kwargs:
            kwargs["timeout"] = self.timeout

        attempt = 0
        while True:
            try:
                method_upper = method.upper()
                if method_upper == "GET":
                    response = self.session.get(url, **kwargs)
                elif method_upper == "HEAD":
                    response = self.session.head(url, **kwargs)
                else:
                    response = getattr(self.session, method.lower())(url, **kwargs)

                if response.status_code == 429:
                    with self._rate_limit_lock:
                        self._consecutive_429 += 1
                        count_429 = self._consecutive_429
                        attempt += 1
                        self._output(
                            "\n[RATE LIMIT] HTTP 429 Too Many Requests ({} consecutive).\n".format(count_429)
                        )
                        if (
                            self.interactive
                            and self.interactive_429_threshold > 0
                            and count_429 >= self.interactive_429_threshold
                        ):
                            should_continue = _prompt_mod.ask(
                                "Fantia is rate-limiting requests. Keep waiting? (Default: continue)",
                                default=True,
                            )
                            if should_continue:
                                self._consecutive_429 = 0
                            else:
                                raise SystemExit("Aborted by user due to persistent rate limiting.")
                    self._output("[SLEEP] Sleeping {}s before retrying...\n".format(self.rate_limit_wait))
                    time.sleep(self.rate_limit_wait)
                    if self.max_retries and attempt >= self.max_retries:
                        raise Exception("Max retries reached after rate limiting.")
                    continue

                with self._rate_limit_lock:
                    self._consecutive_429 = 0

                # Touch .content to catch mid-stream ChunkedEncodingError inside retry loop.
                _ = response.content
                return response
            except requests.exceptions.RequestException as e:
                attempt += 1
                self._output(f"\n[NETWORK ERROR] Request failed (attempt {attempt}): {e}\n")
                if self.max_retries == 0 or attempt < self.max_retries:
                    wait_time = self.retry_wait_time
                    self._output(f"[SLEEP] Retrying request to {url} in {wait_time}s...\n")
                    time.sleep(wait_time)
                else:
                    self._output("[ERROR] Max retries reached for request.\n")
                    raise

    def probe_content_type(self, url):
        """Determine file extension from Content-Type header via HEAD."""
        url_header = self.session.head(url, allow_redirects=True)
        mimetype = url_header.headers["Content-Type"]
        return guess_extension(mimetype, url)

    def download_file_resumable(
        self,
        url,
        filepath,
        *,
        use_server_filename=False,
        append_server_extension=False,
        exclusions=(),
        db=None,
        show_progress_bar=True,
    ):
        """Download a single URL to filepath with retries, Range resume, and fast-fail 4xx."""
        attempt = 0
        while True:
            try:
                self._download_stream_once(
                    url,
                    filepath,
                    use_server_filename=use_server_filename,
                    append_server_extension=append_server_extension,
                    exclusions=exclusions,
                    db=db,
                    show_progress_bar=show_progress_bar,
                )
                return True
            except PermanentHTTPError as e:
                self._output(f"\n[HTTP ERROR] Non-retryable error for {url}: {e}\n")
                return False
            except Exception as e:
                attempt += 1
                self._output(f"\n[NETWORK ERROR] Download failed (attempt {attempt}): {e}\n")
                if self.max_retries == 0 or attempt < self.max_retries:
                    wait_time = self.retry_wait_time
                    self._output(f"[SLEEP] Retrying in {wait_time}s...\n")
                    time.sleep(wait_time)
                else:
                    self._output("[ERROR] Max retries reached. Failing this download.\n")
                    return False

    def _download_stream_once(
        self,
        url,
        filepath,
        *,
        use_server_filename=False,
        append_server_extension=False,
        exclusions=(),
        db=None,
        show_progress_bar=True,
    ):
        url_path = unquote(url.split("?", 1)[0])
        server_filename = os.path.basename(url_path)
        filename = os.path.basename(filepath)
        if use_server_filename:
            filepath = os.path.join(os.path.dirname(filepath), server_filename)

        if server_filename in exclusions:
            self._output("Server filename in exclusion list (skipping): {}\n".format(server_filename))
            return
        elif filename in exclusions:
            self._output("Filename in exclusion list (skipping): {}\n".format(filename))
            return

        if db is not None and db.conn and db.is_url_downloaded(url_path):
            self._output("URL already downloaded. Skipping...\n")
            return

        head_resp = self.request("HEAD", url, allow_redirects=True)
        if head_resp.status_code == 404:
            self._output("Download URL returned 404. Skipping...\n")
            return
        if head_resp.status_code in FAST_FAIL_STATUS_CODES:
            raise PermanentHTTPError(f"HTTP {head_resp.status_code} for {url}", response=head_resp)
        head_resp.raise_for_status()

        if head_resp.url != url:
            url_path = unquote(head_resp.url.split("?", 1)[0])
            server_filename = os.path.basename(url_path)
            if server_filename in exclusions:
                self._output("Server filename in exclusion list (skipping): {}\n".format(server_filename))
                return
            if use_server_filename:
                filepath = os.path.join(os.path.dirname(filepath), server_filename)

        if not use_server_filename and append_server_extension:
            filepath += guess_extension(head_resp.headers["Content-Type"], url)

        file_size = int(head_resp.headers.get("Content-Length", 0))
        incomplete_filename = filepath + ".part"

        if os.path.exists(incomplete_filename):
            self._output(f"Found orphaned partial file {incomplete_filename}. Resuming/overwriting.\n")

        if os.path.isfile(filepath):
            if os.stat(filepath).st_size == file_size:
                self._output("File found (skipping): {}\n".format(filepath))
                if db is not None:
                    db.insert_url(url_path)
                return
            else:
                self._output(
                    f"File size mismatch (local: {os.stat(filepath).st_size} bytes, remote: {file_size} bytes). Re-downloading...\n"
                )
                os.remove(filepath)

        self._output("File: {}\n".format(filepath))

        downloaded = 0
        try:
            with open(incomplete_filename, "wb" if not os.path.exists(incomplete_filename) else "ab") as file:
                initial_size = os.path.getsize(incomplete_filename) if os.path.exists(incomplete_filename) else 0
                headers = {}
                if initial_size > 0:
                    headers["Range"] = f"bytes={initial_size}-"
                    self._output(f"Resuming download from {initial_size} bytes...\n")

                stream_resp = self.session.get(url, stream=True, headers=headers, timeout=self.timeout)
                if stream_resp.status_code in FAST_FAIL_STATUS_CODES:
                    raise PermanentHTTPError(f"HTTP {stream_resp.status_code} for {url}", response=stream_resp)
                stream_resp.raise_for_status()

                try:
                    if stream_resp.raw and stream_resp.raw.connection and stream_resp.raw.connection.sock:
                        stream_resp.raw.connection.sock.settimeout(self.timeout)
                except Exception:
                    pass

                if initial_size > 0 and stream_resp.status_code != 206:
                    self._output("Server doesn't support resume. Restarting from scratch...\n")
                    file.seek(0)
                    file.truncate()
                    initial_size = 0

                downloaded = initial_size
                file_size_total = (
                    file_size
                    if initial_size == 0
                    else (initial_size + int(stream_resp.headers.get("Content-Length", 0)))
                )

                for chunk in stream_resp.iter_content(self.chunk_size):
                    if chunk:
                        downloaded += len(chunk)
                        file.write(chunk)
                        if show_progress_bar and file_size_total > 0:
                            done = int(25 * downloaded / file_size_total)
                            percent = int(100 * downloaded / file_size_total)
                            self._output("\r|{0}{1}| {2}% ".format("\u2588" * done, " " * (25 - done), percent))
            if show_progress_bar:
                self._output("\n")
        except Exception as e:
            self._output("\n[ERROR] Connection broken or network error during file download: {}\n".format(e))
            if os.path.exists(incomplete_filename):
                if self.keep_partial_files:
                    self._output(f"Leaving partial file {incomplete_filename} to be resumed next time.\n")
                else:
                    try:
                        os.remove(incomplete_filename)
                        self._output(f"Removed partial file {incomplete_filename} (keep_partial_files=False).\n")
                    except OSError:
                        pass
            raise

        if file_size_total > 0 and downloaded != file_size_total:
            raise Exception(
                "Downloaded file size mismatch (expected {}, got {})".format(file_size_total, downloaded)
            )

        if os.path.exists(filepath):
            os.remove(filepath)
        os.rename(incomplete_filename, filepath)

        if db is not None:
            db.insert_url(url_path)

        modification_time_string = stream_resp.headers.get("Last-Modified")
        if modification_time_string:
            try:
                modification_time = int(
                    dt.strptime(modification_time_string, "%a, %d %b %Y %H:%M:%S %Z").timestamp()
                )
                if modification_time:
                    access_time = int(time.time())
                    os.utime(filepath, times=(access_time, modification_time))
            except ValueError:
                pass

        self.sleep(self.file_min_delay, self.file_max_delay, reason="after file download")
