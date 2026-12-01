#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""文件完整性校验模块。

背景：多进程争抢写同一个 .part 会把文件追加写坏（本地大小 > 服务器真实大小），
仅靠 ffprobe 读头部无法发现，必须用 ffmpeg 全片解码才能检出 NAL 错误。
本模块提供统一的校验入口，视频走全片解码，图片走解码，其余走非空检查。

校验分级：
  quick  —— ffprobe 读容器头部（快，但查不出数据流损坏）
  full   —— ffmpeg 全片解码（慢，但能查出任何数据流损坏）；默认
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field

VIDEO_EXTS = {".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v", ".ts", ".flv"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tiff"}


@dataclass
class VerifyResult:
    path: str
    ok: bool
    size: int = 0
    kind: str = "other"
    reason: str = ""
    duration: float | None = None

    def line(self) -> str:
        flag = "OK  " if self.ok else "FAIL"
        extra = ""
        if self.duration is not None:
            extra = f" 时长={self.duration:.2f}s"
        return f"[{flag}] {self.kind:5s} {self.size:>12d} B{extra} {self.path}" + (
            f"  <- {self.reason}" if self.reason else ""
        )


def _run(cmd: list[str], timeout: int = 600) -> tuple[int, str]:
    """执行命令并返回 (退出码, 合并输出)。命令不存在返回 (127, 提示)。"""
    if not shutil.which(cmd[0]):
        return 127, f"工具缺失: {cmd[0]}"
    try:
        p = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout,
        )
        out = p.stdout
        if isinstance(out, bytes):
            out = out.decode("utf-8", "replace")
        return p.returncode, out[:4000]
    except subprocess.TimeoutExpired:
        return 124, f"校验超时 ({timeout}s)"
    except OSError as e:
        return 127, str(e)


def _parse_duration(out: str) -> float | None:
    for line in out.splitlines():
        if line.strip().startswith("duration="):
            try:
                return float(line.strip().split("=", 1)[1])
            except ValueError:
                return None
    return None


def verify_video(path: str, level: str = "full", timeout: int = 600) -> VerifyResult:
    """校验视频：ffprobe 读流信息；full 级别再 ffmpeg 全片解码。"""
    size = os.path.getsize(path)
    probe = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-show_entries", "stream=codec_name,codec_type,width,height",
        "-of", "default=noprint_wrappers=1", path,
    ]
    rc, out = _run(probe, timeout=60)
    if rc != 0:
        return VerifyResult(path, False, size, "video", f"ffprobe失败(rc={rc}): {out.strip()[:200]}")
    if "codec_type=video" not in out:
        return VerifyResult(path, False, size, "video", "无视频流")
    duration = _parse_duration(out)

    if level == "full":
        rc2, out2 = _run(["ffmpeg", "-v", "error", "-i", path, "-f", "null", "-"], timeout=timeout)
        if rc2 != 0:
            return VerifyResult(path, False, size, "video", f"全片解码失败(rc={rc2}): {out2.strip()[:300]}", duration)
        if out2.strip():
            return VerifyResult(path, False, size, "video", f"解码有错误输出: {out2.strip()[:300]}", duration)
    return VerifyResult(path, True, size, "video", "", duration)


def verify_image(path: str, timeout: int = 60) -> VerifyResult:
    """校验图片：优先 PIL verify，其次检查文件尾标志。"""
    size = os.path.getsize(path)
    try:
        from PIL import Image  # 可选依赖
        with Image.open(path) as im:
            im.verify()
        return VerifyResult(path, True, size, "image")
    except ImportError:
        pass
    except Exception as e:
        return VerifyResult(path, False, size, "image", f"PIL校验失败: {e}")
    # 无 PIL 时用 ffmpeg 解码图片
    rc, out = _run(["ffmpeg", "-v", "error", "-i", path, "-f", "null", "-"], timeout=timeout)
    if rc != 0:
        return VerifyResult(path, False, size, "image", f"图片解码失败(rc={rc}): {out.strip()[:200]}")
    return VerifyResult(path, True, size, "image")


def verify_file(path: str, level: str = "full", timeout: int = 600) -> VerifyResult:
    """按扩展名选择校验方式。"""
    if not os.path.isfile(path):
        return VerifyResult(path, False, 0, "missing", "文件不存在")
    size = os.path.getsize(path)
    if size == 0:
        return VerifyResult(path, False, 0, "empty", "空文件")
    ext = os.path.splitext(path)[1].lower()
    if ext in VIDEO_EXTS:
        return verify_video(path, level=level, timeout=timeout)
    if ext in IMAGE_EXTS:
        return verify_image(path, timeout=timeout)
    return VerifyResult(path, True, size, "other")


def verify_tree(root: str, level: str = "full", timeout: int = 600,
                exts: set[str] | None = None) -> list[VerifyResult]:
    """递归校验目录下所有文件。exts 为 None 时校验视频+图片。"""
    targets = exts if exts is not None else (VIDEO_EXTS | IMAGE_EXTS)
    results: list[VerifyResult] = []
    for dirpath, _dirs, files in os.walk(root):
        for name in files:
            ext = os.path.splitext(name)[1].lower()
            if ext not in targets:
                continue
            results.append(verify_file(os.path.join(dirpath, name), level=level, timeout=timeout))
    return results


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    level = "full"
    if "--quick" in argv:
        level = "quick"
        argv.remove("--quick")
    if not argv:
        print("用法: python -m fantiadl.verify [--quick] <目录|文件> [...]")
        return 2
    results: list[VerifyResult] = []
    for p in argv:
        if os.path.isdir(p):
            results.extend(verify_tree(p, level=level))
        else:
            results.append(verify_file(p, level=level))
    for r in results:
        print(r.line())
    bad = [r for r in results if not r.ok]
    print(f"\n合计 {len(results)} 个文件，正常 {len(results) - len(bad)}，损坏 {len(bad)}")
    for r in bad:
        print(f"  损坏: {r.path}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
