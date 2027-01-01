#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Microkernel facade composing Transport, Extractor, Scheduler, Storage (DB), and FS."""

from datetime import datetime as dt
from email.utils import parsedate_to_datetime
import os
import sys
import traceback

from .constants import (
    BASE_URL,
    CRAWLJOB_FILENAME,
    DEFAULT_CHUNK_SIZE,
    DEFAULT_CONCURRENCY,
    DOMAIN,
    EXTERNAL_LINKS_RE,
    FANCLUB_API,
    FANCLUB_POSTS_HTML,
    FANCLUBS_FOLLOWING_API,
    FANCLUBS_PAID_HTML,
    FANTIA_URL_RE,
    LOGIN_SESSION_URL,
    LOGIN_SIGNIN_URL,
    ME_API,
    MIMETYPES,
    POST_API,
    POST_RELATIVE_URL,
    POST_URL,
    POSTS_URL,
    TIMELINES_API,
    UNICODE_CONTROL_MAP,
    USER_AGENT,
)
from .db import FantiaDlDatabase
from .extractor import FantiaExtractor, MediaTask
from .fs import (
    build_crawljob,
    extract_external_links,
    guess_extension,
    load_exclusions,
    mark_incomplete_post,
    render_dir_template,
    sanitize_for_path,
    save_metadata,
)
from .scheduler import DownloadScheduler
from .transport import FantiaTransport
from . import i18n


class FantiaClub:
    def __init__(self, fanclub_id):
        self.id = fanclub_id


class FantiaDownloader:
    """Orchestrates Fantia downloads by composing decoupled microkernel modules:

    - ``transport`` (:class:`FantiaTransport`): HTTP session, retries, 429 backoff, resumable streaming
    - ``extractor`` (:class:`FantiaExtractor`): HTML/API parsing and MediaTask planning
    - ``scheduler`` (:class:`DownloadScheduler`): parallel worker pool (``concurrency``)
    - ``db`` (:class:`FantiaDlDatabase`): thread-safe SQLite ledger & crawl cache
    """

    def __init__(
        self,
        session_arg,
        chunk_size=DEFAULT_CHUNK_SIZE,
        dump_metadata=False,
        download_fanclub_assets=False,
        parse_for_external_links=False,
        download_thumb=False,
        directory=None,
        quiet=True,
        continue_on_error=False,
        use_server_filenames=False,
        mark_incomplete_posts=False,
        month_limit=None,
        exclude_file=None,
        db_path=None,
        db_mirror=None,
        db_bypass_post_check=False,
        request_min_delay=0,
        request_max_delay=0,
        post_min_delay=0,
        post_max_delay=0,
        file_min_delay=0,
        file_max_delay=0,
        max_retries=15,
        proxy=None,
        timeout=30,
        retry_wait_time=3,
        skip_paid_content=True,
        interactive_429_threshold=3,
        rate_limit_wait=180,
        max_external_links=0,
        user_agent=None,
        timeline_per_page=24,
        interactive=True,
        request_jitter=0,
        per_post_output=None,
        keep_partial_files=True,
        dir_template=None,
        skip_login=False,
        concurrency=DEFAULT_CONCURRENCY,
    ):
        self.session_arg = session_arg
        self.chunk_size = chunk_size
        self.dump_metadata = dump_metadata
        self.download_fanclub_assets = download_fanclub_assets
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
                    parsed = dt.strptime(m, "%Y-%m") if "-" in m else dt.strptime(m, "%Y%m")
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

        self.interactive_429_threshold = max(0, int(interactive_429_threshold))
        self.rate_limit_wait = max(0, float(rate_limit_wait))
        self._consecutive_429 = 0
        self.interactive = bool(interactive)

        self.max_external_links = max(0, int(max_external_links))
        self.user_agent = user_agent
        self.timeline_per_page = max(1, int(timeline_per_page))
        self.request_jitter = max(0.0, float(request_jitter))
        self.per_post_output = per_post_output
        self.keep_partial_files = bool(keep_partial_files)
        self.dir_template = dir_template
        self.concurrency = max(1, int(concurrency))

        # Compose microkernel modules
        self._scheduler = DownloadScheduler(concurrency=self.concurrency)
        self._transport = FantiaTransport(
            session_arg=self.session_arg,
            proxy=self.proxy,
            user_agent=self.user_agent,
            timeout=self.timeout,
            max_retries=self.max_retries,
            retry_wait_time=self.retry_wait_time,
            request_min_delay=self.request_min_delay,
            request_max_delay=self.request_max_delay,
            file_min_delay=self.file_min_delay,
            file_max_delay=self.file_max_delay,
            request_jitter=self.request_jitter,
            interactive_429_threshold=self.interactive_429_threshold,
            rate_limit_wait=self.rate_limit_wait,
            interactive=self.interactive,
            chunk_size=self.chunk_size,
            keep_partial_files=self.keep_partial_files,
            concurrency=self.concurrency,
            output_fn=self.output,
        )
        self._extractor = FantiaExtractor(
            request_fn=self._robust_request,
            output_fn=self.output,
            post_metadata_cache=self.post_metadata_cache,
        )

        if not skip_login:
            self.login()
        self.create_exclusions()

    @property
    def scheduler(self):
        sched = getattr(self, "_scheduler", None)
        if sched is None:
            sched = DownloadScheduler(concurrency=getattr(self, "concurrency", DEFAULT_CONCURRENCY))
            self._scheduler = sched
        return sched

    @property
    def transport(self):
        tr = getattr(self, "_transport", None)
        if tr is None:
            tr = FantiaTransport(
                session_arg=getattr(self, "session_arg", ""),
                concurrency=getattr(self, "concurrency", DEFAULT_CONCURRENCY),
                output_fn=self.output,
            )
            self._transport = tr
        return tr

    @property
    def extractor(self):
        ext = getattr(self, "_extractor", None)
        if ext is None:
            cache = getattr(self, "post_metadata_cache", None)
            if cache is None:
                cache = {}
                self.post_metadata_cache = cache
            ext = FantiaExtractor(
                request_fn=self._robust_request,
                output_fn=self.output,
                post_metadata_cache=cache,
            )
            self._extractor = ext
        return ext

    @property
    def session(self):
        return self.transport.session

    @session.setter
    def session(self, value):
        self.transport.session = value

    def _sleep(self, min_d, max_d, reason=""):
        self.transport.sleep(min_d, max_d, reason=reason)

    def output(self, output, level=None):
        """Thread-safe console output respecting quiet and per_post_output modes."""
        if self.per_post_output == "summary" and level == "detail":
            return
        if not self.quiet:
            with self.scheduler.output_lock:
                try:
                    sys.stdout.write(
                        output.encode(sys.stdout.encoding, errors="backslashreplace").decode(sys.stdout.encoding)
                    )
                    sys.stdout.flush()
                except (UnicodeEncodeError, UnicodeDecodeError):
                    sys.stdout.buffer.write(output.encode("utf-8"))
                    sys.stdout.flush()

    def initialize_session(self):
        self.transport.initialize_session()

    def login(self):
        self.transport.login()

    def create_exclusions(self):
        self.exclusions = load_exclusions(self.exclude_file)

    def _render_dir_template(self, template, **kwargs):
        return render_dir_template(self.directory, template, **kwargs)

    def process_content_type(self, url):
        return self.transport.probe_content_type(url)

    def collect_post_titles(self, post_metadata):
        return self.extractor.collect_post_titles(post_metadata)

    def _robust_request(self, method, url, **kwargs):
        self.transport.max_retries = self.max_retries
        self.transport.retry_wait_time = self.retry_wait_time
        self.transport.rate_limit_wait = self.rate_limit_wait
        self.transport.interactive_429_threshold = self.interactive_429_threshold
        self.transport.interactive = self.interactive
        self.transport.timeout = self.timeout
        return self.transport.request(method, url, **kwargs)

    def fetch_post_metadata(self, post_id, csrf_token=None):
        return self.extractor.fetch_post_metadata(post_id, csrf_token=csrf_token)

    def build_fanclub_crawl_key(self, fanclub):
        return self.extractor.build_fanclub_crawl_key(fanclub.id, self.month_limits)

    def fetch_fanclub_posts(self, fanclub):
        return self.extractor.fetch_fanclub_posts(
            fanclub.id,
            month_limits=self.month_limits,
            db=self.db,
            continue_on_error=self.continue_on_error,
            fetch_post_metadata_fn=self.fetch_post_metadata,
            build_crawl_key_fn=lambda: self.build_fanclub_crawl_key(fanclub),
        )

    def perform_download(self, url, filepath, use_server_filename=False, append_server_extension=False):
        self.transport.max_retries = self.max_retries
        self.transport.retry_wait_time = self.retry_wait_time
        self.transport.keep_partial_files = self.keep_partial_files
        self.transport.chunk_size = self.chunk_size
        self.transport.timeout = self.timeout
        return self.transport.download_file_resumable(
            url,
            filepath,
            use_server_filename=use_server_filename,
            append_server_extension=append_server_extension,
            exclusions=self.exclusions,
            db=self.db,
            show_progress_bar=(self.concurrency <= 1),
        )

    def _execute_media_task(self, task: MediaTask):
        if task.kind == "photo":
            return self.download_photo(task.url, task.index, task.directory)
        if task.kind == "file":
            return self.download_file(task.url, task.filepath, task.directory)
        if task.kind == "thumbnail":
            return self.download_thumbnail(task.url, task.directory)
        if task.kind == "fanclub_asset":
            ext = self.process_content_type(task.url)
            if task.label:
                self.output(i18n.t(task.label))
            return self.perform_download(
                task.url,
                task.filepath + ext,
                use_server_filename=task.use_server_filename,
            )
        return False

    def download_fanclub_metadata(self, fanclub):
        """Download fanclub header, icon, and custom background (parallelized via scheduler)."""
        fanclub_json = self.extractor.fetch_fanclub_info(fanclub.id)
        fanclub_creator = fanclub_json["fanclub"]["creator_name"]
        fanclub_directory = os.path.join(self.directory, sanitize_for_path(fanclub_creator))
        os.makedirs(fanclub_directory, exist_ok=True)
        self.save_metadata(fanclub_json, fanclub_directory)

        tasks = self.extractor.extract_fanclub_asset_tasks(
            fanclub_json, fanclub_directory, use_server_filenames=self.use_server_filenames
        )
        self.scheduler.run_tasks(tasks, self._execute_media_task)

    def download_fanclub(self, fanclub, limit=0):
        """Download a fanclub."""
        self.output(i18n.t("downloading_fanclub", id=fanclub.id))
        post_ids = self.fetch_fanclub_posts(fanclub)

        if self.dump_metadata and self.download_fanclub_assets:
            self.download_fanclub_metadata(fanclub)

        for post_id in post_ids if limit == 0 else post_ids[:limit]:
            try:
                self.download_post(post_id)
            except KeyboardInterrupt:
                raise
            except Exception as e:
                self.output(i18n.t("error_downloading_post", err=e))
                traceback.print_exc()
                continue

    def _post_summary_line(self, post_id, post_title, status):
        self.output("  Post {}: {} [{}]\n".format(post_id, post_title, status), level="summary")

    def download_followed_fanclubs(self, limit=0):
        """Download all followed fanclubs."""
        fanclub_ids = self.extractor.fetch_followed_fanclub_ids(self.session)
        for fanclub_id in fanclub_ids:
            try:
                self.download_fanclub(FantiaClub(fanclub_id), limit)
            except KeyboardInterrupt:
                raise
            except Exception as e:
                self.output(f"Encountered an error downloading fanclub. Skipping... ({e})\n")
                traceback.print_exc()
                continue

    def download_paid_fanclubs(self, limit=0):
        """Download all fanclubs backed on a paid plan."""
        all_paid_fanclubs = self.extractor.fetch_paid_fanclub_ids(self.session)
        for fanclub_id in all_paid_fanclubs:
            try:
                self.download_fanclub(FantiaClub(fanclub_id), limit)
            except Exception:
                if self.continue_on_error:
                    self.output("Encountered an error downloading fanclub. Skipping...\n")
                    traceback.print_exc()
                    continue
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
        print("  Completed:          {} ({}%)".format(
            o["completed_posts"], round(o["completed_posts"] / max(o["total_posts"], 1) * 100)
        ))
        print("  Incomplete:         {}".format(o["incomplete_posts"]))
        print("  Total contents:     {}".format(o["total_contents"]))
        print("  Total URLs tracked: {}".format(o["total_urls"]))
        if o["earliest_posted"]:
            print("  Earliest post:      {}".format(dt.fromtimestamp(o["earliest_posted"]).strftime("%Y-%m-%d %H:%M")))
        if o["latest_posted"]:
            print("  Latest post:        {}".format(dt.fromtimestamp(o["latest_posted"]).strftime("%Y-%m-%d %H:%M")))
        if o["last_updated"]:
            print("  Last DB update:     {}".format(dt.fromtimestamp(o["last_updated"]).strftime("%Y-%m-%d %H:%M")))
        print("-" * 60)
        if stats["per_fanclub"]:
            print("  Per-fanclub breakdown:")
            print("  {:>6}  {:>10}  {:>10}  {}".format("Posts", "Completed", "Incomplete", "Fanclub ID"))
            for fc in stats["per_fanclub"]:
                print("  {:>6}  {:>10}  {:>10}  {:>10}".format(
                    fc["total_posts"], fc["completed_posts"], fc["incomplete_posts"], fc["fanclub"]
                ))
        print("=" * 60)

    def download_new_posts(self, post_limit=24):
        all_new_post_ids = self.extractor.fetch_timeline_post_ids(
            post_limit=post_limit, per_page=self.timeline_per_page
        )
        for post_id in all_new_post_ids:
            try:
                self.download_post(post_id)
            except KeyboardInterrupt:
                raise
            except Exception as e:
                self.output(f"Encountered an error downloading post. Skipping... ({e})\n")
                traceback.print_exc()
                continue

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
            return self.perform_download(download_url, filename, use_server_filename=True)
        except Exception as e:
            self.output(f"\n[ERROR] Failed to download file: {e}\n")
            return False

    def download_post_content(self, post_json, post_directory, post_title):
        """Extract and execute post content tasks in parallel via DownloadScheduler."""
        self.output(f"> Content {post_json['id']}\n")

        if self.db.conn and self.db.is_post_content_downloaded(post_json["id"]):
            self.output("Post content already downloaded. Skipping...\n")
            return True

        if post_json["visible_status"] != "visible":
            self.output("Post content not available on current plan. Skipping...\n")
            return self.skip_paid_content

        content_complete = True
        try:
            category, tasks, embed_links = self.extractor.extract_content_tasks(
                post_json,
                post_directory,
                post_title,
                use_server_filenames=self.use_server_filenames,
            )
            if category in ("photo_gallery", "blog"):
                if tasks:
                    os.makedirs(tasks[0].directory, exist_ok=True)
                    results = self.scheduler.run_tasks(tasks, self._execute_media_task)
                    if not all(results):
                        content_complete = False
            elif category == "file":
                results = self.scheduler.run_tasks(tasks, self._execute_media_task)
                if not all(results):
                    content_complete = False
            elif category == "embed":
                if self.parse_for_external_links and embed_links:
                    self.output("Adding embedded link {0} to {1}.\n".format(embed_links[0], CRAWLJOB_FILENAME))
                    build_crawljob(embed_links, self.directory, post_directory)
            elif category:
                self.output('Post content category "{}" is not supported. Skipping...\n'.format(category))
                return True
        except Exception as e:
            self.output(f"\n[ERROR] Exception processing post content {post_json['id']}: {e}\n")
            traceback.print_exc()
            content_complete = False

        if content_complete:
            self.db.insert_post_content(
                post_json["id"],
                post_json["parent_post"]["url"].rsplit("/", 1)[1],
                post_json["title"],
                post_json["category"],
                post_json["foreign_plan_price"],
                post_json["currency_code"],
            )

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

        if self.db_bypass_post_check and db_post and db_post["download_complete"]:
            self.output(f"Post {post_id} already marked complete in DB. Fast skipping...\n")
            return

        self.output("Downloading post {}...\n".format(post_id), level="detail")
        post_json = self.fetch_post_metadata(post_id)

        post_id = post_json["id"]
        post_creator = post_json["fanclub"]["creator_name"]
        post_title = post_json["title"]
        post_contents = post_json["post_contents"]

        post_posted_at = int(parsedate_to_datetime(post_json["posted_at"]).timestamp())
        post_converted_at = (
            int(dt.fromisoformat(post_json["converted_at"]).timestamp())
            if post_json["converted_at"]
            else post_posted_at
        )

        if self.db.conn and db_post and db_post["download_complete"]:
            db_skip_paid_content = db_post["skip_paid_content"] if "skip_paid_content" in db_post.keys() else 1
            if not self.skip_paid_content and db_skip_paid_content:
                self.output(
                    "Post was previously downloaded with skip_paid_content=True, but now it is False. Re-checking post...\n",
                    level="detail",
                )
                self.db.update_post_download_complete(
                    post_id, download_complete=0, skip_paid_content=int(self.skip_paid_content)
                )

            has_new_visible_content = any(
                content["visible_status"] == "visible" and not self.db.is_post_content_downloaded(content["id"])
                for content in post_contents
            )

            if not self.db_bypass_post_check and db_post["converted_at"] != post_converted_at:
                self.output("Post date does not match date in database. Checking for new contents...\n", level="detail")
                self.db.update_post_download_complete(
                    post_id, download_complete=0, skip_paid_content=int(self.skip_paid_content)
                )
                self.db.update_post_converted_at(post_id, post_converted_at)
            elif has_new_visible_content:
                self.output("Found new visible content not present in database. Re-checking post...\n", level="detail")
                self.db.update_post_download_complete(
                    post_id, download_complete=0, skip_paid_content=int(self.skip_paid_content)
                )
            else:
                self.output("Post appears to have been downloaded completely. Skipping...\n", level="detail")
                self._sleep(self.post_min_delay, self.post_max_delay, reason="after processing post")
                return

        if self.db.conn and not db_post:
            self.db.insert_post(
                post_id,
                post_title,
                post_json["fanclub"]["id"],
                post_posted_at,
                post_converted_at,
                skip_paid_content=int(self.skip_paid_content),
            )

        post_directory_title = sanitize_for_path(str(post_id))
        post_creator = sanitize_for_path(post_creator)

        if self.dir_template:
            post_directory = self._render_dir_template(
                self.dir_template, fanclub=post_creator, post_id=post_id, title=post_title, post_json=post_json
            )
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
            post_description = post_json["comment"] or ""
            self.parse_external_links(post_description, os.path.abspath(post_directory))

        content_pairs = list(zip(post_contents, post_titles))
        if self.concurrency > 1 and len(content_pairs) > 1:
            results = self.scheduler.run_tasks(
                content_pairs,
                lambda pair: self.download_post_content(pair[0], post_directory, pair[1]),
            )
            download_complete_counter = sum(1 for r in results if r)
        else:
            download_complete_counter = 0
            for content, content_title in content_pairs:
                if self.download_post_content(content, post_directory, content_title):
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
        link_matches = extract_external_links(post_description)
        if self.max_external_links and len(link_matches) > self.max_external_links:
            self.output(
                "Skipping external link collection: found {} links but max_external_links is {}.\n".format(
                    len(link_matches), self.max_external_links
                )
            )
            return
        if link_matches:
            self.output("Found {} external link(s) in post. Saving...\n".format(len(link_matches)))
            build_crawljob(link_matches, self.directory, post_directory)

    def save_metadata(self, metadata, directory):
        save_metadata(metadata, directory)

    def mark_incomplete_post(self, post_metadata, post_directory):
        mark_incomplete_post(post_metadata, post_directory)
