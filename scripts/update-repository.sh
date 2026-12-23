#!/usr/bin/env bash
# Indexes debs/ into Packages, Packages.gz, Packages.bz2, Packages.xz and
# Release, then renders index.html from template.html + the new Packages
# index, and writes the site GitHub Pages serves to _site/. Run by the
# workflow on every push to main; on Debian or Ubuntu it runs the same
# by hand.
set -euo pipefail

repository_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${repository_root:?}"

for command_name in apt-ftparchive gzip bzip2 xz; do
  if ! command -v "$command_name" >/dev/null 2>&1; then
    echo "Missing required command: $command_name" >&2
    exit 69
  fi
done

name="${REPOSITORY_NAME:-$(basename "$repository_root")}"
owner="${REPOSITORY_OWNER:-$name}"
work_dir="$(mktemp -d "$repository_root/.repo-build.XXXXXX")"
trap 'rm -rf -- "${work_dir:?}"' EXIT
site_dir="$work_dir/site"
mkdir -p "$site_dir"

shopt -s nullglob
packages=(debs/*.deb)
shopt -u nullglob

# Running from the root keeps each Filename relative: debs/<file>.deb.
if ((${#packages[@]} > 0)); then
  apt-ftparchive packages debs > "$work_dir/Packages"
else
  : > "$work_dir/Packages"
fi

# A package with no Section is filed under nothing; refuse it here.
awk '
  BEGIN { RS = ""; FS = "\n" }
  {
    package = ""; section = ""
    for (field = 1; field <= NF; field++) {
      if ($field ~ /^Package: /) package = substr($field, 10)
      if ($field ~ /^Section: /) section = substr($field, 10)
    }
    if (package != "" && section == "") {
      printf "Package %s has no Section field, which package managers file it by.\n", package > "/dev/stderr"
      exit 1
    }
  }
' "$work_dir/Packages"

# 为每个插件生成专属图标（柔和渐变底 + 白色玻璃质感符号），
# 并把 Icon 字段写回 Packages，Sileo 列表里显示的就是这张图标。
python3 scripts/make-icons.py \
  --packages "$work_dir/Packages" \
  --out-dir "$site_dir" \
  --base-url "${SOURCE_URL:-}"

# Filename 改写成下载计数地址（服务端计数后 302 到 GitHub Pages 上的真实文件）。
# 未配置 STATS_BASE_URL 时保持原相对路径。
STATS_BASE_URL="${STATS_BASE_URL:-https://119.188.240.206:18245}"
if [[ -n "$STATS_BASE_URL" ]]; then
  python3 scripts/rewrite-filename.py \
    --packages "$work_dir/Packages" \
    --base-url "$STATS_BASE_URL"
fi

gzip -9 -c "$work_dir/Packages" > "$work_dir/Packages.gz"
bzip2 -9 -c "$work_dir/Packages" > "$work_dir/Packages.bz2"
xz -9e -c "$work_dir/Packages" > "$work_dir/Packages.xz"

mkdir -p "$work_dir/indexes"
cp "$work_dir/Packages" "$work_dir/Packages.gz" "$work_dir/Packages.bz2" \
   "$work_dir/Packages.xz" "$work_dir/indexes/"

# Release is written beside the indexes, never among them, so it does
# not hash itself.
apt-ftparchive \
  -o APT::FTPArchive::Release::Origin="XuN5026" \
  -o APT::FTPArchive::Release::Label="XuN5026" \
  -o APT::FTPArchive::Release::Suite="stable" \
  -o APT::FTPArchive::Release::Version="1.0" \
  -o APT::FTPArchive::Release::Codename="ios" \
  -o APT::FTPArchive::Release::Architectures="iphoneos-arm iphoneos-arm64 iphoneos-arm64e" \
  -o APT::FTPArchive::Release::Components="main" \
  -o APT::FTPArchive::Release::Description="XuN5026 - APT repo" \
  release "$work_dir/indexes" > "$work_dir/Release"

if ((${#packages[@]} > 0)); then
  mkdir -p "$site_dir/debs"
  cp "${packages[@]}" "$site_dir/debs/"
fi

for file in icon.png CydiaIcon.png RepoIcon.png RepoIcon@2x.png RepoIcon@3x.png \
            RepoIcon.webp sileo-featured.json; do
  if [[ -f "$file" ]]; then
    cp "$file" "$site_dir/"
  fi
done

# The home page's QR code: Irisin's add-source link for the address
# Pages serves, which the Camera opens in Irisin. Left out without
# qrencode or an address, and the page shows the card without it.
source_url="${SOURCE_URL:-}"
if [[ -n "$source_url" ]] && command -v qrencode >/dev/null 2>&1; then
  [[ "$source_url" == */ ]] || source_url="$source_url/"
  qrencode -t SVG --svg-path -m 0 --foreground=1F232B -o "$site_dir/qr.svg" \
    "irisin://repository/add?url=$source_url"
fi

if [[ -d depictions ]]; then
  cp -R depictions "$site_dir/depictions"
fi

# Packages 先建好，再由模板渲染出最终的 index.html（插件列表自动生成）。
if [[ -f template.html && -f scripts/render-index.py ]]; then
  python3 scripts/render-index.py \
    --packages "$work_dir/Packages" \
    --template template.html \
    --output "$site_dir/index.html" \
    --assets-dir "$site_dir" \
    --meta plugins-meta.json
elif [[ -f index.html ]]; then
  echo "template.html missing, falling back to static index.html" >&2
  cp index.html "$site_dir/"
fi

cp "$work_dir/Packages" "$work_dir/Packages.gz" "$work_dir/Packages.bz2" \
   "$work_dir/Packages.xz" "$work_dir/Release" "$site_dir/"

# Pages runs no Jekyll over the site.
touch "$site_dir/.nojekyll"

# Never on an empty path: an empty root would make this /_site.
rm -rf -- "${repository_root:?}/_site"
mv "$site_dir" "${repository_root:?}/_site"
echo "Built the APT repository in _site/ (${#packages[@]} packages)"
