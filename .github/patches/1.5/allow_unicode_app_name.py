#!/usr/bin/env python3
"""
allow_unicode_app_name.py

Let a custom client install with a non-ASCII (e.g. Chinese) application name.

Background
----------
RustDesk 1.5.x added `validate_install_app_name()` in src/platform/mod.rs. It only
accepts ASCII `[A-Za-z0-9_-]`, so a branded client named 迅迅远程协助 fails at
install time with:

    Installation failed:
    Application name must start with a letter, number, underscore, or hyphen
    and contain only letters, numbers, hyphens, and underscores.

That check is defensive, not a hard requirement: the elevated install script is
written as UTF-8 bytes and switches the console to code page 65001
(`chcp 65001`) before running, so CJK characters inside it stay plain data. The
real risk is a name that escapes an unquoted cmd word - app_name is interpolated
both quoted (paths) and unquoted (`taskkill /F /IM {app_name}.exe`).

This patch keeps the same allow-list shape but widens "letter" and "number" from
ASCII to Unicode: `char::is_alphanumeric()` accepts CJK, Cyrillic, accented Latin
and so on, while whitespace, quote, `.`, `;`, `&`, path separators and every other
punctuation stay rejected. Nothing is blacklisted, so a character nobody thought
of cannot slip through.

What it changes
---------------
  src/platform/mod.rs  - replace the ASCII-only validator with the Unicode
                         allow-list version.
                       - move `RüstDesk` from the invalid list to the valid one and
                         add a CJK sample, so `cargo test` agrees with the new
                         rules.

The original function body is byte-identical on 1.5.1 and 1.5.4, so one patch
covers both. 1.4.x has no such validator and needs nothing.

Usage
-----
    python allow_unicode_app_name.py --rustdesk-root /path/to/rustdesk
"""

import argparse
import sys
from pathlib import Path

ORIGINAL = r'''fn validate_install_app_name(app_name: &str) -> ResultType<()> {
    let mut bytes = app_name.bytes();
    let Some(first) = bytes.next() else {
        hbb_common::bail!("Application name must not be empty.");
    };
    // Keep leading hyphens valid on Windows for existing custom clients. macOS
    // rejects them because pgrep interprets a leading hyphen as an option.
    let valid_first =
        first.is_ascii_alphanumeric() || first == b'_' || (cfg!(windows) && first == b'-');
    if !valid_first
        || !bytes.all(|byte| byte.is_ascii_alphanumeric() || byte == b'-' || byte == b'_')
    {
        let valid_prefix = if cfg!(windows) {
            "a letter, number, underscore, or hyphen"
        } else {
            "a letter, number, or underscore"
        };
        hbb_common::bail!(
            "Application name must start with {valid_prefix} and contain only letters, numbers, hyphens, and underscores."
        );
    }
    Ok(())
}'''

REPLACEMENT = r'''fn validate_install_app_name(app_name: &str) -> ResultType<()> {
    // rdgen: allow non-ASCII app names
    // Branded custom clients ship CJK names (e.g. 迅迅远程协助). The elevated
    // install script is written as UTF-8 and switches the console to code page
    // 65001 before running, so such a name is plain data there. Same allow-list
    // shape as upstream, but "letter or number" is Unicode-wide instead of
    // ASCII-only; punctuation, whitespace and path separators stay rejected
    // because the name is also interpolated into unquoted cmd words.
    if app_name.is_empty() {
        hbb_common::bail!("Application name must not be empty.");
    }
    let valid = app_name
        .chars()
        .all(|ch| ch.is_alphanumeric() || ch == '-' || ch == '_');
    if !valid {
        let valid_prefix = if cfg!(windows) {
            "a letter, number, underscore, or hyphen"
        } else {
            "a letter, number, or underscore"
        };
        hbb_common::bail!(
            "Application name must start with {valid_prefix} and contain only letters, numbers, hyphens, and underscores."
        );
    }
    // pgrep reads a leading hyphen as an option, so macOS keeps rejecting it.
    #[cfg(target_os = "macos")]
    if app_name.starts_with('-') {
        hbb_common::bail!("Application name must not start with a hyphen.");
    }
    Ok(())
}'''

# `RüstDesk` moves to the valid list: `ü` is alphabetic. A CJK sample is added so
# the intended behaviour is actually covered by the test.
ORIGINAL_TEST_OK = r'''            "Rust_Desk",
        ] {'''
REPLACEMENT_TEST_OK = r'''            "Rust_Desk",
            "RüstDesk",
            "迅迅远程协助",
            "远程协助-2",
        ] {'''

ORIGINAL_TEST_ERR = r'''        for app_name in ["", "Rust.Desk", "Rust Desk", "RüstDesk", "RustDesk;touch"] {'''
REPLACEMENT_TEST_ERR = r'''        for app_name in ["", "Rust.Desk", "Rust Desk", "RustDesk;touch", "远程 协助"] {'''


def replace_once(path: Path, old: str, new: str, label: str, counter: list) -> None:
    text = path.read_text(encoding="utf-8")
    if new in text:
        print(f"[SKIP] {label}: already patched")
        return
    found = text.count(old)
    if found != 1:
        print(f"[FAIL] {label}: expected 1 occurrence, found {found}")
        counter[0] += 1
        return
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    print(f"[OK]   {label}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rustdesk-root", required=True, help="Path to the RustDesk source root")
    args = parser.parse_args()

    root = Path(args.rustdesk_root)
    target = root / "src" / "platform" / "mod.rs"
    if not target.is_file():
        print(f"[FAIL] {target} not found")
        return 1

    counter = [0]
    replace_once(
        target,
        ORIGINAL,
        REPLACEMENT,
        "src/platform/mod.rs: accept non-ASCII app names",
        counter,
    )
    replace_once(
        target,
        ORIGINAL_TEST_OK,
        REPLACEMENT_TEST_OK,
        "src/platform/mod.rs: unit test valid names",
        counter,
    )
    replace_once(
        target,
        ORIGINAL_TEST_ERR,
        REPLACEMENT_TEST_ERR,
        "src/platform/mod.rs: unit test invalid names",
        counter,
    )

    if counter[0]:
        print(f"\n{counter[0]} step(s) failed")
        return 1
    print("\nall steps applied")
    return 0


if __name__ == "__main__":
    sys.exit(main())
