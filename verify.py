#!/usr/bin/env python3
"""Sanity-check a StarDict bundle the way sdcv (and therefore KOReader) reads it.

Checks:
  1. .ifo parses and wordcount matches the number of .idx records
  2. every .idx record is sorted with stardict_strcmp order
     (g_ascii_strcasecmp, tie-broken by strcmp)
  3. every offset/size lands inside .dict
  4. a list of known headwords resolves through a binary search

Usage:  python3 verify.py [dir] [base-name]
"""
import os
import struct
import sys

EXPECTED = [
    "Fëanor", "Morgoth", "Sauron", "Silmarillion", "Valar", "Númenor",
    "Gondor", "Rohan", "Shire", "Moria", "Lothlórien", "Rivendell",
    "Nazgûl", "Palantír", "Ainur", "Ilúvatar", "Túrin", "Lúthien",
    "Gollum", "Sméagol", "Legolas", "Gimli", "Boromir", "Treebeard",
    "Barad-dûr", "Mount Doom", "One Ring", "Dúnedain",
]


def ascii_fold(s):
    """g_ascii_strcasecmp: only A-Z fold, everything else byte-compares."""
    return "".join(chr(ord(c) + 32) if "A" <= c <= "Z" else c for c in s)


def sdcv_key(s):
    return (ascii_fold(s), s)


def load(base):
    ifo = {}
    with open(base + ".ifo", encoding="utf-8") as f:
        first = f.readline().strip()
        if first != "StarDict's dict ifo file":
            raise SystemExit(f"bad .ifo header: {first!r}")
        for line in f:
            if "=" in line:
                k, v = line.rstrip("\n").split("=", 1)
                ifo[k] = v
    idx = open(base + ".idx", "rb").read()
    data = open(base + ".dict", "rb").read()
    words, offsets, sizes = [], [], []
    i = 0
    while i < len(idx):
        j = idx.index(b"\0", i)
        words.append(idx[i:j].decode("utf-8"))
        off, size = struct.unpack(">II", idx[j + 1:j + 9])
        offsets.append(off)
        sizes.append(size)
        i = j + 9
    return ifo, words, offsets, sizes, data


def main():
    d = sys.argv[1] if len(sys.argv) > 1 else "."
    name = sys.argv[2] if len(sys.argv) > 2 else "middle-earth"
    base = os.path.join(d, name)
    ifo, words, offsets, sizes, data = load(base)
    ok = True

    n = len(words)
    print(f"headwords        {n:,}  (ifo says {ifo.get('wordcount')})")
    if str(n) != ifo.get("wordcount"):
        print("  FAIL wordcount mismatch")
        ok = False

    if os.path.getsize(base + ".idx") != int(ifo.get("idxfilesize", -1)):
        print("  FAIL idxfilesize mismatch")
        ok = False

    bad_order = sum(1 for a, b in zip(words, words[1:]) if sdcv_key(a) > sdcv_key(b))
    print(f"sort order       {'ok' if bad_order == 0 else str(bad_order) + ' out of order'}")
    ok = ok and bad_order == 0

    bad_bounds = sum(1 for o, s in zip(offsets, sizes) if o + s > len(data))
    print(f"dict offsets     {'ok' if bad_bounds == 0 else str(bad_bounds) + ' out of bounds'}")
    ok = ok and bad_bounds == 0

    empty = sum(1 for o, s in zip(offsets, sizes) if s == 0)
    print(f"empty entries    {empty}")

    keys = [sdcv_key(w) for w in words]
    missed = []
    for q in EXPECTED:
        k = sdcv_key(q)
        lo, hi = 0, len(keys)
        while lo < hi:
            mid = (lo + hi) // 2
            if keys[mid] < k:
                lo = mid + 1
            else:
                hi = mid
        if lo < len(keys) and keys[lo] == k:
            continue
        missed.append(q)
    print(f"spot lookups     {len(EXPECTED) - len(missed)}/{len(EXPECTED)}")
    if missed:
        print("  missing:", ", ".join(missed))
        ok = False

    print("\nPASS" if ok else "\nFAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
