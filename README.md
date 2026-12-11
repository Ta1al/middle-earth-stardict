Middle-earth Encyclopedia for KOReader and StarDict
==================================================

A free, offline dictionary of Tolkien's legendarium: characters, places,
peoples, objects, titles, languages and events from The Hobbit, The Lord of
the Rings, The Silmarillion and the wider legendarium.

It is a **StarDict** dictionary, which means it works in KOReader, sdcv,
GoldenDict and anything else that reads `.ifo` / `.idx` / `.dict`.

**19,360 headwords, 6.0 MB.** Roughly 11,000 articles plus 8,200 redirect
aliases, so `Melkor` finds the `Morgoth` entry and `Sméagol` finds `Gollum`.

Contents
--------

    middle-earth.ifo
    middle-earth.idx
    middle-earth.dict

All three files must stay together and keep their names.

Why this exists
---------------

Tolkien reuses hundreds of names, and e-readers are bad at helping you
remember who or what they are. The Kindle's built-in dictionary is a
purchase-and-download affair and most "fictionary" files are `.mobi`, which
KOReader cannot read. This fills that gap: plain StarDict, no DRM, no network.

Installing in KOReader
----------------------

1. Create a folder on the device:

       /mnt/us/koreader/data/dict/tolkien/

2. Copy `middle-earth.ifo`, `middle-earth.idx` and `middle-earth.dict` into it
   — or the `middle-earth-brief.*` trio instead, if you want the spoiler-light
   edition. Do not install both.
3. Restart KOReader so it rescans the dictionary folder.
4. **Settings → Dictionary** — "Middle-earth Encyclopedia" appears in the list.
   Tick it. It can be enabled alongside WordNet or any other dictionary; KOReader
   shows results from every enabled one.
5. In a book, **long-press a word** to look it up.

Two editions
------------

Continuity errors are annoying; spoilers are worse. If you are on a first
read, take the **brief** edition:

| Files | What it is |
|---|---|
| `middle-earth-brief.*` | Identification only. Sentences that narrate an outcome (died, destroyed, betrayed, eventually…) are dropped. 3.2 MB. |
| `middle-earth.*` | The full lead paragraphs. 6.0 MB. Better for re-reads and reference. |

The brief build removes the outcome sentence from 1,085 entries, taking the
count of entries containing explicit outcome wording from 10% to 0.8%.

**It is not guaranteed spoiler-free.** Some entries state a fate in their very
first sentence, which is also the only thing that identifies the subject
(`Théoden … ruling for 39 years, from T.A. 2980 until his death`). The Fictionary
project solves this properly by curating per-book snapshots; this build does
not. If a name is adjacent to a plot point you have not reached, the full
edition will ruin it.

Install only one edition at a time — KOReader shows matches from every enabled
dictionary, so enabling both gives you the spoiler-free entry and the spoiler
in the same popup.

Look up multi-word names by selecting across the words (KOReader supports
dragging the selection handles). Unaccented spellings are included too, so
`Feanor` finds `Fëanor`.

Installing elsewhere
--------------------

    tar -cjf middle-earth.tar.bz2 middle-earth.*
    tar -xjf middle-earth.tar.bz2 -C ~/.local/share/stardict/dic/

or point `STARDICT_DATA_DIR` at a folder containing the three files.

Rebuilding
----------

    python3 build.py            # scrape Tolkien Gateway and rebuild
    python3 build.py --brief    # ... plus the spoiler-light edition
    python3 build.py --build-only

Only needs Python 3 and network access. The scrape takes roughly 25 minutes
because it walks every article on the wiki, 20 at a time, with a small delay
between requests.

    python3 verify.py            # structural + lookup check, no network

How it is built
---------------

* Source: every mainspace article on [Tolkien Gateway](https://tolkiengateway.net),
  restricted to the lead section (plain text, no wikitext).
* Redirects are imported as aliases, so `Melkor` resolves to `Morgoth` and
  `Isildur's Bane` to `One Ring`.
* ASCII-folded headwords are added for accented names.
* Pages about films, soundtracks, scenes, actors and other adaptations are
  filtered out with heuristics, along with stubs under 60 characters.
* Output is written as StarDict 2.4.2, sorted with the `g_ascii_strcasecmp`
  then `strcmp` ordering that `sdcv` (which KOReader shells out to) expects.

Licence
-------

The dictionary data is a derivative work of Tolkien Gateway and is licensed
under **CC BY-SA 4.0**, the same licence as the source wiki. Attribution:
[Tolkien Gateway](https://tolkiengateway.net) contributors.

`build.py` is released under the MIT licence.

This is an unofficial fan work. It is not affiliated with the Tolkien Estate,
Middle-earth Enterprises or Amazon.
