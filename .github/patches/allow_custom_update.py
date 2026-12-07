#!/usr/bin/env python3
"""
allow_custom_update.py

Point the RustDesk client's auto-update check at a self-hosted server
(rustdesk-api) and teach it to order `+build` versions such as
1.5.1+2 > 1.5.1+1 > 1.5.1.

Usage:
    python .github/patches/allow_custom_update.py \
        --rustdesk-root /path/to/rustdesk \
        --update-url https://dl.example.com/api/version/latest \
        --ed25519-public-key "<base64-or-hex-public-key>"

What it changes:
  1. libs/hbb_common/src/lib.rs   - hardcoded https://api.rustdesk.com/version/latest
                                    -> your server; get_version_number() learns `+build`
  2. src/common.rs                - release_id_from_update_url(): drop the
                                    github.com-only host check (port check too)
                                    display_version_from_release_id(): accept `+build`
  3. src/updater/artifact.rs      - drop the github.com-only download host check, and
                                    derive the metadata/artifact prefix from the update
                                    URL instead of hardcoding github.com (upstream rdgen
                                    misses this one, which leaves the 1.5.x download
                                    step still pointing at GitHub)
  4. src/update_metadata.rs       - add your ed25519 public key to TRUSTED_UPDATE_KEYS
                                    (inserted in front of the existing keys so it works
                                    on 1.4.9 and 1.5.x alike)

Server contract expected by the patched 1.5.x client:

    POST {update-url}          -> {"url": "https://dl.example.com/rustdesk/rustdesk/releases/tag/v1.5.1"}
    GET  .../download/v1.5.1/rustdesk-update.json
    GET  .../download/v1.5.1/rustdesk-update.json.sig
    GET  .../download/v1.5.1/<artifact file name referenced by the metadata>

    (The sidecars live under /releases/download/<release_id>/, NOT under
     /releases/tag/ - localize_artifact_prefix() derives that prefix from the
     release page URL's origin. The /tag/<release_id> route is only the value
     returned by the version check; it is for humans, not for the updater.)

The metadata signature is ed25519. Sign the exact bytes of rustdesk-update.json
with your private key and serve it as
{"schema_version":1,"key_id":"custom-update","algorithm":"ed25519","signature":"<base64>"}.

On 1.4.x the client does not verify signatures at all; it only takes the last
path segment of the returned url as the version, so `.../releases/tag/v1.5.1`
is enough there.
"""

import argparse
import base64
import re
import sys
from pathlib import Path

DEFAULT_UPDATE_URL = "https://updates.example.com/api/version/latest"

CUSTOM_KEY_ID = "custom-update"


# --------------------------------------------------------------------------- #
# File helpers: match on LF, write back with the file's original line endings.
# --------------------------------------------------------------------------- #

def load(path: Path):
    raw = path.read_bytes().decode("utf-8")
    eol = "\r\n" if "\r\n" in raw else "\n"
    return raw.replace("\r\n", "\n"), eol


def save(path: Path, text: str, eol: str) -> None:
    if eol != "\n":
        text = text.replace("\n", eol)
    path.write_bytes(text.encode("utf-8"))


def replace_in_file(path: Path, pattern: str, replacement: str, count: int = 1) -> int:
    text, eol = load(path)
    new_text, n = re.subn(pattern, replacement, text, count=count)
    if n > 0:
        save(path, new_text, eol)
    return n


def replace_block(path: Path, old: str, new: str, label: str) -> bool:
    text, eol = load(path)
    if new.strip() and new.strip() in text:
        print(f"[OK] {path.name}: {label} already applied")
        return True
    n = text.count(old)
    if n == 1:
        save(path, text.replace(old, new), eol)
        print(f"[OK] {path}: {label}")
        return True
    print(f"[WARN] {path}: could not find {label} (matched {n} times)")
    return False


# --------------------------------------------------------------------------- #
# 1. Update URL + version ordering (hbb_common)
# --------------------------------------------------------------------------- #

def change_update_url(root: Path, update_url: str) -> None:
    target = root / "libs" / "hbb_common" / "src" / "lib.rs"
    if not target.exists():
        print(f"[WARN] {target} not found, skipping update URL change")
        return

    patterns = [
        (r'(pub\s+const\s+UPDATE_URL\s*[:=]\s*")[^"]*(")', r"\g<1>%s\g<2>" % update_url),
        (r'(UPDATE_URL\s*=\s*")[^"]*(")', r"\g<1>%s\g<2>" % update_url),
        (r"(https?://api\.rustdesk\.com/version/latest)", update_url),
    ]
    for pat, repl in patterns:
        if replace_in_file(target, pat, repl) > 0:
            print(f"[OK] {target}: update URL -> {update_url}")
            return
    print(f"[WARN] {target}: could not find UPDATE_URL pattern to replace")


def modify_get_version_number(root: Path) -> None:
    target = root / "libs" / "hbb_common" / "src" / "lib.rs"
    if not target.exists():
        print(f"[WARN] {target} not found, skipping get_version_number change")
        return

    old_block = '''    if let Some(v) = versions.next() {
        let mut last = 0;
        for x in v.split('.') {
            last = x.parse::<i64>().unwrap_or(0);
            n = n * 1000 + last;
        }
        n -= last;
        n += last * 10;
    }'''

    new_block = '''    if let Some(v) = versions.next() {
        // Build metadata after `+` (e.g. 1.5.1+20) is an ordered build number,
        // so 1.5.1+20 > 1.5.1+10 > 1.5.1.
        let (base, build) = v.split_once('+').unwrap_or((v, ""));
        let mut last = 0;
        for x in base.split('.') {
            last = x.parse::<i64>().unwrap_or(0);
            n = n * 1000 + last;
        }
        n -= last;
        n += last * 10;
        if !build.is_empty() {
            n += build.parse::<i64>().unwrap_or(0);
        }
    }'''

    replace_block(target, old_block, new_block, "get_version_number() +build ordering")


def modify_get_version_number_tests(root: Path) -> None:
    target = root / "libs" / "hbb_common" / "src" / "lib.rs"
    if not target.exists():
        return
    text, _ = load(target)
    if 'get_version_number("1.5.1+2")' in text:
        return
    old_block = '''        assert_eq!(get_version_number("1.2.3"), 1002030);
    }'''
    new_block = '''        assert_eq!(get_version_number("1.2.3"), 1002030);
        // Build metadata is an ordered build number.
        assert_eq!(get_version_number("1.5.1+2"), 1005112);
        assert_eq!(get_version_number("1.5.1+1"), 1005111);
        assert_eq!(get_version_number("1.5.1"), 1005110);
        assert!(get_version_number("1.5.1+2") > get_version_number("1.5.1+1"));
        assert!(get_version_number("1.5.1+1") > get_version_number("1.5.1"));
    }'''
    replace_block(target, old_block, new_block, "get_version_number() test cases")


# --------------------------------------------------------------------------- #
# 2. Update URL validation (src/common.rs)
# --------------------------------------------------------------------------- #

def relax_common_rs(root: Path) -> None:
    target = root / "src" / "common.rs"
    if not target.exists():
        print(f"[WARN] {target} not found, skipping common.rs changes")
        return
    text, eol = load(target)
    before = text

    # Host check: keep https, drop "must be github.com".
    text = text.replace(
        'if url.scheme() != "https" || url.host_str() != Some("github.com") {',
        'if url.scheme() != "https" {',
    )
    # Explicit-port check: self-hosted servers often live on :21114 / :8443,
    # so allow a port. `false &&` keeps the helper referenced (no dead_code warn).
    text = text.replace(
        '''    if url_has_explicit_port(update_url)
        || url.port().is_some()
        || !url.username().is_empty()''',
        '''    if false && url_has_explicit_port(update_url)
        || !url.username().is_empty()''',
    )

    if text != before:
        save(target, text, eol)
        print(f"[OK] {target}: relaxed update URL host/port checks")
    else:
        print(f"[WARN] {target}: could not find the host check line")


def modify_display_version_from_release_id(root: Path) -> None:
    target = root / "src" / "common.rs"
    if not target.exists():
        return

    old_block = '''    let display_version = release_id.strip_prefix('v').unwrap_or(release_id);
    let segments = display_version.split('.').collect::<Vec<_>>();'''

    new_block = '''    let display_version = release_id.strip_prefix('v').unwrap_or(release_id);
    // Build metadata after `+` (e.g. 1.5.1+2) is allowed and kept in the result
    // so get_version_number() can order builds.
    let (base_version, _build) = display_version
        .split_once('+')
        .unwrap_or((display_version, ""));
    let segments = base_version.split('.').collect::<Vec<_>>();'''

    replace_block(target, old_block, new_block, "display_version_from_release_id() +build")


# --------------------------------------------------------------------------- #
# 3. Signed updater (1.5.x only)
# --------------------------------------------------------------------------- #

def relax_artifact_rs(root: Path) -> None:
    target = root / "src" / "updater" / "artifact.rs"
    if not target.exists():
        print(f"[NOTE] {target} not found (1.4.x has no signed updater), skipping")
        return

    old_block = '''    if !url.starts_with("https://github.com/")
        || parsed.scheme() != "https"
        || parsed.host_str() != Some("github.com")
        || !parsed.username().is_empty()'''
    new_block = '''    if parsed.scheme() != "https"
        || !parsed.username().is_empty()'''
    replace_block(target, old_block, new_block, "download host check relaxed")

    # 1.5.4 adds password/port checks right after the username check. A
    # self-hosted server often answers on an explicit port (:21114 / :8443),
    # so drop the port check as well - credentials stay forbidden.
    text, eol = load(target)
    port_check = '''        || parsed.password().is_some()
        || parsed.port().is_some()'''
    if port_check in text:
        save(target, text.replace(port_check, '''        || parsed.password().is_some()''', 1), eol)
        print(f"[OK] {target}: explicit port allowed (1.5.4 layout)")


def localize_artifact_prefix(root: Path) -> None:
    """Derive the metadata/artifact prefix from the update URL origin."""
    target = root / "src" / "updater" / "artifact.rs"
    if not target.exists():
        return

    old_block = '''    let expected_artifact_url_prefix =
        format!("https://github.com/rustdesk/rustdesk/releases/download/{release_id}/");'''

    new_block = '''    // Self-hosted: the signature sidecars and the artifact live on the origin
    // that answered the update check, keeping the rustdesk/rustdesk/releases
    // path layout so the rest of the validation code stays untouched.
    let update_origin = {
        let parsed = url::Url::parse(update_url)?;
        let host = parsed.host_str().unwrap_or_default();
        match parsed.port() {
            Some(port) => format!("{}://{}:{}", parsed.scheme(), host, port),
            None => format!("{}://{}", parsed.scheme(), host),
        }
    };
    let expected_artifact_url_prefix = format!(
        "{}/rustdesk/rustdesk/releases/download/{}/",
        update_origin, release_id
    );'''

    replace_block(target, old_block, new_block, "artifact prefix localized")


def add_trusted_key(root: Path, public_key: str) -> None:
    """Insert an ed25519 public key at the front of TRUSTED_UPDATE_KEYS."""
    target = root / "src" / "update_metadata.rs"
    if not target.exists():
        print(f"[NOTE] {target} not found (1.4.x has no signed updater), skipping key")
        return

    key_bytes = None
    try:
        key_bytes = base64.b64decode(public_key, validate=True)
    except Exception:
        pass
    if key_bytes is None:
        try:
            key_bytes = bytes.fromhex(public_key)
        except Exception:
            pass
    if not key_bytes:
        print(f"[WARN] {target}: could not decode public key as base64 or hex")
        return
    if len(key_bytes) != 32:
        print(f"[WARN] {target}: ed25519 public key must be 32 bytes, got {len(key_bytes)}")
        return

    text, eol = load(target)
    if f'key_id: "{CUSTOM_KEY_ID}"' in text:
        print(f"[OK] {target}: {CUSTOM_KEY_ID} already present")
        return

    marker = "const TRUSTED_UPDATE_KEYS: &[TrustedUpdateKey] = &["
    idx = text.find(marker)
    if idx < 0:
        print(f"[WARN] {target}: could not find TRUSTED_UPDATE_KEYS")
        return

    byte_list = ",\n            ".join(
        ", ".join(str(b) for b in key_bytes[i:i + 12])
        for i in range(0, len(key_bytes), 12)
    )
    entry = f'''
    TrustedUpdateKey {{
        key_id: "{CUSTOM_KEY_ID}",
        algorithm: SIGNATURE_ALGORITHM,
        public_key: [
            {byte_list},
        ],
    }},
    '''

    insert_at = idx + len(marker)
    save(target, text[:insert_at] + entry + text[insert_at:], eol)
    print(f"[OK] {target}: added {CUSTOM_KEY_ID} to TRUSTED_UPDATE_KEYS")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Apply RustDesk client changes for self-hosted auto-updates"
    )
    parser.add_argument("--rustdesk-root", required=True,
                        help="Path to the RustDesk client source root")
    parser.add_argument("--update-url", default=DEFAULT_UPDATE_URL,
                        help="Self-hosted update check URL (default: %(default)s)")
    parser.add_argument("--ed25519-public-key", default="",
                        help="Base64/hex ed25519 public key for signed updates")
    args = parser.parse_args()

    root = Path(args.rustdesk_root).resolve()
    if not root.is_dir():
        print(f"[ERROR] rustdesk-root is not a directory: {root}")
        sys.exit(1)

    print(f"Applying self-hosted update changes to {root}")
    print(f"  Update URL: {args.update_url}")
    if args.ed25519_public_key:
        print(f"  Public key: {args.ed25519_public_key[:20]}...")
    print()

    change_update_url(root, args.update_url)
    modify_get_version_number(root)
    modify_get_version_number_tests(root)
    relax_common_rs(root)
    modify_display_version_from_release_id(root)
    relax_artifact_rs(root)
    localize_artifact_prefix(root)
    if args.ed25519_public_key:
        add_trusted_key(root, args.ed25519_public_key)

    print()
    print("Done.")


if __name__ == "__main__":
    main()
