#!/usr/bin/env python3
"""Build a StarDict 'Middle-earth Encyclopedia' from Tolkien Gateway (CC BY-SA).

Phase 1: pull every mainspace article's lead section + its redirect aliases.
Phase 2: filter out adaptation/media noise.
Phase 3: emit .ifo/.idx/.dict in StarDict 2.4.2 form, sorted the way sdcv
         (which KOReader shells out to) expects: stardict_strcmp ==
         g_ascii_strcasecmp, tie-broken by strcmp.
"""
import json
import os
import re
import struct
import sys
import time
import unicodedata
import urllib.parse
import urllib.request

API = "https://tolkiengateway.net/w/api.php"
UA = "KindleDictBuilder/0.1 (personal offline dictionary; one-off build)"
OUT = "/tmp/opencode/tolkien"
RAW = os.path.join(OUT, "raw.jsonl")

BATCH = 20          # TextExtracts caps exlimit at 20
SLEEP = 0.15
RETRIES = 4


def api(params):
    params = dict(params)
    params.setdefault("format", "json")
    params.setdefault("formatversion", "2")
    url = API + "?" + urllib.parse.urlencode(params)
    last = None
    for attempt in range(RETRIES):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"API failed: {last} :: {url[:200]}")


def last_title():
    # the greatest title seen so far under the Stardict/byte ordering, since
    # formatversion=2 does not preserve alphabetical order inside `pages`
    best = ""
    if not os.path.exists(RAW):
        return best
    with open(RAW, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                t = json.loads(line)["title"]
            except Exception:  # noqa: BLE001
                continue
            if stardict_sort_key(t) > stardict_sort_key(best):
                best = t
    return best


def fetch_all():
    """Walk allpages with gapfrom: a dropped `continue` can never end the
    crawl silently, and each batch covers 20 contiguous titles."""
    start = ""
    for a in sys.argv[1:]:
        if a.startswith("--from="):
            start = a.split("=", 1)[1]
    if not start:
        start = last_title()
    if start:
        print(f"resuming after {start!r}", flush=True)
    n_pages = 0
    n_req = 0
    t0 = time.time()
    mode = "a" if start else "w"
    with open(RAW, mode, encoding="utf-8") as fh:
        while True:
            params = {
                "action": "query",
                "generator": "allpages",
                "gapnamespace": "0",
                "gaplimit": str(BATCH),
                "prop": "extracts|redirects",
                "exintro": "1",
                "explaintext": "1",
                "exlimit": "max",
                "rdprop": "title",
                "rdlimit": "max",
            }
            if start:
                params["gapfrom"] = start
            data = api(params)
            n_req += 1
            pages = data.get("query", {}).get("pages", [])
            if not pages:
                print(f"  no pages returned at {start!r}, stopping", flush=True)
                break
            for p in pages:
                rec = {
                    "title": p.get("title", ""),
                    "extract": p.get("extract") or "",
                    "redirects": [r.get("title", "") for r in (p.get("redirects") or [])],
                }
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                n_pages += 1
            fh.flush()
            new_last = max((p.get("title", "") for p in pages), key=stardict_sort_key, default="")
            if not new_last or new_last == start:
                print(f"  no progress at {start!r}, stopping", flush=True)
                break
            start = new_last
            if n_req % 10 == 0:
                el = time.time() - t0
                print(f"  {n_pages} pages, {n_req} reqs, at {start!r}, {el:.0f}s", flush=True)
            time.sleep(SLEEP)
    print(f"fetched {n_pages} pages in {n_req} requests, {time.time()-t0:.0f}s", flush=True)


MEDIA_PAREN = re.compile(
    r"\((?:[^)]*\b(?:scene|soundtrack|song|track|film|movie|episode|game|actor|actress|"
    r"voice|artist|painter|illustrator|album|band|chapter|series|adaptation|trailer|"
    r"company|edition|translation|painting|illustration|radio|stage|musical|score|cast|"
    r"crew|production|review|parody|deleted|disambiguation|concept art|merchandise|"
    r"music|video|podcast|website)\b[^)]*)\)",
    re.I,
)

NOISE_TEXT = [re.compile(p, re.I) for p in (
    r"^is the .{0,40}scene of\b",
    r"^is (?:a|an|the) [^.]{0,60}\b(?:track|song) (?:from|by|on)\b",
    r"\b(?:is|was) (?:a|an) [^.]{0,80}\b(?:voice actor|film|television series|video game|"
    r"album|band|podcast|website|wiki|youtube channel|composer|screenwriter)\b",
    r"\b(?:is|was) (?:a|an) [^.]{0,40}\b(?:actor|actress)\b",
    r"\b(?:is|was) (?:a|an) [^.]{0,40}\b(?:German|American|British|New Zealand|Canadian|"
    r"Australian|Italian|French|Swedish|Norwegian|Dutch|Polish|Japanese)\b"
    r" [^.]{0,40}\b(?:artist|illustrator|painter|teacher|academic|scholar)\b",
    r"\bauction catalogue\b",
    r"\b(?:is|was) (?:a|an) [^.]{0,50}\b(?:book|novel|biography) (?:by|about|written)\b",
    r"\bwas (?:a|an) [^.]{0,60}\b(?:film|adaptation|television series|video game)\b",
    r"^is (?:a|an) (?:19|20)\d\d (?:film|video game|television series|book)\b",
    r"\bis the (?:author|translator|illustrator|editor|publisher|narrator) of\b",
    r"^is (?:the|a) (?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|"
    r"tenth|\d+(?:st|nd|rd|th)) (?:scene|track|episode|chapter)\b",
)]

TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"[ \t\u00a0]+")
NL_RE = re.compile(r"\n{3,}")


def clean(text):
    text = TAG_RE.sub(" ", text)
    text = text.replace("\u200b", "").replace("\ufeff", "")
    text = WS_RE.sub(" ", text)
    text = "\n".join(line.strip() for line in text.splitlines())
    text = NL_RE.sub("\n\n", text)
    return text.strip()


def ascii_fold(s):
    s = s.replace("ð", "d").replace("Ð", "D").replace("þ", "th").replace("Þ", "Th")
    s = s.replace("ø", "o").replace("Ø", "O").replace("æ", "ae").replace("Æ", "Ae")
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c))


MONTHS = ("January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December")
DATE_TITLE = re.compile(
    r"^(?:\d{1,2} (?:%s)|(?:%s) \d{1,2})$" % ("|".join(MONTHS), "|".join(MONTHS))
)


def keep(title, extract):
    if not title or not extract:
        return False
    if DATE_TITLE.match(title):
        return False
    if title.startswith('"'):
        return False
    if MEDIA_PAREN.search(title):
        return False
    if title.startswith(("List of ", "Timeline", "Index ", "Portal:")):
        return False
    if "/" in title:
        return False
    if ":" in title:
        return False
    if len(extract) < 35:
        return False
    for rx in NOISE_TEXT:
        if rx.search(extract):
            return False
    return True


def stardict_sort_key(w):
    """g_ascii_strcasecmp, then strcmp -- i.e. ASCII-only case folding."""
    low = "".join(chr(ord(c) + 32) if "A" <= c <= "Z" else c for c in w)
    return (low, w)


def all_titles(redirects=None):
    """Every mainspace title, 500 at a time -- cheap, no extracts.
    redirects=True -> only redirect pages, False -> only real articles."""
    out = []
    apcontinue = None
    while True:
        params = {
            "action": "query",
            "list": "allpages",
            "apnamespace": "0",
            "aplimit": "500",
        }
        if redirects is not None:
            params["apfilterredir"] = "redirects" if redirects else "nonredirects"
        if apcontinue:
            params["apcontinue"] = apcontinue
        data = api(params)
        for p in data.get("query", {}).get("allpages", []):
            out.append(p["title"])
        apcontinue = data.get("continue", {}).get("apcontinue")
        if not apcontinue:
            break
        time.sleep(SLEEP)
    return out


def repair():
    """Re-fetch articles that came back with an empty extract (the extract
    batcher silently drops pages past its 20-per-request budget)."""
    recs = []
    with open(RAW, encoding="utf-8") as f:
        for line in f:
            try:
                recs.append(json.loads(line))
            except Exception:  # noqa: BLE001
                pass
    have_text = {r["title"]: r["extract"] for r in recs}
    redirs = set(all_titles(redirects=True))
    broken = sorted(t for t, e in have_text.items() if not e and t not in redirs)
    print(f"{len(redirs)} redirects, {len(broken)} articles with empty extract", flush=True)
    fixed = 0
    with open(RAW, "a", encoding="utf-8") as fh:
        for i in range(0, len(broken), BATCH):
            chunk = broken[i:i + BATCH]
            data = api({
                "action": "query",
                "titles": "|".join(chunk),
                "prop": "extracts|redirects",
                "exintro": "1",
                "explaintext": "1",
                "exlimit": "max",
                "rdprop": "title",
                "rdlimit": "max",
            })
            for p in data.get("query", {}).get("pages", []):
                ex = p.get("extract") or ""
                if not ex:
                    continue
                fh.write(json.dumps({
                    "title": p.get("title", ""),
                    "extract": ex,
                    "redirects": [r.get("title", "") for r in (p.get("redirects") or [])],
                }, ensure_ascii=False) + "\n")
                fixed += 1
            fh.flush()
            if (i // BATCH) % 20 == 0:
                print(f"  {i}/{len(broken)} scanned, {fixed} fixed", flush=True)
            time.sleep(SLEEP)
    print(f"re-fetched {fixed} articles", flush=True)


def fill_missing():
    """Fetch only the pages the earlier interrupted crawl skipped."""
    have = set()
    if os.path.exists(RAW):
        with open(RAW, encoding="utf-8") as f:
            for line in f:
                try:
                    have.add(json.loads(line)["title"])
                except Exception:  # noqa: BLE001
                    pass
    titles = all_titles()
    missing = [t for t in titles if t not in have]
    print(f"wiki has {len(titles)} mainspace titles, {len(have)} fetched, "
          f"{len(missing)} missing", flush=True)
    n = 0
    with open(RAW, "a", encoding="utf-8") as fh:
        for i in range(0, len(missing), BATCH):
            chunk = missing[i:i + BATCH]
            data = api({
                "action": "query",
                "titles": "|".join(chunk),
                "prop": "extracts|redirects",
                "exintro": "1",
                "explaintext": "1",
                "exlimit": "max",
                "rdprop": "title",
                "rdlimit": "max",
            })
            for p in data.get("query", {}).get("pages", []):
                rec = {
                    "title": p.get("title", ""),
                    "extract": p.get("extract") or "",
                    "redirects": [r.get("title", "") for r in (p.get("redirects") or [])],
                }
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                n += 1
            fh.flush()
            if (i // BATCH) % 10 == 0:
                print(f"  {n}/{len(missing)}", flush=True)
            time.sleep(SLEEP)
    print(f"fetched {n} missing pages", flush=True)


REF_RE = re.compile(r"<ref[^>]*?/>|<ref[^>]*?>.*?</ref>", re.S | re.I)
COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
TABLE_RE = re.compile(r"\{\|.*?\|\}", re.S)
INNER_TPL_RE = re.compile(r"\{\{[^{}]*\}\}")
TAG_RE = re.compile(r"<[^>]+>")
LINK_RE = re.compile(r"\[\[([^\]|#]*)(?:#[^\]|]*)?(?:\|([^\]]*))?\]\]")
QUOTE_RE = re.compile(r"'{2,}")
MAGIC_RE = re.compile(r"__[A-Z]+__")
HEADING_RE = re.compile(r"^\s*==+.*?==+\s*$", re.M)


def wikitext_lead(raw):
    """Fallback for the ~350 articles TextExtracts refuses to intro-ify."""
    text = COMMENT_RE.sub("", raw)
    text = REF_RE.sub("", text)
    text = TABLE_RE.sub("", text)
    prev = None
    while prev != text:          # strip innermost templates until stable
        prev, text = text, INNER_TPL_RE.sub("", text)
    m = HEADING_RE.search(text)
    if m:
        text = text[:m.start()]
    text = LINK_RE.sub(lambda mo: (mo.group(2) or mo.group(1)).strip(), text)
    text = TAG_RE.sub(" ", text)
    text = QUOTE_RE.sub("", text)
    text = MAGIC_RE.sub("", text)
    text = text.replace("&nbsp;", " ").replace("&amp;", "&")
    text = "\n".join(l.strip() for l in text.splitlines())
    text = re.sub(r"\n{2,}", "\n\n", text).strip()
    return text


def repair_wikitext():
    """Pull the lead straight from wikitext for pages with no extract."""
    recs = []
    with open(RAW, encoding="utf-8") as f:
        for line in f:
            try:
                recs.append(json.loads(line))
            except Exception:  # noqa: BLE001
                pass
    have_text = {r["title"]: r["extract"] for r in recs}
    redirs = set(all_titles(redirects=True))
    broken = sorted(t for t, e in have_text.items() if not e and t not in redirs)
    print(f"reparsing {len(broken)} articles from wikitext", flush=True)
    fixed = 0
    with open(RAW, "a", encoding="utf-8") as fh:
        for i in range(0, len(broken), 50):
            chunk = broken[i:i + 50]
            data = api({
                "action": "query",
                "titles": "|".join(chunk),
                "prop": "revisions|redirects",
                "rvprop": "content",
                "rvslots": "main",
                "rdprop": "title",
                "rdlimit": "max",
            })
            for p in data.get("query", {}).get("pages", []):
                revs = p.get("revisions") or []
                if not revs:
                    continue
                body = wikitext_lead(revs[0]["slots"]["main"]["content"])
                if len(body) < 35:
                    continue
                fh.write(json.dumps({
                    "title": p.get("title", ""),
                    "extract": body[:1200],
                    "redirects": [r.get("title", "") for r in (p.get("redirects") or [])],
                }, ensure_ascii=False) + "\n")
                fixed += 1
            fh.flush()
            print(f"  {min(i+50, len(broken))}/{len(broken)}, {fixed} fixed", flush=True)
            time.sleep(SLEEP)
    print(f"reparsed {fixed} articles", flush=True)


SENT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"“'(\[ÆØÅÉ])")
SPOIL_RE = re.compile(
    r"\b(?:died|dies|death|killed|slain|slays|slaying|destroyed|destroys|destruction|"
    r"defeated|betrayed|betrayal|murdered|executed|perished|fell at|was slain|"
    r"tortured|corrupted|revealed|turns out|ultimately|eventually|in the end|"
    r"doomed|wounded|mortally|beheaded|drowned|burned to death)\b",
    re.I,
)


def brief(text, keep_sentences=2):
    """Spoiler-light entry: identification first, then only sentences that
    do not narrate an outcome. Used for the -brief edition."""
    sents = [s.strip() for s in SENT_RE.split(text.replace("\n", " ")) if s.strip()]
    if not sents:
        return text
    out = [sents[0]]
    for s in sents[1:]:
        if len(out) >= keep_sentences:
            break
        if SPOIL_RE.search(s):
            continue
        out.append(s)
    return " ".join(out)


def write_stardict(name, entries, bookname, description):
    pairs = sorted(entries.items(), key=lambda kv: stardict_sort_key(kv[0]))
    dict_path = os.path.join(OUT, name + ".dict")
    idx_path = os.path.join(OUT, name + ".idx")
    ifo_path = os.path.join(OUT, name + ".ifo")

    idx = bytearray()
    offset = 0
    with open(dict_path, "wb") as df:
        for word, body in pairs:
            payload = body.encode("utf-8")
            df.write(payload)
            wb = word.encode("utf-8")
            idx += wb + b"\x00" + struct.pack(">II", offset, len(payload))
            offset += len(payload)
    with open(idx_path, "wb") as f:
        f.write(idx)

    ifo = (
        "StarDict's dict ifo file\n"
        "version=2.4.2\n"
        f"wordcount={len(pairs)}\n"
        f"idxfilesize={len(idx)}\n"
        f"bookname={bookname}\n"
        "sametypesequence=m\n"
        f"description={description}\n"
        "date=2026.12.11\n"
    )
    with open(ifo_path, "w", encoding="utf-8") as f:
        f.write(ifo)

    for p in (ifo_path, idx_path, dict_path):
        print(f"{os.path.basename(p):<28} {os.path.getsize(p):>10,} bytes", flush=True)


def main():
    os.makedirs(OUT, exist_ok=True)
    if "--reparse" in sys.argv:
        repair_wikitext()
    elif "--repair" in sys.argv:
        repair()
    elif "--fill" in sys.argv:
        fill_missing()
    elif "--build-only" not in sys.argv:
        fetch_all()

    entries = {}   # headword -> text
    alias_count = 0
    kept = 0
    for line in open(RAW, encoding="utf-8"):
        rec = json.loads(line)
        title = rec["title"].strip()
        text = clean(rec["extract"])
        if not keep(title, text):
            continue
        kept += 1
        body = text
        entries.setdefault(title, body)
        for alias in rec["redirects"]:
            alias = alias.strip()
            if not alias or alias in entries:
                continue
            if MEDIA_PAREN.search(alias) or alias.startswith('"') or ":" in alias:
                continue
            entries[alias] = body
            alias_count += 1
        # ASCII-folded variant, so unaccented spellings also match
        folded = ascii_fold(title)
        if folded != title and folded not in entries:
            entries[folded] = body

    print(f"kept {kept} articles -> {len(entries)} headwords ({alias_count} redirect aliases)", flush=True)

    write_stardict(
        "middle-earth", entries, "Middle-earth Encyclopedia",
        "Names, places, peoples and things of Tolkien's legendarium. "
        "Lead sections from Tolkien Gateway (https://tolkiengateway.net), "
        "CC BY-SA 4.0. Contains plot spoilers.",
    )

    if "--brief" in sys.argv:
        brief_entries = {w: brief(t) for w, t in entries.items()}
        write_stardict(
            "middle-earth-brief", brief_entries,
            "Middle-earth Encyclopedia (brief)",
            "Spoiler-light abridgement: identification only, outcome sentences "
            "removed. Derived from Tolkien Gateway (https://tolkiengateway.net), "
            "CC BY-SA 4.0. Not guaranteed spoiler-free.",
        )


if __name__ == "__main__":
    main()
