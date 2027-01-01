#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Lightweight CLI internationalization for fantiadl (English-first)."""

import os

SUPPORTED_LANGS = ("en", "zh")
DEFAULT_LANG = "en"

_current_lang = DEFAULT_LANG

MESSAGES = {
    "en": {
        "loaded_config": "Loaded config from {path}",
        "error_loading_config": "Error loading config {path}: {err}",
        "prompt_yes_no_invalid": "Please answer 'y' or 'n'.\n",
        "login_deprecated": "Logging in from the command line is no longer supported. Please provide a session cookie using -c/--cookie. See the README for more information.",
        "no_db_found": "Error: no download database found at {path} (run a download first, or point --db at an existing SQLite database)",
        "downloading_fanclub": "Downloading fanclub {id}...\n",
        "collecting_posts": "Collecting fanclub posts...\n",
        "filtering_month": "Filtering by post published month: {months}\n",
        "collected_posts": "Collected {count} posts.\n",
        "downloading_post": "Downloading post {id}...\n",
        "downloading_fanclub_header": "Downloading fanclub header...\n",
        "downloading_fanclub_icon": "Downloading fanclub icon...\n",
        "downloading_fanclub_bg": "Downloading fanclub background...\n",
        "error_downloading_post": "Encountered an error downloading post. Skipping... ({err})\n",
        "cli_desc": "Resilient Fantia downloader with backoff retries, resumable transfers, and SQLite ledger.",
        "help_lang": "CLI output language: en (default) or zh",
    },
    "zh": {
        "loaded_config": "已加载配置文件：{path}",
        "error_loading_config": "加载配置文件失败 {path}：{err}",
        "prompt_yes_no_invalid": "请输入 'y' 或 'n'。\n",
        "login_deprecated": "命令行账密登录已停用，请使用 -c/--cookie 提供会话 cookie（详见 README）。",
        "no_db_found": "错误：未在 {path} 找到下载数据库（请先运行一次下载，或用 --db 指定已有 SQLite 数据库）",
        "downloading_fanclub": "正在下载粉丝俱乐部 {id}...\n",
        "collecting_posts": "正在收集粉丝俱乐部帖子...\n",
        "filtering_month": "按发布月份筛选帖子：{months}\n",
        "collected_posts": "共收集到 {count} 篇帖子。\n",
        "downloading_post": "正在下载帖子 {id}...\n",
        "downloading_fanclub_header": "正在下载作者横幅...\n",
        "downloading_fanclub_icon": "正在下载作者头像...\n",
        "downloading_fanclub_bg": "正在下载作者背景...\n",
        "error_downloading_post": "下载帖子时出错，已跳过... ({err})\n",
        "cli_desc": "高韧性 Fantia 下载器，支持 429 退避重试、断点续传与 SQLite 下载账本。",
        "help_lang": "命令行提示语言：en（默认英文）或 zh（简体中文）",
    },
}


def normalize_lang(lang):
    if not lang:
        return DEFAULT_LANG
    code = str(lang).strip().lower().replace("_", "-")
    if code.startswith("zh"):
        return "zh"
    if code.startswith("en"):
        return "en"
    return DEFAULT_LANG


def set_lang(lang):
    global _current_lang
    _current_lang = normalize_lang(lang)
    return _current_lang


def get_lang():
    return _current_lang


def resolve_lang(cli_lang=None, config_lang=None, env_lang=None):
    """Resolve effective language: CLI > config.json > FANTIADL_LANG > en."""
    if cli_lang:
        return normalize_lang(cli_lang)
    if config_lang:
        return normalize_lang(config_lang)
    env_val = env_lang if env_lang is not None else os.environ.get("FANTIADL_LANG")
    if env_val:
        return normalize_lang(env_val)
    return DEFAULT_LANG


def t(key, **kwargs):
    catalog = MESSAGES.get(_current_lang, MESSAGES[DEFAULT_LANG])
    template = catalog.get(key) or MESSAGES[DEFAULT_LANG].get(key, key)
    return template.format(**kwargs) if kwargs else template
