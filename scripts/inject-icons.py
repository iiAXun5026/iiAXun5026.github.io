#!/usr/bin/env python3
"""按插件名称/简介挑选 emoji，渲染成 PNG 并写回 Packages 的 Icon 字段。

这样 Sileo / Cydia / Zebra 的插件列表里显示的就是这张 emoji 图标。
"""
from __future__ import annotations

import argparse
import os
import sys
import urllib.request

from PIL import Image

from repolib import (
    emoji_asset_name,
    latest_stanzas,
    load_meta,
    parse_packages,
    pick_emoji,
)

TWEMOJI_URL = "https://cdn.jsdelivr.net/gh/jdecked/twemoji@15.0.3/assets/72x72/%s.png"
FALLBACK_EMOJI = "📦"
CANVAS = 180
GLYPH = 168  # emoji 占画布的比例（约 0.93）


def _cached_png(name, cache_dir):
    """优先用仓库内 emoji/ 缓存的图，缺失时从 Twemoji 下载并写回缓存。"""
    if not name:
        return None
    path = os.path.join(cache_dir, name + ".png") if cache_dir else ""
    if path and os.path.isfile(path):
        with open(path, "rb") as fh:
            return fh.read()
    try:
        with urllib.request.urlopen(TWEMOJI_URL % name, timeout=20) as resp:
            data = resp.read()
    except Exception:
        return None
    if path:
        try:
            os.makedirs(cache_dir, exist_ok=True)
            with open(path, "wb") as fh:
                fh.write(data)
        except Exception:
            pass
    return data


def render_png(emoji, cache_dir, out_path):
    data = _cached_png(emoji_asset_name(emoji), cache_dir)
    if data is None:
        emoji = FALLBACK_EMOJI
        data = _cached_png(emoji_asset_name(emoji), cache_dir)
    if data is None:
        return emoji, False

    import io

    glyph = Image.open(io.BytesIO(data)).convert("RGBA")
    glyph = glyph.resize((GLYPH, GLYPH), Image.LANCZOS)
    canvas = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    offset = ((CANVAS - GLYPH) // 2, (CANVAS - GLYPH) // 2)
    canvas.paste(glyph, offset, glyph)
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    canvas.save(out_path, "PNG", optimize=True)
    return emoji, True


def write_packages(stanzas, path):
    blocks = []
    for kv in stanzas:
        lines = []
        for key, value in kv.items():
            parts = str(value).split("\n")
            lines.append("%s: %s" % (key, parts[0]))
            for extra in parts[1:]:
                lines.append(" " + extra)
        blocks.append("\n".join(lines))
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n\n".join(blocks) + ("\n" if blocks else ""))


def main(argv=None):
    parser = argparse.ArgumentParser(description="生成 emoji 插件图标并写回 Packages")
    parser.add_argument("--packages", default="Packages")
    parser.add_argument("--out-dir", required=True, help="站点目录（图标写到 <out-dir>/icons）")
    parser.add_argument("--base-url", default="", help="图标访问前缀")
    parser.add_argument("--meta", default="plugins-meta.json")
    parser.add_argument("--cache", default="emoji", help="仓库内 twemoji 缓存目录")
    args = parser.parse_args(argv)

    stanzas = parse_packages(args.packages)
    if not stanzas:
        print("Packages 为空，跳过图标生成", file=sys.stderr)
        return 0

    meta = load_meta(args.meta)
    latest = latest_stanzas(stanzas)

    icons_dir = os.path.join(args.out_dir, "icons")
    chosen = {}
    for pkg, stanza in latest.items():
        entry = meta.get(pkg) or {}
        emoji = (entry.get("emoji") or "").strip() or pick_emoji(stanza)
        emoji, ok = render_png(emoji, args.cache, os.path.join(icons_dir, pkg + ".png"))
        chosen[pkg] = emoji
        if not ok:
            print("警告：%s 的 emoji %s 渲染失败" % (pkg, emoji), file=sys.stderr)

    base = (args.base_url or "").rstrip("/")
    if base:
        for stanza in stanzas:
            pkg = (stanza.get("Package") or "").strip()
            if pkg in chosen:
                stanza["Icon"] = "%s/icons/%s.png" % (base, pkg)
        write_packages(stanzas, args.packages)

    for pkg in sorted(chosen):
        print("  %-32s %s" % (pkg, chosen[pkg]))
    print("%d 个插件图标已生成%s" % (
        len(chosen), "，" + base + "/icons/" if base else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
