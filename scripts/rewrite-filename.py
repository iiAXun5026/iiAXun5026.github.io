#!/usr/bin/env python3
"""把 Packages 里的 Filename 改写成经过下载计数服务的地址。

原本：Filename: debs/com.iiAXun.papaya_1.0.22_iphoneos-arm64e.deb
改写：Filename: https://119.188.240.206:18245/dl/com.iiAXun.papaya_1.0.22_iphoneos-arm64e.deb?pkg=com.iiAXun.papaya&v=1.0.22&a=iphoneos-arm64e

服务端记录一次下载后 302 到 GitHub Pages 上的真实文件。
用法：
  python3 scripts/rewrite-filename.py --packages <Packages> --base-url https://119.188.240.206:18245
不传 --base-url 则原样不动（本地预览时保持相对路径）。
"""
from __future__ import annotations

import argparse
import os
import sys
from urllib.parse import quote

from repolib import parse_packages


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
    parser = argparse.ArgumentParser(description="把 Filename 改成下载计数地址")
    parser.add_argument("--packages", default="Packages")
    parser.add_argument("--base-url", default="")
    args = parser.parse_args(argv)

    base = (args.base_url or "").strip().rstrip("/")
    if not base:
        print("未配置计数地址（--base-url 为空），Filename 保持原样", file=sys.stderr)
        return 0

    stanzas = parse_packages(args.packages)
    changed = 0
    for stanza in stanzas:
        fn = (stanza.get("Filename") or "").strip()
        if not fn or fn.startswith(base + "/") or "://" in fn:
            continue
        name = os.path.basename(fn)
        pkg = (stanza.get("Package") or "").strip()
        ver = (stanza.get("Version") or "").strip()
        arch = (stanza.get("Architecture") or "").strip()
        q = "pkg=%s&v=%s&a=%s" % (quote(pkg), quote(ver), quote(arch))
        stanza["Filename"] = "%s/dl/%s?%s" % (base, quote(name), q)
        changed += 1

    if changed:
        write_packages(stanzas, args.packages)
    print("Filename 已改为计数地址：%d 个包 -> %s" % (changed, base))
    return 0


if __name__ == "__main__":
    sys.exit(main())
