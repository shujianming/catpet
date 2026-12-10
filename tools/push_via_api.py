# -*- coding: utf-8 -*-
"""通过 GitHub API 上传整个项目（github.com 的 git 端口被阻断时的替代方案）"""

import base64
import json
import os
import subprocess
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor

TOKEN = sys.argv[1]
REPO = "shujianming/catpet"
ROOT = r"C:\Users\Shu JM\Doubao\chats\2026-12-08\new-chat\catpet"
API = "https://api.github.com"
HDRS = {
    "Authorization": "token " + TOKEN,
    "User-Agent": "catpet-uploader",
    "Accept": "application/vnd.github+json",
}


def call(method, path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(API + path, data=data, headers=HDRS, method=method)
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.loads(r.read().decode())


raw = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=ROOT,
                     capture_output=True).stdout.decode("utf-8")
files = [f.replace("/", os.sep) for f in raw.split("\0") if f]
print("files:", len(files), "total MB: %.1f" % (sum(os.path.getsize(os.path.join(ROOT, f)) for f in files) / 1048576))


def upload(rel):
    p = os.path.join(ROOT, rel)
    with open(p, "rb") as fh:
        b = fh.read()
    r = call("POST", f"/repos/{REPO}/git/blobs",
             {"content": base64.b64encode(b).decode(), "encoding": "base64"})
    return rel.replace(os.sep, "/"), r["sha"], len(b)


shas = {}
done = 0
with ThreadPoolExecutor(max_workers=4) as ex:
    for rel, sha, size in ex.map(upload, files):
        shas[rel] = sha
        done += 1
        if done % 10 == 0 or done == len(files):
            print("uploaded %d/%d" % (done, len(files)), flush=True)

# 自底向上构造 tree
tree_cache = {}


def build_dir(prefix):
    """prefix 形如 '' 或 'assets/src'"""
    entries = {}
    for rel in shas:
        if prefix and not rel.startswith(prefix + "/"):
            continue
        rest = rel[len(prefix) + 1:] if prefix else rel
        if "/" in rest:
            entries.setdefault(rest.split("/")[0], None)
        else:
            entries.setdefault(rest, shas[rel])

    tree = []
    for name, sha in entries.items():
        sub = (prefix + "/" + name) if prefix else name
        if sha is None:
            tree.append({"path": name, "mode": "040000", "type": "tree", "sha": build_dir(sub)})
        else:
            tree.append({"path": name, "mode": "100644", "type": "blob", "sha": sha})
    r = call("POST", f"/repos/{REPO}/git/trees", {"tree": tree})
    return r["sha"]


root_tree = build_dir("")
print("root tree", root_tree)

main = call("GET", f"/repos/{REPO}/git/ref/heads/main")
parent = main["object"]["sha"]
commit = call("POST", f"/repos/{REPO}/git/commits", {
    "message": "桌面小猫 v1.2.1：PySide6 透明置顶桌面宠物（130% idle 猫爪 + Inno Setup 安装脚本）",
    "tree": root_tree,
    "parents": [parent],
})
print("commit", commit["sha"])
call("PATCH", f"/repos/{REPO}/git/refs/heads/main", {"sha": commit["sha"], "force": True})
print("ref updated")