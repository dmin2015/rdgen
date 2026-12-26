#!/usr/bin/env python3
"""
rdgen_ui_tweaks.py

Two desktop (Flutter) UI tweaks for the custom client:

1. Peer card note text
   - Remove the "username@hostname" line from the card body.
   - Show the note with the same font size as the alias (titleSmall),
     instead of the tiny 10-px grey text.

2. Address book group list
   - Replace the DropdownButton2 picker with a flat, always-visible list
     so every address book is shown without clicking a dropdown.
   - Put a divider between adjacent address books.
   - Keep the loading progress bar in a fixed-height slot so switching
     address book does not push the panel down.

Files touched
-------------
  flutter/lib/common/widgets/peer_card.dart    (both grid and tile/list cards)
  flutter/lib/common/widgets/address_book.dart (_buildAbDropdown -> flat list)

Idempotent: a marker comment is appended to each patched file; re-running
skips files that already carry the marker.

Usage
-----
    python rdgen_ui_tweaks.py --rustdesk-root /path/to/rustdesk
"""

import argparse
import sys
from pathlib import Path

MARKER = "// rdgen_ui_tweaks applied"


def log(msg: str) -> None:
    print(f"[rdgen_ui_tweaks] {msg}")


# ---------------------------------------------------------------------------
# peer_card.dart
# ---------------------------------------------------------------------------
def patch_peer_card(root: Path) -> bool:
    p = root / "flutter/lib/common/widgets/peer_card.dart"
    if not p.exists():
        log(f"SKIP {p} (not found)")
        return False
    s = p.read_text(encoding="utf-8")
    if MARKER in s:
        log(f"SKIP {p.name} (already applied)")
        return True

    # ---- grid card (_buildPeerCard) ---------------------------------------
    # Old: a Row with the name text (fontSize 12) followed by a separate
    #      Row with the note text (fontSize 10).
    # New: a single Row showing the note (or the name as fallback when the
    #      note is empty) at titleSmall size -- same as the alias label.
    old_grid = (
        "                              Row(\n"
        "                                children: [\n"
        "                                  Expanded(\n"
        "                                    child: Tooltip(\n"
        "                                      message: name,\n"
        "                                      waitDuration: const Duration(seconds: 1),\n"
        "                                      child: Text(\n"
        "                                        name,\n"
        "                                        style: const TextStyle(\n"
        "                                            color: Colors.white70,\n"
        "                                            fontSize: 12),\n"
        "                                        textAlign: TextAlign.center,\n"
        "                                        overflow: TextOverflow.ellipsis,\n"
        "                                      ),\n"
        "                                    ),\n"
        "                                  ),\n"
        "                                ],\n"
        "                              ),\n"
        "                              if (_showNote(peer))\n"
        "                                Row(\n"
        "                                  children: [\n"
        "                                    Expanded(\n"
        "                                        child: Tooltip(\n"
        "                                      message: peer.note,\n"
        "                                      waitDuration: const Duration(seconds: 1),\n"
        "                                      child: Text(\n"
        "                                        peer.note,\n"
        "                                        style: const TextStyle(\n"
        "                                            color: Colors.white38,\n"
        "                                            fontSize: 10),\n"
        "                                        textAlign: TextAlign.center,\n"
        "                                        overflow: TextOverflow.ellipsis,\n"
        "                                      ),\n"
        "                                    ))\n"
        "                                  ],\n"
        "                                ),"
    )
    new_grid = (
        "                              Row(\n"
        "                                children: [\n"
        "                                  Expanded(\n"
        "                                    child: Tooltip(\n"
        "                                      message: _showNote(peer) ? peer.note : name,\n"
        "                                      waitDuration: const Duration(seconds: 1),\n"
        "                                      child: Text(\n"
        "                                        _showNote(peer) ? peer.note : name,\n"
        "                                        style: TextStyle(\n"
        "                                            color: Colors.white70,\n"
        "                                            fontSize: Theme.of(context).textTheme.titleSmall?.fontSize ?? 14),\n"
        "                                        textAlign: TextAlign.center,\n"
        "                                        overflow: TextOverflow.ellipsis,\n"
        "                                      ),\n"
        "                                    ),\n"
        "                                  ),\n"
        "                                ],\n"
        "                              ),"
    )
    if old_grid not in s:
        log(f"ERROR: grid-card anchor not found in {p.name}")
        return False
    s = s.replace(old_grid, new_grid, 1)

    # ---- tile / list card (makeChild) -------------------------------------
    # Old: Row with name (greyStyle) + optional note (greyStyle).
    # New: single Row showing note (or name fallback) at titleSmall size.
    old_tile = (
        "                      Row(\n"
        "                        children: [\n"
        "                          Flexible(\n"
        "                            child: Tooltip(\n"
        "                              message: name,\n"
        "                              waitDuration: const Duration(seconds: 1),\n"
        "                              child: Align(\n"
        "                                alignment: Alignment.centerLeft,\n"
        "                                child: Text(\n"
        "                                  name,\n"
        "                                  style: isPortrait ? null : greyStyle,\n"
        "                                  textAlign: TextAlign.start,\n"
        "                                  overflow: TextOverflow.ellipsis,\n"
        "                                ),\n"
        "                              ),\n"
        "                            ),\n"
        "                          ),\n"
        "                          if (showNote)\n"
        "                            Expanded(\n"
        "                              child: Tooltip(\n"
        "                                message: peer.note,\n"
        "                                waitDuration: const Duration(seconds: 1),\n"
        "                                child: Align(\n"
        "                                  alignment: Alignment.centerLeft,\n"
        "                                  child: Text(\n"
        "                                    peer.note,\n"
        "                                    style: isPortrait ? null : greyStyle,\n"
        "                                    textAlign: TextAlign.start,\n"
        "                                    overflow: TextOverflow.ellipsis,\n"
        "                                  ).marginOnly(\n"
        "                                      left: peerCardUiType.value ==\n"
        "                                              PeerUiType.list\n"
        "                                          ? 32\n"
        "                                          : 4),\n"
        "                                ),\n"
        "                              ),\n"
        "                            )\n"
        "                        ],\n"
        "                      ),"
    )
    new_tile = (
        "                      Row(\n"
        "                        children: [\n"
        "                          Expanded(\n"
        "                            child: Tooltip(\n"
        "                              message: _showNote(peer) ? peer.note : name,\n"
        "                              waitDuration: const Duration(seconds: 1),\n"
        "                              child: Align(\n"
        "                                alignment: Alignment.centerLeft,\n"
        "                                child: Text(\n"
        "                                  _showNote(peer) ? peer.note : name,\n"
        "                                  style: Theme.of(context).textTheme.titleSmall,\n"
        "                                  textAlign: TextAlign.start,\n"
        "                                  overflow: TextOverflow.ellipsis,\n"
        "                                ),\n"
        "                              ),\n"
        "                            ),\n"
        "                          ),\n"
        "                        ],\n"
        "                      ),"
    )
    if old_tile not in s:
        log(f"ERROR: tile-card anchor not found in {p.name}")
        return False
    s = s.replace(old_tile, new_tile, 1)

    s = s.replace("\n}", f"\n// {MARKER}\n}}", 1) if s.rstrip().endswith("}") else s + f"\n// {MARKER}\n"
    p.write_text(s, encoding="utf-8")
    log(f"OK {p.name} (grid + tile card note display)")
    return True


# ---------------------------------------------------------------------------
# address_book.dart
# ---------------------------------------------------------------------------
def patch_address_book(root: Path) -> bool:
    p = root / "flutter/lib/common/widgets/address_book.dart"
    if not p.exists():
        log(f"SKIP {p} (not found)")
        return False
    s = p.read_text(encoding="utf-8")
    if MARKER in s:
        log(f"SKIP {p.name} (already applied)")
        return True

    # Keep the progress bar inside a fixed-height slot so that switching
    # address book (progress shows/hides) never pushes the panel down.
    old_progress = (
        "              // NOT use Offstage to wrap LinearProgressIndicator\n"
        "              if (gFFI.abModel.currentAbLoading.value &&\n"
        "                  gFFI.abModel.currentAbEmpty)\n"
        "                const LinearProgressIndicator(),"
    )
    new_progress = (
        "              // rdgen: fixed-height progress slot so switching\n"
        "              // address book does not shift the panel below\n"
        "              SizedBox(\n"
        "                height: 4.0,\n"
        "                child: gFFI.abModel.currentAbLoading.value &&\n"
        "                        gFFI.abModel.currentAbEmpty\n"
        "                    ? const LinearProgressIndicator(minHeight: 4.0)\n"
        "                    : null,\n"
        "              ),"
    )
    if old_progress not in s:
        log(f"ERROR: progress indicator anchor not found in {p.name}")
        return False
    s = s.replace(old_progress, new_progress, 1)

    # Replace the whole _buildAbDropdown method with a flat list.
    # Find the method boundaries: from its signature to the closing "  }"
    # before the next method definition.
    method_start = s.find("  Widget _buildAbDropdown() {")
    if method_start < 0:
        log(f"ERROR: _buildAbDropdown not found in {p.name}")
        return False
    # Next method after _buildAbDropdown is _buildTagHeader
    method_end = s.find("  Widget _buildTagHeader()", method_start)
    if method_end < 0:
        log(f"ERROR: _buildTagHeader not found after _buildAbDropdown")
        return False

    new_method = '''  Widget _buildAbDropdown() {
    if (gFFI.abModel.legacyMode.value) {
      return Offstage();
    }
    final names = gFFI.abModel.addressBookNames();
    if (!names.contains(gFFI.abModel.currentName.value)) {
      return Offstage();
    }
    // order: personal first, then alphabetical
    final personalAddressBookName = gFFI.abModel.personalAddressBookName();
    bool contains = names.remove(personalAddressBookName);
    names.sort((a, b) => a.toLowerCase().compareTo(b.toLowerCase()));
    if (contains) {
      names.insert(0, personalAddressBookName);
    }

    final isOptFixed = isOptionFixed(kOptionCurrentAbName);
    return Obx(() {
      final currentName = gFFI.abModel.currentName.value;
      final items = <Widget>[];
      for (var i = 0; i < names.length; i++) {
        final e = names[i];
        if (i > 0) {
          items.add(Divider(
            height: 1,
            thickness: 1,
            indent: 8,
            endIndent: 8,
            color: Theme.of(context).dividerColor.withOpacity(0.15),
          ));
        }
        final isSelected = e == currentName;
        items.add(InkWell(
          onTap: isOptFixed
              ? null
              : () {
                  gFFI.abModel.setCurrentName(e);
                  bind.setLocalFlutterOption(k: kOptionCurrentAbName, v: e);
                },
          borderRadius: BorderRadius.circular(6),
          child: Container(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
            decoration: BoxDecoration(
              color: isSelected
                  ? Theme.of(context).colorScheme.primary.withOpacity(0.15)
                  : null,
              borderRadius: BorderRadius.circular(6),
            ),
            child: Text(
              gFFI.abModel.translatedName(e),
              style: TextStyle(
                fontSize: 14,
                fontWeight: isSelected ? FontWeight.bold : FontWeight.normal,
              ),
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
            ),
          ),
        ));
      }
      return ConstrainedBox(
        constraints: const BoxConstraints(maxHeight: 220),
        child: SingleChildScrollView(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: items,
          ),
        ),
      );
    });
  }

'''
    s = s[:method_start] + new_method + s[method_end:]

    s += f"\n// {MARKER}\n"
    p.write_text(s, encoding="utf-8")
    log(f"OK {p.name} (flat address book list + dividers + fixed progress slot)")
    return True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rustdesk-root", required=True)
    args = ap.parse_args()
    root = Path(args.rustdesk_root)
    if not root.is_dir():
        log(f"ERROR: {root} is not a directory")
        return 1

    ok = patch_peer_card(root)
    ok = patch_address_book(root) and ok
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
