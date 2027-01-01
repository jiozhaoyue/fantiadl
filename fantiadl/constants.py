#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Centralized constants, endpoints, and defaults for fantiadl."""

import re

from .__version__ import __version__

FANTIA_URL_RE = re.compile(
    r"(?:https?://(?:(?:www\.)?(?:fantia\.jp/(fanclubs|posts)/)))([0-9]+)"
)
EXTERNAL_LINKS_RE = re.compile(
    r"(?:[\s]+)?((?:(?:https?://)?(?:(?:www\.)?"
    r"(?:mega\.nz|mediafire\.com|(?:drive|docs)\.google\.com|youtube.com|dropbox.com)\/))[^\s]+)"
)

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

DEFAULT_CONCURRENCY = 4
DEFAULT_CHUNK_SIZE = 1024 * 1024 * 5

# Permanent HTTP client errors that should fail fast instead of burning retries.
FAST_FAIL_STATUS_CODES = frozenset({401, 403, 404, 410})

MIMETYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/gif": ".gif",
    "video/mp4": ".mp4",
    "video/webm": ".webm",
}

UNICODE_CONTROL_MAP = dict.fromkeys(range(32))
