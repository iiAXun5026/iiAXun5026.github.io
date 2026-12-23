#!/usr/bin/env python3
"""由 template.html + Packages 生成 index.html。

插件卡片完全由仓库内容驱动：名称/简介取自 deb 的 control 字段（Name /
Description），图标按名称与简介关键字自动挑选 emoji（可在
plugins-meta.json 里按包名覆盖）。模板其余部分原样不动。
"""
from __future__ import annotations

import argparse
import html
import os
import sys

from repolib import (
    clean_description,
    latest_stanzas,
    load_meta,
    parse_packages,
    pick_emoji,
    section_style,
)

ICON_DIR = "icons/glass"
MARK_START = "<!-- PLUGINS_START -->"
MARK_END = "<!-- PLUGINS_END -->"


def render_item(emoji, name, version, description, tag, icon_src=None):
    if icon_src:
        inner = (
            '<img src="%s" alt="" style="width:100%%;height:100%%;'
            'object-fit:cover;border-radius:13px">' % html.escape(icon_src)
        )
    else:
        inner = html.escape(emoji)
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
            html.escape(description) if description else "&nbsp;",
            html.escape(tag),
        )
    )


def build_items(latest, meta_map, assets_dir=""):
    items = []
    for pkg in sorted(latest, key=lambda k: (latest[k].get("Name") or k).casefold()):
        stanza = latest[pkg]
        meta = meta_map.get(pkg) if isinstance(meta_map.get(pkg), dict) else {}

        name = (stanza.get("Name") or meta.get("name") or pkg).strip()
        version = (stanza.get("Version") or "").strip() or "0"
        description = clean_description(stanza) or (meta.get("description") or "")

        _section_emoji, section_tag = section_style(stanza)
        emoji = (meta.get("emoji") or "").strip() or pick_emoji(stanza)
        tag = (meta.get("tag") or "").strip() or section_tag

        icon_src = None
        if assets_dir and os.path.isfile(os.path.join(assets_dir, ICON_DIR, pkg + ".png")):
            icon_src = "%s/%s.png" % (ICON_DIR, pkg)

        items.append(render_item(emoji, name, version, description, tag, icon_src))
    return items


def main(argv=None):
    parser = argparse.ArgumentParser(description="从 Packages 渲染 index.html")
    parser.add_argument("--packages", default="Packages")
    parser.add_argument("--template", default="template.html")
    parser.add_argument("--output", default="index.html")
    parser.add_argument("--assets-dir", default="")
    parser.add_argument("--meta", default="plugins-meta.json")
    args = parser.parse_args(argv)

    with open(args.template, "r", encoding="utf-8") as fh:
        template = fh.read()

    if MARK_START not in template or MARK_END not in template:
        print("template.html 缺少 %s / %s 标记" % (MARK_START, MARK_END), file=sys.stderr)
        return 2

    latest = latest_stanzas(parse_packages(args.packages))
    items = build_items(latest, load_meta(args.meta), args.assets_dir or "")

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
