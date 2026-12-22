#!/usr/bin/env python3
"""git-over-HTTPS 不可用时，用 api.github.com 的 Git Data API 推送工作区内容。

以远端 main 的树为底，只上传内容不同的文件，并保留远端新增的文件
（例如 Apelin 刚发布的 deb）。
"""
import base64
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

REPO = os.environ.get("GH_REPO", "iiAXun5026/iiAXun5026.github.io")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
BRANCH = os.environ.get("GH_BRANCH", "main")
API = "https://api.github.com"


def call(method, path, payload=None):
    url = API + path
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": "Bearer " + TOKEN,
        "Accept": "application/vnd.github+json",
        "Content-Type": "application/json",
        "User-Agent": "minis-push",
    })
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                body = resp.read()
            return json.loads(body) if body else {}
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:300]
            print("HTTP %s %s %s -> %s" % (exc.code, method, path, detail), file=sys.stderr)
            if exc.code < 500 or attempt == 2:
                raise
        except Exception as exc:
            print("重试 %s %s: %s" % (method, path, exc), file=sys.stderr)
    raise RuntimeError("请求失败: " + path)


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def main():
    if not TOKEN:
        print("GITHUB_TOKEN 为空", file=sys.stderr)
        return 1

    remote_sha = call("GET", "/repos/%s/git/ref/heads/%s" % (REPO, BRANCH))["object"]["sha"]
    base_tree_sha = call("GET", "/repos/%s/git/commits/%s" % (REPO, remote_sha))["tree"]["sha"]
    remote_tree = call("GET", "/repos/%s/git/trees/%s?recursive=1" % (REPO, base_tree_sha))
    remote_files = {e["path"]: e["sha"] for e in remote_tree.get("tree", []) if e["type"] == "blob"}

    tracked = [p for p in git("ls-files").splitlines() if p.strip()]
    entries = []
    uploaded = 0
    for path in tracked:
        if not os.path.isfile(path):
            continue
        local_sha = git("hash-object", path).strip()
        mode = "100755" if os.access(path, os.X_OK) else "100644"
        if remote_files.get(path) == local_sha:
            if mode == "100755" and remote_files.get(path) == local_sha:
                entries.append({"path": path, "mode": mode, "type": "blob", "sha": local_sha})
            continue
        with open(path, "rb") as fh:
            raw = fh.read()
        blob = call("POST", "/repos/%s/git/blobs" % REPO, {
            "content": base64.b64encode(raw).decode(),
            "encoding": "base64",
        })
        entries.append({"path": path, "mode": mode, "type": "blob", "sha": blob["sha"]})
        uploaded += 1
        print("  上传 %s (%d B)" % (path, len(raw)))

    # 本地相对 origin/main 删除的文件
    try:
        diff = git("diff", "--name-status", "origin/main", "HEAD").splitlines()
    except subprocess.CalledProcessError:
        diff = []
    for line in diff:
        parts = line.split("\t")
        if not parts:
            continue
        if parts[0].startswith("D"):
            path = parts[-1]
            if path in remote_files:
                entries.append({"path": path, "mode": "100644", "type": "blob", "sha": None})
                print("  删除 %s" % path)

    if not entries:
        print("无需推送")
        return 0

    tree = call("POST", "/repos/%s/git/trees" % REPO,
                {"base_tree": base_tree_sha, "tree": entries})
    message = git("log", "-1", "--pretty=%s").strip()
    bodytext = git("log", "-1", "--pretty=%b").strip()
    commit = call("POST", "/repos/%s/git/commits" % REPO, {
        "message": (message + ("\n\n" + bodytext if bodytext else "")).strip(),
        "tree": tree["sha"],
        "parents": [remote_sha],
    })
    call("PATCH", "/repos/%s/git/refs/heads/%s" % (REPO, BRANCH),
         {"sha": commit["sha"], "force": False})
    print("推送完成: %s -> %s（上传 %d 个文件）" % (commit["sha"][:8], BRANCH, uploaded))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
