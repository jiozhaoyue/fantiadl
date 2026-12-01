# 完整性校验契约（integrity verification）

## 约束

1. 每个下载完成的文件必须校验，默认 `full` 级别。
2. 视频校验必须用 `ffmpeg -v error -i <file> -f null -` **全片解码**；只做 ffprobe 头部检查不足以判定完整——已出现 ffprobe 正常但全解码报 `Invalid NAL unit size` 的损坏文件。
3. 校验失败必须删除坏文件（含 `.part`）并**从零重下**，禁止续传坏分片。
4. 多进程不得同时写同一 `.part`：这是历史上文件被追加写坏（本地大小 > 服务器 Content-Length）的根因。
5. 交付前必须对全部媒体文件跑一次独立校验：`python -m fantiadl.verify <目录>`，退出码 0 才算完整。

## 实现

- 校验模块：`fantiadl/verify.py`（`verify_file` / `verify_tree` / CLI `python -m fantiadl.verify`）。
- 下载接入：`FantiaDownloader.perform_download` 在下载成功后调用 `_verify_downloaded_file`，失败删除并重下，共用重试计数。
- CLI：`--verify-level {off,quick,full}`（默认 full）、`--no-verify`。

## 判据

- `python -m fantiadl.verify <dir>` 输出全部 `[OK]` 且退出码 0。
- `python -m py_compile fantiadl/verify.py fantiadl/models.py fantiadl/fantiadl.py` 通过。
- 损坏样本（截断视频）必须被判 `[FAIL]` 且退出码 1。

## 历史事故（2026-12-02）

fanclub 485510 的 2026-11 下载中，多进程争抢 `.part` 导致 5 个视频里有 2 个被写坏（おまけ、短尺本編）。靠服务器 Content-Length 对比 + 全片解码发现并从头重下修复。本契约即由此确立。
