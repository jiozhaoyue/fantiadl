#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Fantia site-specific extractor: HTML/API parsing and declarative MediaTask planning."""

from dataclasses import dataclass
from datetime import datetime as dt
from email.utils import parsedate_to_datetime
import hashlib
import json
import math
import os
import threading
import traceback
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .constants import (
    BASE_URL,
    FANCLUB_API,
    FANCLUB_POSTS_HTML,
    FANCLUBS_FOLLOWING_API,
    FANCLUBS_PAID_HTML,
    POST_API,
    POST_RELATIVE_URL,
    POST_URL,
    POSTS_URL,
    TIMELINES_API,
)
from .fs import sanitize_for_path
from . import i18n


@dataclass(frozen=True)
class MediaTask:
    """Declarative unit of download work produced by FantiaExtractor."""

    url: str
    filepath: str
    kind: str  # "photo", "file", "thumbnail", "fanclub_asset"
    use_server_filename: bool = False
    append_server_extension: bool = False
    label: str = ""
    index: int = 0
    directory: str = ""


def _row_get(row, key, default=None):
    try:
        return row[key]
    except (KeyError, IndexError, TypeError):
        return default


class FantiaExtractor:
    """Parses Fantia APIs and HTML pages into metadata and MediaTask lists.

    This module performs zero file downloads; it only fetches metadata/HTML
    through the injected ``request_fn`` and produces structured task plans
    for the scheduler/transport layer.
    """

    def __init__(self, request_fn, output_fn=None, post_metadata_cache=None):
        self._request = request_fn
        self._output = output_fn or (lambda msg, level=None: None)
        self.post_metadata_cache = post_metadata_cache if post_metadata_cache is not None else {}
        self._cache_lock = threading.Lock()

    def fetch_post_metadata(self, post_id, csrf_token=None):
        """Fetch a post's API metadata without downloading its contents."""
        post_id = str(post_id)
        with self._cache_lock:
            if post_id in self.post_metadata_cache:
                return self.post_metadata_cache[post_id]

        if csrf_token is None:
            post_html_response = self._request("GET", POST_URL.format(post_id))
            post_html_response.raise_for_status()
            post_html = BeautifulSoup(post_html_response.text, "html.parser")
            csrf_token = post_html.select_one('meta[name="csrf-token"]')["content"]

        response = self._request(
            "GET",
            POST_API.format(post_id),
            headers={
                "X-CSRF-Token": csrf_token,
                "X-Requested-With": "XMLHttpRequest",
            },
        )
        response.raise_for_status()
        post_json = json.loads(response.text)["post"]
        with self._cache_lock:
            self.post_metadata_cache[str(post_json["id"])] = post_json
        return post_json

    @staticmethod
    def build_fanclub_crawl_key(fanclub_id, month_limits):
        payload = {
            "fanclub": str(fanclub_id),
            "month_limits": sorted(f"{year:04d}-{month:02d}" for year, month in month_limits),
        }
        digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
        return f"fanclub_posts:{digest}"

    @staticmethod
    def collect_post_titles(post_metadata):
        """Collect all post content titles and deduplicate collisions with _2, _3..."""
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

    def fetch_fanclub_posts(
        self,
        fanclub_id,
        *,
        month_limits=(),
        db=None,
        continue_on_error=False,
        fetch_post_metadata_fn=None,
        build_crawl_key_fn=None,
    ):
        """Iterate over a fanclub's HTML pages to fetch matching post IDs."""
        fetch_meta = fetch_post_metadata_fn or self.fetch_post_metadata
        all_posts = []
        page_number = 1
        oldest_month_start = None
        if month_limits:
            oldest_year, oldest_month = min(month_limits)
            oldest_month_start = dt(oldest_year, oldest_month, 1)

        self._output(i18n.t("collecting_posts"))
        crawl_key = None
        matched_post_ids = set()
        if month_limits:
            months = ", ".join(f"{year:04d}-{month:02d}" for year, month in month_limits)
            self._output(f"Filtering by post published month: {months}\n")
            if db is not None and db.conn:
                crawl_key = (
                    build_crawl_key_fn()
                    if build_crawl_key_fn is not None
                    else self.build_fanclub_crawl_key(fanclub_id, month_limits)
                )
                state = db.find_crawl_state(crawl_key)
                all_posts = db.get_crawl_matched_post_ids(crawl_key)
                matched_post_ids = set(all_posts)
                if state and _row_get(state, "completed"):
                    self._output(f"Found completed fanclub collection cache. Collected {len(all_posts)} posts.\n")
                    return all_posts
                if state:
                    page_number = max(1, int(_row_get(state, "next_page", 1) or 1))
                    self._output(
                        f"Resuming fanclub collection from page {page_number} ({len(all_posts)} matched cached).\n"
                    )

        while True:
            if crawl_key and db is not None:
                db.update_crawl_state(crawl_key, fanclub_id, page_number, completed=0)
            response = self._request("GET", FANCLUB_POSTS_HTML.format(fanclub_id, page_number))
            response.raise_for_status()
            response_page = BeautifulSoup(response.text, "html.parser")
            posts = response_page.select("div.post")
            csrf_node = response_page.select_one('meta[name="csrf-token"]')
            csrf_token = csrf_node["content"] if csrf_node else None
            new_post_ids = []
            stop_after_page = False
            if month_limits and posts:
                self._output(
                    f"Checking fanclub page {page_number} ({len(posts)} posts, {len(all_posts)} matched so far)...\n"
                )
            for post_index, post in enumerate(posts, start=1):
                link = post.select_one("a.link-block")["href"]
                post_id = link.lstrip(POST_RELATIVE_URL)
                if month_limits:
                    if post_index == 1 or post_index % 10 == 0:
                        self._output(f"  Checking post metadata {post_index}/{len(posts)} on page {page_number}...\n")
                    date_node = post.select_one(".post-date .mr-5") or post.select_one(".post-date")
                    if date_node:
                        card_date = dt.strptime(date_node.text.strip(), "%Y-%m-%d %H:%M")
                        if card_date < oldest_month_start:
                            stop_after_page = True
                            continue
                    try:
                        cached_metadata = db.find_crawl_post_metadata(crawl_key, post_id) if (crawl_key and db) else None
                        if cached_metadata:
                            if _row_get(cached_metadata, "error"):
                                continue
                            posted_at_string = _row_get(cached_metadata, "posted_at")
                            matched_month = bool(_row_get(cached_metadata, "matched_month"))
                        else:
                            post_metadata = fetch_meta(post_id, csrf_token=csrf_token)
                            posted_at_string = post_metadata["posted_at"]
                            posted_at = parsedate_to_datetime(posted_at_string)
                            matched_month = (posted_at.year, posted_at.month) in month_limits
                            if crawl_key and db is not None:
                                db.insert_crawl_post_metadata(
                                    crawl_key,
                                    post_id,
                                    page_number,
                                    post_index,
                                    posted_at_string,
                                    post_metadata.get("converted_at"),
                                    int(matched_month),
                                )
                    except Exception as e:
                        if continue_on_error:
                            self._output(f"Encountered an error checking post date for {post_id}. Skipping... ({e})\n")
                            if crawl_key and db is not None:
                                db.insert_crawl_post_metadata(
                                    crawl_key, post_id, page_number, post_index, None, None, 0, error=str(e)
                                )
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
                if crawl_key and db is not None:
                    db.update_crawl_state(crawl_key, fanclub_id, page_number, completed=1)
                self._output("Collected {} posts.\n".format(len(all_posts)))
                return all_posts
            else:
                if crawl_key and db is not None:
                    db.update_crawl_state(crawl_key, fanclub_id, page_number + 1, completed=0)
                page_number += 1

    def fetch_fanclub_info(self, fanclub_id):
        """Fetch raw fanclub API JSON."""
        response = self._request("GET", FANCLUB_API.format(fanclub_id))
        response.raise_for_status()
        return json.loads(response.text)

    def fetch_followed_fanclub_ids(self, session):
        """Fetch IDs of all followed fanclubs."""
        response = session.get(FANCLUBS_FOLLOWING_API)
        response.raise_for_status()
        return json.loads(response.text)["fanclub_ids"]

    def fetch_paid_fanclub_ids(self, session):
        """Fetch IDs of all fanclubs backed on a paid plan."""
        all_paid_fanclubs = []
        page_number = 1
        self._output("Collecting paid fanclubs...\n")
        while True:
            response = session.get(FANCLUBS_PAID_HTML.format(page_number))
            response.raise_for_status()
            response_page = BeautifulSoup(response.text, "html.parser")
            fanclub_links = response_page.select('div.mb-5-children > div:nth-of-type(1) a[href^="/fanclubs"]')

            for fanclub_link in fanclub_links:
                fanclub_id = fanclub_link["href"].lstrip("/fanclubs/")
                all_paid_fanclubs.append(fanclub_id)
            if not fanclub_links:
                self._output("Collected {} fanclubs.\n".format(len(all_paid_fanclubs)))
                return all_paid_fanclubs
            page_number += 1

    def fetch_timeline_post_ids(self, post_limit=24, per_page=24):
        """Fetch up to post_limit recent post IDs from the user's timeline."""
        all_new_post_ids = []
        _ = math.ceil(post_limit / per_page)
        page_number = 1
        has_next = True
        self._output("Downloading {} new posts...\n".format(post_limit))

        while has_next and len(all_new_post_ids) < post_limit:
            response = self._request("GET", TIMELINES_API.format(page_number, per_page))
            response.raise_for_status()
            json_response = json.loads(response.text)

            posts = json_response["posts"]
            has_next = json_response["has_next"]
            for post in posts:
                if len(all_new_post_ids) >= post_limit:
                    break
                all_new_post_ids.append(post["id"])
            page_number += 1
        return all_new_post_ids

    @staticmethod
    def extract_content_tasks(post_json, post_directory, post_title, use_server_filenames=False):
        """Extract declarative MediaTask items and embed URLs from a post_content object.

        Returns ``(category, tasks, embed_links)``.
        """
        category = post_json.get("category")
        tasks = []
        embed_links = []

        if category == "photo_gallery":
            gallery_directory = os.path.join(post_directory, sanitize_for_path(post_title))
            for idx, photo in enumerate(post_json.get("post_content_photos", [])):
                tasks.append(
                    MediaTask(
                        url=photo["url"]["original"],
                        filepath="",
                        kind="photo",
                        use_server_filename=use_server_filenames,
                        index=idx,
                        directory=gallery_directory,
                    )
                )
        elif category == "file":
            filename = os.path.join(post_directory, post_json["filename"])
            download_url = urljoin(POSTS_URL, post_json["download_uri"])
            tasks.append(
                MediaTask(
                    url=download_url,
                    filepath=filename,
                    kind="file",
                    use_server_filename=True,
                    directory=post_directory,
                )
            )
        elif category == "embed":
            embed_url = post_json.get("embed_url")
            if embed_url:
                embed_links.append(embed_url)
        elif category == "blog":
            blog_comment = post_json["comment"]
            blog_json = json.loads(blog_comment)
            gallery_directory = os.path.join(post_directory, sanitize_for_path(post_title))
            photo_counter = 0
            for op in blog_json.get("ops", []):
                if type(op.get("insert")) is dict and op["insert"].get("fantiaImage"):
                    photo_url = urljoin(BASE_URL, op["insert"]["fantiaImage"]["original_url"])
                    tasks.append(
                        MediaTask(
                            url=photo_url,
                            filepath="",
                            kind="photo",
                            use_server_filename=use_server_filenames,
                            index=photo_counter,
                            directory=gallery_directory,
                        )
                    )
                    photo_counter += 1

        return category, tasks, embed_links

    @staticmethod
    def extract_fanclub_asset_tasks(fanclub_json, fanclub_directory, use_server_filenames=False):
        """Extract declarative MediaTask items for fanclub cover/icon/background."""
        tasks = []
        fc = fanclub_json["fanclub"]
        header_url = (fc.get("cover") or {}).get("original")
        if header_url:
            tasks.append(
                MediaTask(
                    url=header_url,
                    filepath=os.path.join(fanclub_directory, "header"),
                    kind="fanclub_asset",
                    use_server_filename=use_server_filenames,
                    label="downloading_fanclub_header",
                    directory=fanclub_directory,
                )
            )
        icon_url = (fc.get("icon") or {}).get("original")
        if icon_url:
            tasks.append(
                MediaTask(
                    url=icon_url,
                    filepath=os.path.join(fanclub_directory, "icon"),
                    kind="fanclub_asset",
                    use_server_filename=use_server_filenames,
                    label="downloading_fanclub_icon",
                    directory=fanclub_directory,
                )
            )
        background_url = fc.get("background")
        if background_url:
            tasks.append(
                MediaTask(
                    url=background_url,
                    filepath=os.path.join(fanclub_directory, "background"),
                    kind="fanclub_asset",
                    use_server_filename=use_server_filenames,
                    label="downloading_fanclub_bg",
                    directory=fanclub_directory,
                )
            )
        return tasks
