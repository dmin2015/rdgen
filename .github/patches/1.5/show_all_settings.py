#!/usr/bin/env python3
"""
show_all_settings.py

Keep the complete settings page on an incoming-only ("仅接受连接") custom client.

Background
----------
When `conn-type=incoming` is written into custom.txt, the client reports
`is_incoming_only() == true` and flutter/lib/desktop/pages/desktop_setting_page.dart
turns that into a much shorter settings UI:

    if (!bind.isIncomingOnly()) SettingsTabKey.display,   // whole Display tab gone
    if (!bind.isIncomingOnly()) keyboardShortcuts(),      // Keyboard shortcuts card gone

    final incomingOnly = bind.isIncomingOnly();
    if (!isWeb && isWindows && !incomingOnly)   // Enable Unicode input
    if (!isWeb && !incomingOnly)                // Confirm before closing multiple tabs
    if (!incomingOnly)                          // toolbar docking, new tab, ...
    if (!incomingOnly) ...webrtcOptions(context)

Most of those are outgoing-only features upstream intentionally hides, but the
list is hard-coded per tab and therefore grows with every release: options added
in 1.5.x (Enable Unicode input, remote toolbar docking, port-forward mux, DRM
capture, ...) silently never appear on an incoming-only build, which looks like
"the new settings did not arrive after upgrading".

The main screen already hides the "connect to a peer" entry from the same flag
(connection_page.dart / desktop_home_page.dart), and those files are untouched
here, so the client stays incoming-only; only the settings page is restored to
the same shape as the two-way build.

What it changes
---------------
  flutter/lib/desktop/pages/desktop_setting_page.dart
      `!bind.isIncomingOnly()` -> `true`
      `bind.isIncomingOnly()`  -> `false`

  Two call sites are deliberately left alone, because they only pick a label or
  hide the second recording-folder row - not a setting:
      translate(bind.isIncomingOnly() ? "Directory" : "Incoming")
      (showRootDir && bind.isIncomingOnly())

Nothing else is touched, so every other condition (isWeb, isWindows,
isDisableSettings, isOptionFixed, ...) keeps its original meaning.

Usage
-----
    python show_all_settings.py --rustdesk-root /path/to/rustdesk
"""

import argparse
import sys
from pathlib import Path

TARGET = Path("flutter") / "lib" / "desktop" / "pages" / "desktop_setting_page.dart"

NEGATED = "!bind.isIncomingOnly()"
CALL = "bind.isIncomingOnly()"

# Label-only / row-only uses of the flag. They are swapped out for placeholders
# so the blanket replacement below cannot reach them.
PROTECTED = [
    'translate(bind.isIncomingOnly() ? "Directory" : "Incoming")',
    '(showRootDir && bind.isIncomingOnly())',
]

MARKER = "// rdgen: incoming-only build keeps the full settings page"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rustdesk-root", required=True, help="Path to the RustDesk source root")
    args = parser.parse_args()

    target = Path(args.rustdesk_root) / TARGET
    if not target.is_file():
        print(f"[FAIL] {target} not found")
        return 1

    text = target.read_text(encoding="utf-8")
    if MARKER in text:
        print("[SKIP] settings page already shows every option")
        return 0

    # 1. Park the two label/row call sites.
    slots = {}
    for index, snippet in enumerate(PROTECTED):
        token = f"\x00RDGEN_PROTECTED_{index}\x00"
        if snippet in text:
            text = text.replace(snippet, token)
            slots[token] = snippet
        else:
            print(f"[WARN] label site not found, ignored: {snippet[:48]}")

    # 2. Open the gates.
    neg_count = text.count(NEGATED)
    text = text.replace(NEGATED, "true")
    call_count = text.count(CALL)
    text = text.replace(CALL, "false")

    # 3. Put the label/row call sites back.
    for token, snippet in slots.items():
        text = text.replace(token, snippet)

    if neg_count == 0 and call_count == 0:
        print("[FAIL] no isIncomingOnly() gate found - source layout changed")
        return 1

    # Append the breadcrumb at the end of the file: inserting lines above would
    # shift every hunk of hidecm.diff (which patches this same file).
    text = text.rstrip("\n") + "\n\n" + MARKER + "\n"

    target.write_text(text, encoding="utf-8")
    print(f"[OK]   {TARGET.as_posix()}: {neg_count} negated + {call_count} plain gate(s) opened")
    print("\nall steps applied")
    return 0


if __name__ == "__main__":
    sys.exit(main())
