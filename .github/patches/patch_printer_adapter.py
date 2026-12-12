#!/usr/bin/env python3
"""Neutralise the code-signing gate inside printer_driver_adapter.dll.

The official adapter calls WinVerifyTrust on the calling executable and only
continues when the signer matches an embedded allow-list (``PURSLANE``,
``HUABING``, ``RUSTDESK``).  A self-compiled client is unsigned, so ``init()``
returns 1 and ``src/server.rs`` aborts with

    printer service init failed: Failed to init printer driver

which disables remote printing entirely.

The result of that check is a single ``bool`` stored next to the caller frame
and consumed by one branch in ``init``:

    0xf0c9:  cmp byte ptr [rbx + 0x101], 0
    0xf0cf:  je  <return 1>

Replacing that ``je rel32`` with six NOPs lets ``init`` proceed to build the
real adapter state (named pipe ``\\\\.\\pipe\\rdpdr\\query-raw\\<tag>`` and the
worker thread).  Everything else in the DLL, including the data path used by
``get_prn_data``/``free_prn_data``, is untouched.

The hook is located through the export table (``init`` + 0x139) and verified by
byte pattern, so a rebuilt adapter with shifted offsets still resolves, while a
structurally different one fails loudly instead of silently shipping a broken
printer.

Usage:
    python patch_printer_adapter.py <path-to-printer_driver_adapter.dll>
"""

from __future__ import annotations

import os
import struct
import sys

# Offset from the start of ``init`` to the ``je`` that consumes the signature
# verdict (0xf0c9 - 0xef90 for printer_driver_adapter 1.4).
GUARD_OFFSET = 0x139
# Bytes we expect there: ``je rel32``.
GUARD_PATTERN = b"\x0f\x84"
# How far we are willing to scan for the guard when the offset moved.
# Kept tight so the scan cannot leak into the next function in .text.
SCAN_WINDOW = 0x630

REPLACEMENT = b"\x90" * 6  # NOP out the conditional jump.


def _fail(msg: str) -> "NoReturn":  # type: ignore[name-defined]
    print("ERROR: " + msg, file=sys.stderr)
    raise SystemExit(1)


def patch(path: str) -> int:
    with open(path, "rb") as fh:
        data = bytearray(fh.read())

    if len(data) < 0x200 or data[:2] != b"MZ":
        _fail(f"{path} is not a PE file")

    pe = struct.unpack_from("<I", data, 0x3C)[0]
    if data[pe : pe + 4] != b"PE\0\0":
        _fail("missing PE signature")

    nsections = struct.unpack_from("<H", data, pe + 6)[0]
    opt_size = struct.unpack_from("<H", data, pe + 20)[0]
    opt = pe + 24
    magic = struct.unpack_from("<H", data, opt)[0]
    dd = opt + (112 if magic == 0x20B else 96)
    export_rva = struct.unpack_from("<I", data, dd)[0]
    if not export_rva:
        _fail("adapter has no export directory")

    sections = []
    off = opt + opt_size
    for _ in range(nsections):
        vsize, vaddr, rsize, rptr = struct.unpack_from("<IIII", data, off + 8)
        sections.append((vaddr, max(vsize, rsize), rptr))
        off += 40

    def rva_to_offset(rva: int):
        for vaddr, size, rptr in sections:
            if vaddr <= rva < vaddr + size:
                return rptr + (rva - vaddr)
        return None

    exp = rva_to_offset(export_rva)
    if exp is None:
        _fail("cannot map export directory")

    nnames = struct.unpack_from("<I", data, exp + 24)[0]
    funcs_rva = struct.unpack_from("<I", data, exp + 28)[0]
    names_rva = struct.unpack_from("<I", data, exp + 32)[0]
    ords_rva = struct.unpack_from("<I", data, exp + 36)[0]

    names_off = rva_to_offset(names_rva)
    funcs_off = rva_to_offset(funcs_rva)
    ords_off = rva_to_offset(ords_rva)
    if None in (names_off, funcs_off, ords_off):
        _fail("cannot map export name tables")

    init_rva = None
    for i in range(nnames):
        name_rva = struct.unpack_from("<I", data, names_off + 4 * i)[0]
        name_off = rva_to_offset(name_rva)
        end = data.index(b"\0", name_off)
        if data[name_off:end] == b"init":
            ordinal = struct.unpack_from("<H", data, ords_off + 2 * i)[0]
            init_rva = struct.unpack_from("<I", data, funcs_off + 4 * ordinal)[0]
            break
    if init_rva is None:
        _fail("export 'init' not found")

    init_off = rva_to_offset(init_rva)
    if init_off is None:
        _fail("cannot map 'init' code")

    # Preferred: the known relative offset.
    guard_off = None
    candidate = init_off + GUARD_OFFSET
    if data[candidate : candidate + 6] == REPLACEMENT:
        print("adapter already patched, nothing to do")
        return 0
    if data[candidate : candidate + 2] == GUARD_PATTERN:
        guard_off = candidate
    else:
        # Fallback: the only forward ``je rel32`` inside the init body.
        hits = []
        limit = min(len(data) - 6, init_off + SCAN_WINDOW)
        for pos in range(init_off, limit):
            if data[pos : pos + 2] == GUARD_PATTERN:
                rel = struct.unpack_from("<i", data, pos + 2)[0]
                if rel > 0:
                    hits.append(pos)
        if len(hits) == 1:
            guard_off = hits[0]
        else:
            _fail(
                "signature gate not found at init+0x%x and %d forward je found"
                % (GUARD_OFFSET, len(hits))
            )

    if data[guard_off : guard_off + 6] == REPLACEMENT:
        print("adapter already patched, nothing to do")
        return 0

    data[guard_off : guard_off + 6] = REPLACEMENT
    with open(path, "wb") as fh:
        fh.write(data)

    print(
        "patched printer_driver_adapter.dll: nop'd je at rva 0x%x (init+0x%x)"
        % (init_rva + (guard_off - init_off), guard_off - init_off)
    )
    return 0


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    target = sys.argv[1]
    if not os.path.exists(target):
        print("adapter not present at %s, skip" % target)
        return 0
    return patch(target)


if __name__ == "__main__":
    raise SystemExit(main())
