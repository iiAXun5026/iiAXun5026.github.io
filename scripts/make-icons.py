#!/usr/bin/env python3
"""为每个插件生成 1024x1024 的高级图标（柔和渐变底 + 白色细线玻璃质感符号）。

- 底色：按插件功能挑选低饱和柔和渐变
- 符号：白色细线条，结合插件功能元素
- 质感：克制的厚玻璃高光 / 轻微折射 / 柔和冷白边缘光
- 无文字、无重阴影，缩小后仍清晰
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile

from PIL import Image, ImageChops, ImageFilter

from repolib import latest_stanzas, parse_packages

SIZE = 1024
SS = 2  # 符号超采样倍数
GLYPH_SCALE = 1.3  # 符号相对画布的放大倍率
ICON_DIR = "icons/glass"  # 图标子目录（换目录名即可刷新客户端缓存）
SW = 26  # 线条粗细（1024 画布）

# --------------------------------------------------------------------------
# 图标定义：背景渐变（左上 -> 右下）与符号图形（1024 坐标系，居中）
# --------------------------------------------------------------------------
STROKE = 'fill="none" stroke="#fff" stroke-width="%d" stroke-linecap="round" stroke-linejoin="round"' % SW
THIN = 'fill="none" stroke="#fff" stroke-width="16" stroke-linecap="round" stroke-linejoin="round"'


def g_camera():
    """相机取景框 + 水平仪"""
    return f"""
      <rect x="348" y="396" width="328" height="236" rx="46" {STROKE}/>
      <path d="M430 396 L454 348 L570 348 L594 396" {STROKE}/>
      <line x1="404" y1="516" x2="474" y2="516" {STROKE}/>
      <line x1="554" y1="516" x2="624" y2="516" {STROKE}/>
      <circle cx="514" cy="516" r="38" {STROKE}/>
    """


def g_control_center():
    """控制中心 2x2 模块"""
    return f"""
      <rect x="342" y="342" width="152" height="152" rx="40" {STROKE}/>
      <rect x="530" y="342" width="152" height="152" rx="40" {STROKE}/>
      <rect x="342" y="530" width="152" height="152" rx="40" {STROKE}/>
      <rect x="530" y="530" width="152" height="152" rx="40" {STROKE}/>
      <circle cx="418" cy="418" r="30" fill="#fff"/>
      <circle cx="606" cy="606" r="30" fill="#fff"/>
    """


def g_dual_capture():
    """前后画中画录制：大取景框 + 小画中画 + 录制点"""
    # 小框所在区域从大框中挖掉，避免线条交叉
    return f"""
      <rect x="322" y="318" width="310" height="240" rx="48" {STROKE}/>
      <rect x="452" y="452" width="250" height="196" rx="42" {STROKE}/>
      <circle cx="584" cy="574" r="24" fill="#fff"/>
    """


def g_gesture():
    """右滑返回手势：左向箭头 + 渐隐拖尾"""
    return f"""
      <path d="M556 358 L438 512 L556 666" {STROKE}/>
      <circle cx="648" cy="512" r="26" fill="#fff"/>
      <circle cx="716" cy="512" r="17" fill="#fff" opacity=".78"/>
      <circle cx="772" cy="512" r="10" fill="#fff" opacity=".5"/>
    """


def g_safe_mode():
    """安全模式：电源键符号 + 计时进度环"""
    return f"""
      <path d="M604 442 A132 132 0 1 1 420 442" {STROKE}/>
      <line x1="512" y1="330" x2="512" y2="516" {STROKE}/>
      <path d="M567 331 A212 212 0 1 1 307 481" {THIN} opacity=".5"/>
    """


def g_repo():
    """测试占位包：锥形瓶 + 气泡"""
    return f"""
      <path d="M462 356 V444 L386 608 Q374 654 420 658 H604 Q650 654 638 608 L562 444 V356" {STROKE}/>
      <line x1="446" y1="352" x2="578" y2="352" {STROKE}/>
      <line x1="428" y1="556" x2="596" y2="556" {THIN} opacity=".85"/>
      <circle cx="478" cy="610" r="14" fill="#fff" opacity=".85"/>
      <circle cx="540" cy="596" r="10" fill="#fff" opacity=".7"/>
    """


def g_study_ai():
    """学习 + AI：翻开书页 + 星芒"""
    return f"""
      <path d="M508 392 C462 350 396 344 344 358 V640 C396 626 462 632 508 672
               C554 632 620 626 672 640 V358 C620 344 554 350 508 392 Z" {STROKE}/>
      <line x1="508" y1="400" x2="508" y2="664" {THIN} opacity=".9"/>
      <path d="M734 292 L748 328 L784 342 L748 356 L734 392 L720 356 L684 342 L720 328 Z"
            {THIN} opacity=".95"/>
    """


def g_generic():
    """通用插件：星芒"""
    return f"""
      <path d="M512 320 L548 476 L704 512 L548 548 L512 704 L476 548 L320 512 L476 476 Z" {STROKE}/>
      <circle cx="512" cy="512" r="34" {THIN}/>
    """


# 包名 / 关键字 -> (背景渐变, 符号)
ICONS = {
    "camera": (("#EAD8C8", "#CDB4A3"), g_camera),
    "control_center": (("#CBD7E5", "#AFBFD4"), g_control_center),
    "dual_capture": (("#C8DBD4", "#AAC4BA"), g_dual_capture),
    "gesture": (("#D2DEC9", "#B6C9B1"), g_gesture),
    "safe_mode": (("#D2D0D8", "#B5B3C0"), g_safe_mode),
    "repo": (("#D9D5E3", "#BEB8CE"), g_repo),
    "study_ai": (("#CDD3E9", "#B1BCDC"), g_study_ai),
    "generic": (("#D6D7DB", "#BEC0C6"), g_generic),
}

BY_PACKAGE = {
    "com.iiAXun.cameralevel": "camera",
    "com.iiaxun.cameralevel": "camera",
    "com.iiAXun.CC26": "control_center",
    "com.iiaxun.cc26": "control_center",
    "com.iiaxun.dualcapture": "dual_capture",
    "com.iiaxun.guava": "gesture",
    "com.iiaxun.smgestures": "safe_mode",
    "com.iiAXun.45977128": "repo",
    "com.iiaxun.45977128": "repo",
    "com.iiaxun.papaya": "study_ai",
}

KEYWORD_RULES = [
    ("dual_capture", ["画中画", "picture-in-picture", "dual capture", "dualcapture"]),
    ("camera", ["相机", "取景", "水平仪", "camera", "photo", "level"]),
    ("gesture", ["手势", "右滑", "返回手势", "gesture", "swipe"]),
    ("study_ai", ["学习", "做题", "作业", "答案", "考试", "题库", "study", "ai "]),
    ("safe_mode", ["安全模式", "safe mode"]),
    ("control_center", ["控制中心", "control center", "cc26", "模块"]),
    ("repo", ["测试", "占位", "placeholder", "hello repo", "demo"]),
]


def pick_style(pkg, name, desc):
    if pkg in BY_PACKAGE:
        return BY_PACKAGE[pkg]
    text = ("%s %s" % (name or "", desc or "")).lower()
    for key, words in KEYWORD_RULES:
        for word in words:
            if word in text:
                return key
    return "generic"


# --------------------------------------------------------------------------
# SVG 组装与光栅化
# --------------------------------------------------------------------------
def _hex2rgb(value):
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def _rgb2hex(rgb):
    r, g, b = (max(0, min(255, int(round(v * 255)))) for v in rgb)
    return "#%02x%02x%02x" % (r, g, b)


def _mix(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def _drift(rgb, hue_shift=0.0, sat_mul=1.0, val_mul=1.0):
    """在 HSV 里微调色相/饱和度/明度，得到同色系的色彩漂移。"""
    import colorsys

    h, s, v = colorsys.rgb_to_hsv(*rgb)
    h = (h + hue_shift) % 1.0
    s = max(0.0, min(1.0, s * sat_mul))
    v = max(0.0, min(1.0, v * val_mul))
    return colorsys.hsv_to_rgb(h, s, v)


def bg_svg(top, bottom):
    """柔和复杂渐变：多层线性过渡 + 径向光晕 + 局部色相漂移 + 薄雾层次。"""
    c_top = _hex2rgb(top)
    c_bot = _hex2rgb(bottom)
    white = (1.0, 1.0, 1.0)

    # 同色系的亮 / 中间 / 深色，用于多段线性渐变
    c_light = _mix(c_top, white, 0.30)
    c_mid = _mix(c_top, c_bot, 0.52)
    c_deep = _mix(c_bot, (0.12, 0.15, 0.22), 0.0)

    # 局部色彩漂移：偏暖与偏冷的两种邻近色
    c_warm = _drift(_mix(c_top, white, 0.18), hue_shift=+0.022, sat_mul=1.04, val_mul=1.03)
    c_cool = _drift(_mix(c_bot, white, 0.16), hue_shift=-0.028, sat_mul=1.0, val_mul=1.0)
    c_haze = _mix(_drift(c_mid, hue_shift=+0.02), white, 0.35)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{SIZE}" height="{SIZE}" viewBox="0 0 {SIZE} {SIZE}">
  <defs>
    <linearGradient id="base" x1="0.06" y1="0" x2="0.94" y2="1">
      <stop offset="0" stop-color="{_rgb2hex(c_light)}"/>
      <stop offset="0.38" stop-color="{_rgb2hex(c_top)}"/>
      <stop offset="0.72" stop-color="{_rgb2hex(c_mid)}"/>
      <stop offset="1" stop-color="{_rgb2hex(_mix(c_mid, c_deep, 0.45))}"/>
    </linearGradient>

    <radialGradient id="sheen" cx="0.20" cy="0.12" r="0.78">
      <stop offset="0" stop-color="{_rgb2hex(_mix(c_top, white, 0.62))}" stop-opacity="0.78"/>
      <stop offset="0.45" stop-color="{_rgb2hex(_mix(c_top, white, 0.35))}" stop-opacity="0.28"/>
      <stop offset="1" stop-color="{_rgb2hex(c_top)}" stop-opacity="0"/>
    </radialGradient>

    <radialGradient id="drift_warm" cx="0.80" cy="0.22" r="0.62">
      <stop offset="0" stop-color="{_rgb2hex(c_warm)}" stop-opacity="0.34"/>
      <stop offset="0.6" stop-color="{_rgb2hex(c_warm)}" stop-opacity="0.10"/>
      <stop offset="1" stop-color="{_rgb2hex(c_warm)}" stop-opacity="0"/>
    </radialGradient>

    <radialGradient id="drift_cool" cx="0.14" cy="0.86" r="0.66">
      <stop offset="0" stop-color="{_rgb2hex(c_cool)}" stop-opacity="0.30"/>
      <stop offset="0.55" stop-color="{_rgb2hex(c_cool)}" stop-opacity="0.08"/>
      <stop offset="1" stop-color="{_rgb2hex(c_cool)}" stop-opacity="0"/>
    </radialGradient>

    <radialGradient id="haze" cx="0.46" cy="0.52" r="0.60">
      <stop offset="0" stop-color="{_rgb2hex(c_haze)}" stop-opacity="0.30"/>
      <stop offset="0.62" stop-color="{_rgb2hex(c_haze)}" stop-opacity="0.10"/>
      <stop offset="1" stop-color="{_rgb2hex(c_haze)}" stop-opacity="0"/>
    </radialGradient>

    <radialGradient id="vignette" cx="0.88" cy="0.96" r="0.92">
      <stop offset="0" stop-color="#131a26" stop-opacity="0.065"/>
      <stop offset="0.55" stop-color="#131a26" stop-opacity="0.03"/>
      <stop offset="1" stop-color="#131a26" stop-opacity="0"/>
    </radialGradient>
  </defs>

  <rect width="{SIZE}" height="{SIZE}" fill="url(#base)"/>
  <rect width="{SIZE}" height="{SIZE}" fill="url(#drift_warm)"/>
  <rect width="{SIZE}" height="{SIZE}" fill="url(#drift_cool)"/>
  <rect width="{SIZE}" height="{SIZE}" fill="url(#haze)"/>
  <rect width="{SIZE}" height="{SIZE}" fill="url(#sheen)"/>
  <rect width="{SIZE}" height="{SIZE}" fill="url(#vignette)"/>
</svg>"""


def glyph_svg(body):
    w = SIZE * SS
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{w}" viewBox="0 0 {SIZE} {SIZE}">
  <g transform="translate(512 512) scale({GLYPH_SCALE}) translate(-512 -512)">
  {body}
  </g>
</svg>"""


def rasterize(svg, width):
    with tempfile.TemporaryDirectory() as td:
        src = os.path.join(td, "in.svg")
        dst = os.path.join(td, "out.png")
        with open(src, "w", encoding="utf-8") as fh:
            fh.write(svg)
        subprocess.run(["rsvg-convert", "-w", str(width), "-h", str(width),
                        src, "-o", dst], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        return Image.open(dst).convert("RGBA")


def shift(mask, dx, dy):
    return ImageChops.offset(mask, dx, dy)


def tint(base_rgb, color, mask, opacity):
    solid = Image.new("RGB", base_rgb.size, color)
    m = mask.point(lambda v: int(v * opacity))
    return Image.composite(solid, base_rgb, m)


def rounded_rect_mask(size, box, radius, grow=0):
    x0, y0, x1, y1 = box
    mask = Image.new("L", (size, size), 0)
    from PIL import ImageDraw

    ImageDraw.Draw(mask).rounded_rectangle(
        (x0 - grow, y0 - grow, x1 + grow, y1 + grow), radius=radius + grow, fill=255
    )
    return mask


PIP_BIG = """<rect x="322" y="318" width="310" height="240" rx="48" %s/>""" % STROKE
PIP_SMALL = """<rect x="452" y="452" width="250" height="196" rx="42" %s/>
      <circle cx="584" cy="574" r="24" fill="#fff"/>""" % STROKE


def _glyph_alpha(body):
    hi = rasterize(glyph_svg(body), SIZE * SS)
    hi = hi.resize((SIZE, SIZE), Image.LANCZOS)
    return hi.split()[3]


def _alpha_dual_capture():
    """大取景框在小画中画区域内挖空，小框与录制点保持完整。"""
    big = _glyph_alpha(PIP_BIG)
    small = _glyph_alpha(PIP_SMALL)

    def fx(v):
        return 512 + (v - 512) * GLYPH_SCALE

    box = (int(fx(452)), int(fx(452)), int(fx(702)), int(fx(648)))
    cut = rounded_rect_mask(SIZE, box, int(42 * GLYPH_SCALE), grow=int(SW * GLYPH_SCALE))
    return ImageChops.lighter(ImageChops.subtract(big, cut), small)


def render_icon(style, out_path):
    top, bottom = ICONS[style][0]
    body = ICONS[style][1]

    bg = rasterize(bg_svg(top, bottom), SIZE).convert("RGB")

    if style == "dual_capture":
        alpha = _alpha_dual_capture()
    else:
        alpha = _glyph_alpha(body())

    # 1) 极淡的接触阴影（无重阴影）
    sh = alpha.filter(ImageFilter.GaussianBlur(26))
    sh = shift(sh, 0, 14).point(lambda v: int(v * 0.16))
    bg = Image.composite(Image.new("RGB", bg.size, (44, 52, 66)), bg, sh)

    # 2) 柔和冷白边缘光（范围小而干净）
    glow = alpha.filter(ImageFilter.GaussianBlur(22)).point(lambda v: int(v * 0.52))
    bg = Image.composite(Image.new("RGB", bg.size, (246, 250, 255)), bg, glow)

    # 3) 玻璃体：上白下略冷的竖向渐变
    grad = Image.new("L", (SIZE, 1))
    for x in range(SIZE):
        t = x / (SIZE - 1)
        grad.putpixel((x, 0), int(255 - 34 * t))
    grad = grad.resize((SIZE, SIZE))
    grad_rgb = Image.merge("RGB", (grad, grad.point(lambda v: min(255, v + 1)),
                                   grad.point(lambda v: min(255, v + 3))))
    bg = Image.composite(grad_rgb, bg, alpha)

    # 4) 轻微折射：内部偏下方的柔和亮带
    ref = shift(alpha, 5, 9).filter(ImageFilter.GaussianBlur(7))
    ref = ImageChops.multiply(ref, alpha).point(lambda v: int(v * 0.16))
    bg = Image.composite(Image.new("RGB", bg.size, (255, 255, 255)), bg, ref)

    # 5) 边缘高光：上缘提亮、下缘略暗，形成厚玻璃倒角
    top_edge = ImageChops.subtract(alpha, shift(alpha, 0, 6))
    top_edge = top_edge.filter(ImageFilter.GaussianBlur(1.1)).point(lambda v: int(v * 0.95))
    bg = Image.composite(Image.new("RGB", bg.size, (255, 255, 255)), bg, top_edge)

    bot_edge = ImageChops.subtract(alpha, shift(alpha, 0, -5))
    bot_edge = bot_edge.filter(ImageFilter.GaussianBlur(1.4)).point(lambda v: int(v * 0.30))
    bg = Image.composite(Image.new("RGB", bg.size, (255, 255, 255)), bg, bot_edge)

    # 256 色调色板 + 抖动：体积小一半，柔和渐变仍平滑
    quantized = bg.quantize(colors=256, method=Image.MEDIANCUT, dither=Image.FLOYDSTEINBERG)
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    quantized.save(out_path, "PNG", optimize=True)
    return out_path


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
    parser = argparse.ArgumentParser(description="生成 1024 高级插件图标并注入 Packages")
    parser.add_argument("--packages", default="Packages")
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--base-url", default="")
    args = parser.parse_args(argv)

    stanzas = parse_packages(args.packages)
    if not stanzas:
        print("Packages 为空，跳过图标生成", file=sys.stderr)
        return 0

    latest = latest_stanzas(stanzas)
    icons_dir = os.path.join(args.out_dir, ICON_DIR)
    styles = {}
    for pkg, stanza in latest.items():
        style = pick_style(pkg, stanza.get("Name"), stanza.get("Description"))
        styles[pkg] = style
        render_icon(style, os.path.join(icons_dir, pkg + ".png"))
        print("  %-32s %s" % (pkg, style))

    base = (args.base_url or "").rstrip("/")
    if base:
        for stanza in stanzas:
            pkg = (stanza.get("Package") or "").strip()
            if pkg in styles:
                stanza["Icon"] = "%s/%s/%s.png" % (base, ICON_DIR, pkg)
        write_packages(stanzas, args.packages)

    print("%d 个插件图标已生成%s" % (
        len(styles), "：" + base + "/" + ICON_DIR + "/" if base else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
