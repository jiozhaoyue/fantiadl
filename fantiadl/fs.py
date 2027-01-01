#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Filesystem, path sanitization, template rendering, and metadata persistence helpers."""

import json
import mimetypes
import os
import re
import threading
from urllib.parse import urlparse

from .constants import (
    CRAWLJOB_FILENAME,
    EXTERNAL_LINKS_RE,
    MIMETYPES,
    UNICODE_CONTROL_MAP,
)

_CRAWLJOB_LOCK = threading.Lock()


def guess_extension(mimetype, download_url):
    """Guess the file extension from the mimetype or download URL."""
    extension = MIMETYPES.get(mimetype) or mimetypes.guess_extension(mimetype, strict=True)
    if extension in (".bin", ".zip"):
        try:
            path = urlparse(download_url).path
            url_extension = os.path.splitext(path)[1]
            extension = url_extension or ".unknown"
        except IndexError:
            extension = ".unknown"
    return extension or ".unknown"


def sanitize_for_path(value, replace=" "):
    """Remove potentially illegal characters from a path component."""
    sanitized = re.sub(r'[<>\"\?\\\/\*:|]', replace, value)
    sanitized = sanitized.translate(UNICODE_CONTROL_MAP)
    return re.sub(r"[\s.]+$", "", sanitized)


def render_dir_template(base_directory, template, **kwargs):
    """Render a directory template string relative to base_directory."""
    def _replace(match):
        token = match.group(1)
        value = kwargs.get(token, "")
        if isinstance(value, dict):
            return ""
        return sanitize_for_path(str(value))

    rendered = re.sub(r"\{(\w+)\}", _replace, template)
    rendered = re.sub(r"[\/\\]+", lambda m: os.sep, rendered)
    return os.path.join(base_directory, rendered.strip(os.sep))


def build_crawljob(links, root_directory, post_directory):
    """Append to a root .crawljob file with external links gathered from a post."""
    filename = os.path.join(root_directory, CRAWLJOB_FILENAME)
    with _CRAWLJOB_LOCK:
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
                    "extractAfterDownload": "false",
                }
                for key, value in crawl_dict.items():
                    file.write(key + "=" + value + "\n")
                file.write("\n")


def extract_external_links(post_description):
    """Extract supported external file host links from a post description."""
    return EXTERNAL_LINKS_RE.findall(post_description or "")


def save_metadata(metadata, directory):
    """Save metadata JSON atomically to directory/metadata.json."""
    filename = os.path.join(directory, "metadata.json")
    tmp_filename = filename + ".tmp"
    with open(tmp_filename, "w", encoding="utf-8") as file:
        json.dump(metadata, file, sort_keys=True, ensure_ascii=False, indent=4)
    os.replace(tmp_filename, filename)


def mark_incomplete_post(post_metadata, post_directory):
    """Create or remove .incomplete marker based on visible_status of post contents."""
    is_incomplete = any(
        post.get("visible_status") != "visible"
        for post in post_metadata.get("post_contents", [])
    )
    incomplete_filename = os.path.join(post_directory, ".incomplete")
    if is_incomplete:
        if not os.path.exists(incomplete_filename):
            open(incomplete_filename, "a").close()
    else:
        if os.path.exists(incomplete_filename):
            os.remove(incomplete_filename)


def load_exclusions(exclude_file):
    """Load excluded filenames from exclude_file."""
    if not exclude_file:
        return []
    with open(exclude_file, "r", encoding="utf-8") as file:
        return [line.rstrip("\n") for line in file]
