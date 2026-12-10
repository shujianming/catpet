# -*- coding: utf-8 -*-
"""把当前项目推送到 GitHub（走 api.github.com，绕过 github.com 被阻断的问题）

用法：
    python tools/push.py                # 自动读取已保存的 token
    python tools/push.py <token>        # 临时指定 token

token 读取顺序：命令行参数 > 环境变量 GITHUB_TOKEN > %USERPROFILE%\.config\github_token.txt

原理：GitHub 的 blob sha 就是 git 的 blob sha1，所以先用 git hash-object 算出每个文件的
sha，与远端 tree 比对，只有新增/改动的文件才上传，其余复用远端已有的 blob。
"""

import base64
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

REPO = "shujianming/catpet"
BRANCH = "main"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = "https://api.github.com"
COMMIT_MSG = "更新：{detail}"


def get_token():
    if len(sys.argv) > 1:
        return sys.argv[1].strip()
    tok = os.environ.get("GITHUB_TOKEN")
    if tok:
        return tok.strip()
    p = os.path.join(os.path.expanduser("~"), ".config", "github_token.txt")
    if os.path.exists(p):
        with open(p, encoding="ascii") as f:
            return f.read().strip()
    raise SystemExit("找不到 token：请放到 %s 或用参数传入" % p)


TOKEN = get_token()
HDRS = {
    "Authorization": "token " + TOKEN,
    "User-Agent": "catpet-pusher",
    "Accept": "application/vnd.github+json",
}


def call(method, path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(API + path, data=data, headers=HDRS, method=method)
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            body = r.read().decode()
            return json.loads(body) if body else {}
    except urllib.error.HTTPError as e:
        raise SystemExit("%s %s -> %s\n%s" % (method, path, e.code, e.read().decode()[:800]))


def tracked_files():
    raw = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=ROOT,
                         capture_output=True).stdout.decode("utf-8")
    return [f for f in raw.split("\0") if f]


def blob_sha(rel):
    # --no-filters：按磁盘上的真实字节算 sha，才能和上传的 blob 对上（避免 CRLF 转换导致每次重传）
    out = subprocess.run(["git", "hash-object", "--no-filters", rel], cwd=ROOT,
                         capture_output=True, text=True)
    return out.stdout.strip()


def main(detail="自动同步"):
    files = tracked_files()
    print("本地文件 %d 个" % len(files))

    remote_tree = call("GET", "/repos/%s/git/trees/%s?recursive=1" % (REPO, BRANCH))
    remote = {e["path"]: e["sha"] for e in remote_tree.get("tree", []) if e["type"] == "blob"}
    remote_tree_sha = remote_tree["sha"]
    head = call("GET", "/repos/%s/git/ref/heads/%s" % (REPO, BRANCH))["object"]["sha"]
    print("远端 %d 个文件，HEAD %s" % (len(remote), head[:7]))

    todo, shas = [], {}
    for rel in files:
        sha = blob_sha(rel)
        if remote.get(rel) == sha:
            shas[rel] = sha
        else:
            todo.append(rel)
    print("需要上传 %d 个，复用 %d 个" % (len(todo), len(files) - len(todo)))

    def upload(rel):
        with open(os.path.join(ROOT, rel), "rb") as fh:
            b = fh.read()
        r = call("POST", "/repos/%s/git/blobs" % REPO,
                 {"content": base64.b64encode(b).decode(), "encoding": "base64"})
        return rel, r["sha"], len(b)

    if todo:
        done = 0
        with ThreadPoolExecutor(max_workers=4) as ex:
            for rel, sha, size in ex.map(upload, todo):
                shas[rel] = sha
                done += 1
                if done % 10 == 0 or done == len(todo):
                    print("  已上传 %d/%d" % (done, len(todo)), flush=True)

    if not todo and set(remote) == set(shas):
        print("远端已是最新，无需提交")
        return

    def build(prefix):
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
                tree.append({"path": name, "mode": "040000", "type": "tree", "sha": build(sub)})
            else:
                tree.append({"path": name, "mode": "100644", "type": "blob", "sha": sha})
        return call("POST", "/repos/%s/git/trees" % REPO, {"tree": tree})["sha"]

    new_tree = build("")
    if new_tree == remote_tree_sha:
        print("没有内容变化，无需提交")
        return

    commit = call("POST", "/repos/%s/git/commits" % REPO, {
        "message": COMMIT_MSG.format(detail=detail),
        "tree": new_tree,
        "parents": [head],
    })
    call("PATCH", "/repos/%s/git/refs/heads/%s" % (REPO, BRANCH),
         {"sha": commit["sha"], "force": True})
    print("完成：%s  ->  https://github.com/%s/commit/%s" % (commit["sha"][:7], REPO, commit["sha"]))


if __name__ == "__main__":
    detail = sys.argv[2] if len(sys.argv) > 2 else None
    if not detail:
        p = subprocess.run(["git", "log", "-1", "--pretty=%s"], cwd=ROOT,
                           capture_output=True, text=True)
        detail = p.stdout.strip() or "自动同步"
    main(detail)