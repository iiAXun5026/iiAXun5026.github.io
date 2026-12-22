#!/usr/bin/env python3
"""由 template.html + Packages 生成 index.html。

流程：解析 Packages -> 同一 Package 只保留最新版本 -> 若包内含图标则复用，
否则按 Section 分配 emoji -> 插入模板的 <!-- PLUGINS_START --> 与
<!-- PLUGINS_END --> 之间。模板其余部分（名片、按钮、页脚、样式）原样不动。
"""
from __future__ import annotations

import argparse
import html
import io
import json
import os
import re
import subprocess
import sys
import tarfile

MARK_START = "<!-- PLUGINS_START -->"
MARK_END = "<!-- PLUGINS_END -->"

# Section -> (emoji, 中文分类标签)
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
DEFAULT_STYLE = ("📦", "插件")

ICON_BASENAMES = ("icon.png", "icon@2x.png", "icon@3x.png",
                  "Icon.png", "Icon@2x.png", "Icon@3x.png")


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


# --------------------------------------------------------------------------
# 包内图标
# --------------------------------------------------------------------------
def _ar_members(path):
    """读取 .deb 的 ar 成员，返回 [(name, bytes)]。"""
    with open(path, "rb") as fh:
        if fh.read(8) != b"!<arch>\n":
            return []
        members = []
        while True:
            header = fh.read(60)
            if len(header) < 60:
                break
            name = header[:16].decode("ascii", "replace").strip().rstrip("/")
            try:
                size = int(header[48:58].decode("ascii", "replace").strip())
            except ValueError:
                break
            data = fh.read(size)
            if size % 2:
                fh.read(1)
            members.append((name, data))
        return members


def icon_from_deb(deb_path):
    """从 deb 的 data 归档里找图标；没有则返回 None。"""
    if not os.path.isfile(deb_path):
        return None
    data_blob = None
    for name, data in _ar_members(deb_path):
        if name.startswith("data.tar"):
            data_blob = data
            if name.endswith(".zst"):
                return _icon_from_zst(data)
            break
    if not data_blob:
        return None
    try:
        with tarfile.open(fileobj=io.BytesIO(data_blob), mode="r:*") as tf:
            return _pick_icon(tf)
    except Exception:
        return None


def _zstd_decompress(data_blob):
    try:
        import zstandard  # type: ignore

        return zstandard.ZstdDecompressor().decompressobj().decompress(data_blob)
    except Exception:
        pass
    try:
        proc = subprocess.run(
            ["zstd", "-d", "-c"], input=data_blob, capture_output=True
        )
        if proc.returncode == 0 and proc.stdout:
            return proc.stdout
    except Exception:
        pass
    return None


def _icon_from_zst(data_blob):
    raw = _zstd_decompress(data_blob)
    if not raw:
        return None
    try:
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as tf:
            return _pick_icon(tf)
    except Exception:
        return None


def _pick_icon(tf):
    best = None  # (score, size, member)
    for member in tf.getmembers():
        if not member.isfile():
            continue
        base = os.path.basename(member.name)
        if not base.lower().endswith(".png"):
            continue
        low = base.lower()
        if base in ICON_BASENAMES:
            score = 3
        elif low.startswith("icon"):
            score = 2
        elif "icon" in low:
            score = 1
        else:
            continue
        lowered = "/" + member.name.lower().lstrip("./")
        if ".bundle/" in lowered or "/preferencebundles/" in lowered:
            score += 1
        if best is None or (score, member.size) > (best[0], best[1]):
            best = (score, member.size, member)
    if best is None:
        return None
    try:
        handle = tf.extractfile(best[2])
        if handle is None:
            return None
        return handle.read()
    except Exception:
        return None


# --------------------------------------------------------------------------
# 渲染
# --------------------------------------------------------------------------
def section_style(stanza):
    section = (stanza.get("Section") or "").strip()
    key = section.lower().replace(" ", "_")

    emoji = (stanza.get("XBEmoji") or "").strip()
    tag = (stanza.get("XBTag") or "").strip()

    default_emoji, default_tag = SECTION_STYLE.get(key, DEFAULT_STYLE)
    if not section:
        default_tag = DEFAULT_STYLE[1]
    elif key not in SECTION_STYLE:
        default_tag = section  # 未知分类直接显示原文

    return emoji or default_emoji, tag or default_tag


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


def render_item(emoji, image_src, name, version, description, tag):
    if image_src:
        inner = (
            '<img src="%s" alt="" style="width:100%%;height:100%%;'
            'object-fit:cover;border-radius:13px">' % html.escape(image_src)
        )
    else:
        inner = html.escape(emoji)

    desc_html = html.escape(description) if description else "&nbsp;"
    return (
        '    <div class="item">\n'
        '      <div class="ic">%s</div>\n'
        '      <div>\n'
        '        <h3>%s<span class="ver">v%s</span></h3>\n'
        '        <p>%s</p>\n'
        '        <span class="tag">%s</span>\n'
        '      </div>\n'
        '    </div>'
        % (
            inner,
            html.escape(name),
            html.escape(version),
            desc_html,
            html.escape(tag),
        )
    )


def load_meta(path):
    """可选的 plugins-meta.json：按 Package id 覆盖 emoji / 标签 / 名称 / 简介。"""
    if not path or not os.path.isfile(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception as exc:
        print("忽略无效的 %s: %s" % (path, exc), file=sys.stderr)
        return {}
    return data if isinstance(data, dict) else {}


def build_list(stanzas, repo_root, assets_dir, meta_map=None):
    meta_map = meta_map or {}
    latest = {}
    for stanza in stanzas:
        pkg = stanza.get("Package", "").strip()
        if not pkg:
            continue
        current = latest.get(pkg)
        if current is None or compare_versions(
            stanza.get("Version", "0"), current.get("Version", "0")
        ) > 0:
            latest[pkg] = stanza

    icons_dir = ""
    if assets_dir:
        icons_dir = os.path.join(assets_dir, "icons")

    items = []
    for pkg in sorted(latest, key=lambda k: latest[k].get("Name", k).casefold()):
        stanza = latest[pkg]
        meta = meta_map.get(pkg) or {}
        if not isinstance(meta, dict):
            meta = {}

        # 名称/简介以 deb control 为准，meta 只在 deb 缺失时兜底
        name = (stanza.get("Name") or meta.get("name") or pkg).strip()
        version = (stanza.get("Version") or "").strip() or "0"

        emoji, tag = section_style(stanza)
        emoji = (meta.get("emoji") or emoji).strip()
        tag = (meta.get("tag") or tag).strip()

        description = clean_description(stanza) or (meta.get("description") or "")

        image_src = None
        if meta.get("icon", True) is not False:
            depiction_icon = os.path.join(repo_root, "depictions", pkg, "icon.png")
            if os.path.isfile(depiction_icon):
                if icons_dir:
                    os.makedirs(icons_dir, exist_ok=True)
                    target = os.path.join(icons_dir, pkg + ".png")
                    with open(depiction_icon, "rb") as src, open(target, "wb") as dst:
                        dst.write(src.read())
                    image_src = "icons/%s.png" % pkg
            else:
                filename = (stanza.get("Filename") or "").strip()
                if filename:
                    deb_path = os.path.join(repo_root, filename.lstrip("./"))
                    blob = icon_from_deb(deb_path)
                    if blob and icons_dir:
                        os.makedirs(icons_dir, exist_ok=True)
                        target = os.path.join(icons_dir, pkg + ".png")
                        with open(target, "wb") as fh:
                            fh.write(blob)
                        image_src = "icons/%s.png" % pkg

        items.append(
            render_item(
                emoji,
                image_src,
                name,
                version,
                description,
                tag,
            )
        )
    return items


def main(argv=None):
    parser = argparse.ArgumentParser(description="从 Packages 渲染 index.html")
    parser.add_argument("--packages", default="Packages")
    parser.add_argument("--template", default="template.html")
    parser.add_argument("--output", default="index.html")
    parser.add_argument("--assets-dir", default="")
    parser.add_argument("--repo-root", default=".")
    parser.add_argument("--meta", default="plugins-meta.json")
    args = parser.parse_args(argv)

    with open(args.template, "r", encoding="utf-8") as fh:
        template = fh.read()

    if MARK_START not in template or MARK_END not in template:
        print(
            "template.html 缺少 %s / %s 标记" % (MARK_START, MARK_END),
            file=sys.stderr,
        )
        return 2

    stanzas = []
    if os.path.isfile(args.packages):
        stanzas = parse_packages(args.packages)

    items = build_list(
        stanzas,
        os.path.abspath(args.repo_root),
        args.assets_dir or "",
        load_meta(args.meta),
    )

    if items:
        block = "\n" + "\n\n".join(items) + "\n"
    else:
        block = '\n    <p class="sub">暂无已发布插件</p>\n'

    head, rest = template.split(MARK_START, 1)
    _, tail = rest.split(MARK_END, 1)
    output = head + MARK_START + block + MARK_END + tail

    out_dir = os.path.dirname(os.path.abspath(args.output))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as fh:
        fh.write(output)

    print("index.html: %d 个插件 -> %s" % (len(items), args.output))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
