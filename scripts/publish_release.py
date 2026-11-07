#!/usr/bin/env python3
"""Upload rdgen build artifacts to rustdesk-api and publish them as a new
client release.

Called at the end of each generator-*.yml workflow. Only runs when both
`releaseApiUrl` and `releaseToken` are filled in on the rdgen form; otherwise
the step is a no-op and the GitHub Release is still produced as before.

The rustdesk-api side implements:
    POST /api/release/upload     multipart (tag, version, platform, arch, format, file)
    POST /api/release/publish    {"tag": "...", "latest": true, "notes": "..."}
    POST /api/version/latest     what the patched client polls

Each platform has its own workflow, so several jobs upload to the same tag
independently. The first one to call /publish marks the release as published;
later uploads are merged into the manifest automatically by the server
(RefreshPublishedIfNeeded), so the final manifest contains every platform.

Only stdlib is used - GitHub runners do not guarantee `requests`.
"""

import argparse
import glob
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

TIMEOUT = 900  # large MSI/APK uploads over a slow runner
RETRIES = 3

# Client-side validate_artifact_file_name() only accepts these characters.
SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]")

FORMATS = [
    (".pkg.tar.zst", "pkg.tar.zst"),
    (".tar.gz", "tar.gz"),
    (".appimage", "appimage"),
    (".flatpak", "flatpak"),
    (".dmg", "dmg"),
    (".msi", "msi"),
    (".exe", "exe"),
    (".deb", "deb"),
    (".rpm", "rpm"),
    (".apk", "apk"),
    (".aab", "aab"),
    (".zip", "zip"),
    (".zst", "zst"),
]


def log(*args):
    print("[publish-release]", *args, flush=True)


def opener_for(url):
    # Local smoke tests must not be hijacked by an http_proxy set on the host.
    host = urllib.parse.urlparse(url).hostname or ""
    if host in ("localhost", "127.0.0.1", "::1"):
        return urllib.request.build_opener(urllib.request.ProxyHandler({}))
    return urllib.request.build_opener()


def request(url, data, headers, method="POST"):
    last = None
    opener = opener_for(url)
    for attempt in range(1, RETRIES + 1):
        try:
            req = urllib.request.Request(url, data=data, headers=headers, method=method)
            with opener.open(req, timeout=TIMEOUT) as resp:
                return json.loads(resp.read().decode("utf-8") or "{}")
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")[:500]
            last = RuntimeError(f"HTTP {e.code} from {url}: {body}")
            # 4xx is a configuration/data error, retrying will not help
            if 400 <= e.code < 500:
                raise last
        except Exception as e:  # noqa: BLE001 - network flakiness on runners
            last = e
        if attempt < RETRIES:
            log(f"attempt {attempt} failed ({last}), retrying in {attempt * 5}s")
            time.sleep(attempt * 5)
    raise last


def upload(api, token, fields, path, filename):
    boundary = "----rdgen" + uuid.uuid4().hex
    chunks = []
    for key, value in fields.items():
        chunks.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n'
            f"{value}\r\n".encode("utf-8")
        )
    chunks.append(
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
        f'filename="{filename}"\r\nContent-Type: application/octet-stream\r\n\r\n'.encode("utf-8")
    )
    with open(path, "rb") as f:
        chunks.append(f.read())
    chunks.append(f"\r\n--{boundary}--\r\n".encode("utf-8"))

    return request(
        api + "/api/release/upload",
        b"".join(chunks),
        {
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "X-Release-Token": token,
        },
    )


def publish(api, token, tag, latest, notes):
    return request(
        api + "/api/release/publish",
        json.dumps({"tag": tag, "latest": latest, "notes": notes}).encode("utf-8"),
        {"Content-Type": "application/json", "X-Release-Token": token},
    )


def guess_format(name):
    lower = name.lower()
    for suffix, fmt in FORMATS:
        if lower.endswith(suffix):
            return fmt
    return lower.rsplit(".", 1)[-1] if "." in lower else "bin"


def expand(patterns):
    found = []
    for pattern in patterns:
        matches = sorted(glob.glob(pattern, recursive=True)) if any(c in pattern for c in "*?[") else [pattern]
        for path in matches:
            if os.path.isfile(path) and path not in found:
                found.append(path)
            elif not os.path.isfile(path):
                log(f"skip (not a file): {path}")
    return found


def main():
    p = argparse.ArgumentParser(description="Publish rdgen artifacts to rustdesk-api")
    p.add_argument("--api-url", default=os.environ.get("RELEASE_API_URL", ""))
    p.add_argument("--token", default=os.environ.get("RELEASE_TOKEN", ""))
    p.add_argument("--tag", default=os.environ.get("RELEASE_TAG", ""))
    p.add_argument("--version", default=os.environ.get("RELEASE_VERSION", ""))
    p.add_argument("--platform", default=os.environ.get("RELEASE_PLATFORM", ""))
    p.add_argument("--arch", default=os.environ.get("RELEASE_ARCH", ""))
    p.add_argument("--channel", default="stable")
    p.add_argument("--notes", default="")
    p.add_argument("--format", default="", help="override format for a single file")
    p.add_argument("--file", action="append", default=[], help="artifact path or glob (repeatable)")
    p.add_argument("--no-latest", action="store_true",
                   help="publish but do not mark as latest (also set by RELEASE_LATEST=false)")
    p.add_argument("--no-publish", action="store_true", help="only upload, do not publish")
    args = p.parse_args()

    api = args.api_url.strip().rstrip("/")
    token = args.token.strip()
    if not api or not token:
        log("releaseApiUrl / releaseToken 未配置，跳过自动发布（产物仍会进 GitHub Release）")
        return 0
    if not api.startswith(("http://", "https://")):
        log(f"ERROR: --api-url 必须以 http:// 或 https:// 开头: {api}")
        return 1
    tag = (args.tag or "").strip()
    if not tag:
        log("ERROR: 缺少 --tag / RELEASE_TAG")
        return 1
    if not args.platform or not args.arch:
        log("ERROR: 缺少 --platform / --arch")
        return 1

    files = expand(args.file)
    if not files:
        log("WARN: 没有找到任何产物文件，跳过发布")
        return 0

    version = args.version.strip() or tag.lstrip("v")
    log(f"api={api} tag={tag} version={version} platform={args.platform} arch={args.arch}")
    log(f"找到 {len(files)} 个产物: {', '.join(os.path.basename(f) for f in files)}")

    for path in files:
        original = os.path.basename(path)
        filename = SAFE_NAME.sub("-", original)
        if filename != original:
            log(f"文件名已规范化: {original} -> {filename}")
        fmt = args.format.strip() if (args.format and len(files) == 1) else guess_format(filename)
        fields = {
            "tag": tag,
            "version": version,
            "platform": args.platform,
            "arch": args.arch,
            "format": fmt,
            "channel": args.channel,
            "notes": args.notes,
        }
        size = os.path.getsize(path)
        log(f"上传 {filename} ({size} B, {fmt}) ...")
        res = upload(api, token, fields, path, filename)
        log(f"  已登记 sha256={res.get('sha256', '?')} tag={res.get('tag', '?')}")

    if args.no_publish:
        log("按 --no-publish 跳过发布")
        return 0

    latest = not (args.no_latest or os.environ.get("RELEASE_LATEST", "").lower() == "false")
    res = publish(api, token, tag, latest, args.notes)
    log(f"发布完成: tag={res.get('tag')} version={res.get('version')} latest={res.get('latest')}")
    log(f"客户端检查地址将返回: {res.get('url')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
