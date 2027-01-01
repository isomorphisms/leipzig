"""Check the linked content against the source pitches and the exported evidence."""

import csv
from collections import defaultdict
from pathlib import Path
import re
import subprocess
import sys
from xml.etree import ElementTree
from zipfile import ZipFile

from harmony import catalogue, SHARPS, FLATS
from score_notes import CATALOGUE, read_smf

aapt, apk, directory = sys.argv[1:]
out = Path(directory)
attr = "{http://schemas.android.com/apk/res/android}"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def dump(kind, *args):
    return subprocess.check_output([aapt, "dump", kind, apk, *args], text=True)


with ZipFile(apk) as package:
    require(package.read("classes.dex") == (out/"classes.dex").read_bytes(), "wrong DEX")
    require(not any(name.startswith("lib/") for name in package.namelist()), "unexpected native code")

table = dump("resources")
resources = {key: int(no, 16) for no, key in re.findall(r"resource (0x[0-9a-f]+) (\S+)", table)}
require("uses-permission" not in dump("permissions"), "unexpected permission")
require(table.count('0x0101026f="onClick"') >= 2, "lost actions")
entries = catalogue()
names = [f"score_{i:03}" for i in range(len(entries))]
pages = ["guide", "library", "prelude"] + names
records = defaultdict(list)
with (out/"Leipzig-harmony.tsv").open(encoding="utf-8") as stream:
    for row in csv.DictReader(stream, delimiter="\t"):
        records[row["file"]].append(row)
require(set(records) == {e["path"] for e in entries}, "missing files")
pcs = {name: n for nameset in (SHARPS, FLATS) for n, name in enumerate(nameset)}
bar_count = 0
starts = 0
for index, page in enumerate(pages):
    require(resources["layout/"+page] == resources["layout/guide"] + index, page)
    path = "res/layout/" + page + ".xml"
    tree = ElementTree.parse(out/path)
    compiled = dump("xmltree", "--file", path)
    expected = [item.get(attr+"text").replace(r"\n", "\n") for item in tree.iter() if item.get(attr+"text")]
    linked = re.findall(r':text\(0x0101014f\)="(.*?)" \(Raw: ', compiled, re.S)
    require(expected == [re.sub(r"\n +", "\n", t) for t in linked], f"linked text differs in {page}")
    view_ids = [resources["id/"+item.get(attr+"id").split("/")[1]] for item in tree.iter() if item.get(attr+"id")]
    linked_ids = [int(value, 16) for value in re.findall(r":id\(0x010100d0\)=@(0x[0-9a-f]+)", compiled)]
    require(view_ids == linked_ids, f"wrong view in {page}")
    if page == "library":
        require(view_ids == [resources["id/"+s] for s in ["back"]+names], "catalogue order")
    if page not in names:
        continue
    entry = entries[index - 3]
    file = entry["path"]
    bars = [item for item in tree.iter() if item.get(attr+"id") == "@+id/bar"]
    by_bar = defaultdict(list)
    _, _, attacks = read_smf((CATALOGUE.parent/file).read_bytes())
    last, cursor = 0, 0
    for row in records[file]:
        require(int(row["tick"]) == last < int(row["until_tick"]), "gap or overlap")
        by_bar[int(row["bar"])].append(row)
        last = int(row["until_tick"])
        expected_keys = []
        while cursor < len(attacks) and attacks[cursor][0] < last:
            tick, key = attacks[cursor]
            if not expected_keys or tick != attacks[cursor-1][0]:
                expected_keys.append([])
            expected_keys[-1].append(key)
            cursor += 1
        decoded = [[pcs[p[:-1]] + 12*(int(p[-1])+1) for p in group.split("+")]
                   for group in row["starts_in_order"].split(" · ") if group]
        require(decoded == expected_keys, f"wrong attacks {file} at {last}")
    require(cursor == len(attacks) and len(bars) == len(by_bar), file)
    starts += cursor
    for bar, view in enumerate(bars, 1):
        detail = [e for e in view if e.get(attr+"id") == "@+id/detail"]
        require(len(detail) == 1, "a bar must have one detail view")
        notes = detail[0].get(attr+"text").replace("\u200b", "")
        digits = " → ".join(r["degrees"] for r in by_bar[bar])
        require(digits in [e.get(attr+"text") for e in view.iter()], "chord mismatch")
        require(all(r["starts_in_order"] in notes for r in by_bar[bar]), "missing notes")
    bar_count += len(bars)
require(starts == 106215, "catalogue attack count")
print(f"Checked {len(names)} linked pieces, {bar_count} bars and {starts} attacks")
