#!/usr/bin/env python3
"""共享工具：解析 Packages、版本比较、按名称/简介挑选 emoji。"""
from __future__ import annotations

import json
import os
import re

# --------------------------------------------------------------------------
# Packages 解析
# --------------------------------------------------------------------------
def parse_packages(path):
    """解析 Debian 控制格式，返回 dict 列表。

    同时兼容标准（空行分隔）与缺少空行的紧排格式：遇到行首 Package:
    即视为新段落。
    """
    stanzas = []
    cur = {}
    last_key = None
    if not os.path.isfile(path):
        return stanzas
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            line = raw.rstrip("\n").rstrip("\r")
            if not line.strip():
                if cur:
                    stanzas.append(cur)
                    cur = {}
                last_key = None
                continue
            if line[0] in " \t":
                if last_key:
                    cur[last_key] = (cur[last_key] + "\n" + line.strip()).strip()
                continue
            if ":" not in line:
                continue
            key, value = line.split(":", 1)
            key = key.strip()
            value = value.strip()
            if key == "Package" and cur:
                stanzas.append(cur)
                cur = {}
            cur[key] = value
            last_key = key
    if cur:
        stanzas.append(cur)
    return stanzas


# --------------------------------------------------------------------------
# 版本比较（贴近 dpkg 的简化实现）
# --------------------------------------------------------------------------
def _version_parts(value):
    parts = []
    for chunk in re.split(r"[^0-9A-Za-z]+", value or ""):
        if not chunk:
            continue
        if chunk.isdigit():
            parts.append((0, int(chunk)))
        else:
            parts.append((1, chunk))
    return parts


def compare_versions(a, b):
    pa, pb = _version_parts(a), _version_parts(b)
    for x, y in zip(pa, pb):
        if x != y:
            return -1 if x < y else 1
    if len(pa) == len(pb):
        return 0
    return 1 if len(pa) > len(pb) else -1


def latest_stanzas(stanzas):
    """同一 Package id 只保留最新版本。"""
    latest = {}
    for stanza in stanzas:
        pkg = (stanza.get("Package") or "").strip()
        if not pkg:
            continue
        cur = latest.get(pkg)
        if cur is None or compare_versions(
            stanza.get("Version", "0"), cur.get("Version", "0")
        ) > 0:
            latest[pkg] = stanza
    return latest


# --------------------------------------------------------------------------
# Section -> emoji / 中文分类标签
# --------------------------------------------------------------------------
SECTION_STYLE = {
    "tweaks": ("🧩", "插件"),
    "extension": ("🧩", "插件"),
    "utilities": ("🧰", "系统工具"),
    "system": ("⚙️", "系统"),
    "themes": ("🎨", "主题"),
    "theme": ("🎨", "主题"),
    "applications": ("📱", "应用"),
    "application": ("📱", "应用"),
    "games": ("🎮", "游戏"),
    "development": ("💻", "开发工具"),
    "packaging": ("📦", "打包"),
    "security": ("🛡️", "安全"),
    "networking": ("🌐", "网络"),
    "multimedia": ("🎬", "多媒体"),
    "productivity": ("📚", "效率"),
    "terminal_support": ("⌨️", "终端支持"),
    "keyboard": ("⌨️", "键盘"),
    "text": ("📝", "文本"),
    "archiving": ("🗜️", "归档"),
    "addons": ("➕", "附加"),
    "testing": ("🧪", "测试包"),
}
DEFAULT_STYLE = ("🧩", "插件")

# 名称 / 简介关键字 -> emoji（从具体到通用，先匹配先得）
EMOJI_RULES = [
    ("🧪", ["测试", "占位", "placeholder", "test package", "demo", "hello repo"]),
    ("🎙️", ["通话录音", "录音", "call recorder", "recorder", "voice memo"]),
    ("🎥", ["画中画", "录制视频", "录像", "录屏", "picture-in-picture",
            "video record", "screen record"]),
    ("📷", ["相机", "拍照", "取景", "水平仪", "camera", "photo"]),
    ("🤚", ["手势", "右滑", "左滑", "返回手势", "导航手势", "gesture", "swipe"]),
    ("📚", ["学习", "做题", "作业", "答案", "考试", "题库", "搜题",
            "study", "homework", "quiz", "exam"]),
    ("🛡️", ["安全模式", "safe mode", "崩溃保护", "respring", "重启"]),
    ("🎛️", ["控制中心", "control center", "cc26", "cc module", "模块"]),
    ("📋", ["剪贴板", "剪贴", "clipboard", "粘贴"]),
    ("📳", ["震动", "触感", "haptic", "vibrat"]),
    ("🔋", ["电量", "电池", "battery"]),
    ("🖼️", ["壁纸", "墙纸", "wallpaper", "动态壁纸"]),
    ("🌐", ["vpn", "网络", "代理", "proxy", "network", "dns"]),
    ("💳", ["nfc", "门禁", "刷卡", "公交卡", "校园卡"]),
    ("⌨️", ["输入法", "键盘", "keyboard", "输入"]),
    ("🎵", ["音乐", "歌词", "music", "专辑", "audio", "音频"]),
    ("🎨", ["主题", "美化", "theme", "配色", "字体"]),
    ("🔔", ["通知", "notification", "提醒"]),
    ("📊", ["状态栏", "status bar", "状态"]),
    ("🧠", ["智能", "ai ", "ai:", "gpt", "openai", "llm", "大模型"]),
    ("🔒", ["解锁", "加密", "安全", "security", "lock"]),
    ("🚀", ["加速", "优化", "boost", "tweak"]),
    ("🧩", []),
]


def _normalise(text):
    text = (text or "").lower()
    text = re.sub(r"[\[\]（）()【】<>《》/|,，。.、;；:：!！?？\-_+*#@\"'`~]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _hit(keyword, haystack):
    kw = keyword.lower()
    if re.fullmatch(r"[a-z0-9 ]+", kw):
        return re.search(r"(?<![a-z0-9])" + re.escape(kw) + r"(?![a-z0-9])", haystack) is not None
    return kw in haystack


def pick_emoji(stanza):
    """按 名称 + 简介 关键字挑一个合适的 emoji，兜底用 Section。"""
    name = _normalise(stanza.get("Name"))
    desc = _normalise(stanza.get("Description"))
    haystack = " ".join(part for part in (name, desc) if part)

    for emoji, keywords in EMOJI_RULES:
        for keyword in keywords:
            if _hit(keyword, haystack):
                return emoji
    return section_style(stanza)[0]


def section_style(stanza):
    section = (stanza.get("Section") or "").strip()
    key = section.lower().replace(" ", "_")
    emoji, tag = SECTION_STYLE.get(key, DEFAULT_STYLE)
    emoji_override = (stanza.get("XBEmoji") or "").strip()
    tag_override = (stanza.get("XBTag") or "").strip()
    if not section:
        tag = DEFAULT_STYLE[1]
    elif key not in SECTION_STYLE:
        tag = section
    return emoji_override or emoji, tag_override or tag


def clean_description(stanza, limit=170):
    raw = (stanza.get("Description") or "").strip()
    if not raw:
        return ""
    parts = [part.strip() for part in raw.split("\n")]
    body = " ".join(part for part in parts if part)
    body = re.sub(r"\s+", " ", body).strip()
    if len(body) > limit:
        body = body[: limit - 1].rstrip() + "…"
    return body


# --------------------------------------------------------------------------
# emoji -> Twemoji 资源名
# --------------------------------------------------------------------------
def emoji_asset_name(emoji):
    """把 emoji 转成 twemoji 文件名（如 1f4f7 / 1f6e1），无法解析返回 None。"""
    points = []
    for char in emoji:
        code = ord(char)
        if code in (0xFE0F, 0xFE0E, 0x200D):
            continue
        if code < 0x203C and not (0xA9 <= code <= 0xAE):
            continue
        points.append("%x" % code)
    return "-".join(points) if points else None


def load_meta(path):
    """可选的 plugins-meta.json：按 Package id 覆盖 emoji / 标签 / 名称 / 简介。"""
    if not path or not os.path.isfile(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception as exc:
        print("忽略无效的 %s: %s" % (path, exc))
        return {}
    return data if isinstance(data, dict) else {}
