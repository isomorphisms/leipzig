"""Check the packaged Android resources, including the IDs used by the DEX."""

import re
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

aapt, apk, output = sys.argv[1:]
root = Path(output)
android = "{http://schemas.android.com/apk/res/android}"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def dump(*args):
    return subprocess.check_output([aapt, "dump", args[0], apk, *args[1:]], text=True)


with ZipFile(apk) as package:
    require(package.read("classes.dex") == (root / "classes.dex").read_bytes(), "DEX differs")
    require(not any(name.startswith("lib/") for name in package.namelist()), "unexpected native code")

table = dump("resources")
resources = {name: int(num, 16) for num, name in re.findall(r"resource (0x[0-9a-f]+) (\S+)", table)}
scores = [f"score_{i:03}" for i in range(109)]
jazz = ["jazz"] + [f"jazz_{i}" for i in (*range(215, 235), *range(309, 328))]
jazz += ["jazz_corea"] + [f"jazz_corea_{i:02}" for i in range(1, 21)]
pages = ["guide", *jazz, "library", "prelude"] + scores
first = resources["layout/guide"]
for index, name in enumerate(pages):
    require(resources[f"layout/{name}"] == first + index, f"layout bounds changed at {name}")
    if name != "prelude":
        require(f"id/{name}" in resources, f"no navigation ID for {name}")
require(table.count('0x0101026f="onClick"') >= 2, "missing click handlers")
require("uses-permission" not in dump("permissions"), "unexpected permission")
require(table.count("font;fgcolor=") >= 549, "missing foreground spans")

for name in pages + ["score_bar"]:
    path = f"res/layout/{name}.xml"
    packaged = dump("xmltree", "--file", path)
    elements = ElementTree.parse(root / path)
    expected_ids = [resources["id/" + element.get(android + "id").split("/")[1]]
                    for element in elements.iter() if element.get(android + "id")]
    actual_ids = [int(value, 16) for value in re.findall(r":id\(0x010100d0\)=@(0x[0-9a-f]+)", packaged)]
    require(actual_ids == expected_ids, f"view IDs differ for {name}")
    if name.startswith("jazz_"):
        require("autoLink(0x010100b0)=0x00000001" in packaged, f"missing web link in {name}")
    if name in scores or name in jazz:
        expected = [element.get(android + "text").replace(r"\n", "\n")
                    for element in elements.iter() if element.get(android + "text") is not None]
        # xmltree repeats the attribute indentation on each continuation line.
        # Expandable note groups are one level deeper than ordinary score labels.
        fields = re.findall(r'^([ ]*)A: [^\n]*?:text\(0x0101014f\)="(.*?)" \(Raw: ',
                            packaged, re.S | re.M)
        actual = [text.replace("\n" + indent, "\n") for indent, text in fields]
        require(actual == expected, f"note text changed while linking {name}")
print("Packaged pages, note text, click targets and DEX checked.")
