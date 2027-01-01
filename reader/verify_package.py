"""Check the packaged Android resources, including the IDs used by the DEX."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO
from PIL import Image
import re
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

from audit_intervals import audit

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
    require([name for name in package.namelist() if name.startswith("assets/")] == ["assets/practice.html"], "unexpected score assets")
    score = package.read("assets/practice.html")
    require(score == (root / "payload/assets/practice.html").read_bytes(), "packaged practice score differs")
    require(b"default-src 'none'" in score and b"<a href" not in score, "practice must work offline")
    require(b"#333333" in score and b"#666666" in score, "palette missing")
    for color in re.findall(rb"#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})\b", score):
        width = len(color) // 3
        require(color == color[:width] * 3, f"unexpected color #{color.decode()}")

table = dump("resources")
(root / "resources.txt").write_text(table)
resources = {name: int(num, 16) for num, name in re.findall(r"resource (0x[0-9a-f]+) (\S+)", table)}
scores = sorted(name.split("/")[1] for name in resources if re.fullmatch(r"layout/score_\d{3}(_\d{3})?", name))
pages = ["guide", "library", "opening", "practice", "prelude"] + scores
first = resources["layout/guide"]
for index, name in enumerate(pages + ["score_bar"]):
    require(resources[f"layout/{name}"] == first + index, f"layout bounds changed at {name}")
    if name not in ("opening", "score_bar"):
        require(f"id/{name}" in resources, f"no navigation ID for {name}")
require(table.count('0x0101026f="onClick"') >= 2, "missing click handlers")
require("uses-permission" not in dump("permissions"), "unexpected permission")
require(table.count("font;fgcolor=") >= 549, "missing foreground spans")
badging = dump("badging")
require("package: name='org.isomorphisms.leipzig.rhythm' versionCode='6' versionName='0.6'" in badging
        and "application-label:'Leipzig Rhythm'" in badging, "unexpected Rhythm test identity")
actions = {
    "opening": {"library", "practice", "score_000", "score_004", "score_030", "score_033"},
    "practice": {"back", "prelude"},
    "prelude": {"back", "guide", "library", "score_000"},
    "library": {"back"} | {f"score_{i:03}" for i in range(109)},
    "guide": {"back"},
    "score_bar": {"back"},
}
for i in range(109):
    piece = [s for s in scores if s.startswith(f"score_{i:03}")]
    require(piece, f"missing score {i}")
    for j, name in enumerate(piece):
        links = {"back"}
        if j:
            links.update([piece[j-1], piece[0]])
        else:
            links.update(piece[1:])
        if j+1 < len(piece):
            links.add(piece[j+1])
        actions[name] = links


def check_page(name):
    path = f"res/layout/{name}.xml"
    packaged = dump("xmltree", "--file", path)
    require(("android.webkit.WebView" in packaged) == (name == "practice"), f"unexpected view in {name}")
    elements = ElementTree.parse(root / path)
    expected_ids = [resources["id/" + element.get(android + "id").split("/")[1]]
                    for element in elements.iter() if element.get(android + "id")]
    actual_ids = [int(value, 16) for value in re.findall(r":id\(0x010100d0\)=@(0x[0-9a-f]+)", packaged)]
    require(actual_ids == expected_ids, f"view IDs differ for {name}")
    buttons = {item.get(android+"id").split("/")[1] for item in elements.iter("Button")}
    require(buttons == actions[name], f"wrong tap destinations in {name}")
    panels = [e for e in elements.iter() if e.get(android+"id") == "@+id/bar"]
    for panel in panels:
        require(panel.get("style") == "@style/Roll" and
                sum(item.get(android+"id") == "@+id/detail" for item in panel) == 1, f"broken details in {name}")
    if name not in scores and name not in ("opening", "prelude"):
        return []
    images = [item.get(android+"src").removeprefix("@") for item in elements.iter("ImageView")]
    refs = [int(v, 16) for v in re.findall(r":src\(0x[0-9a-f]+\)=@(0x[0-9a-f]+)", packaged)]
    require(len(panels) == len(images) > 0 and refs == [resources[x] for x in images],
            f"wrong strip references in {name}")
    if name == "prelude":
        require(images == [f"drawable/figure_{i:02}" for i in range(1, 36)], "wrong Prelude contours")
        return images
    expected = [p.find("TextView[@{http://schemas.android.com/apk/res/android}id='@+id/detail']")
                for p in panels]
    expected = [t.get(android+"text").replace(r"\n", "\n") for t in expected]
    text = re.findall(r':text\(0x0101014f\)="(.*?)" \(Raw: ', packaged, re.S)
    require([re.sub(r"\n +", "\n", t) for t in text if t.startswith("Ticks ")] == expected,
            f"interval details changed in {name}")
    return images


with ThreadPoolExecutor(max_workers=4) as workers:
    linked = dict(zip(pages + ["score_bar"], workers.map(check_page, pages + ["score_bar"])))
images = [image for name in scores for image in linked[name]]
require(len(images) == 6434 and linked["opening"] == ["drawable/b033_0025_1"], "strip count or featured bar")
with ZipFile(apk) as package:
    contours = {Path(path).stem: path for path in package.namelist() if path.endswith(".png")}
    require(set(contours) == {name.split("/")[1] for name in linked["prelude"]}, "Prelude figures differ")
    for filename, path in contours.items():
        source = root / "res/drawable-nodpi" / (filename + ".png")
        with Image.open(source) as original, Image.open(BytesIO(package.read(path))) as linked_image:
            require(original.size == linked_image.size and
                    original.convert("RGBA").tobytes() == linked_image.convert("RGBA").tobytes(),
                    f"changed Prelude pixels in {path}")
    drawings = {Path(path).stem: path for path in package.namelist() if path.endswith(".webp")}
    require(set(drawings) == {name.split("/")[1] for name in images}, "unreferenced or missing bitmaps")
    raw = dict(row.split("\t") for row in (root/"framebuffer.tsv").read_text().splitlines())
    require(set(raw) == set(drawings), "framebuffer manifest differs")
    for filename, path in drawings.items():
        source = root / "res/drawable-nodpi" / (filename + ".webp")
        payload = package.read(path)
        require(payload == source.read_bytes(), f"changed image in {path}")
        with Image.open(BytesIO(payload)) as frame:
            require(frame.mode == "RGB" and frame.width == 768, f"unexpected strip format {path}")
            red, green, blue = frame.split()
            plane = red.tobytes()
            require(plane == green.tobytes() == blue.tobytes() and sha256(plane).hexdigest() == raw[filename],
                    f"changed gray pixels in {path}")
audit(root)
print(f"Verified {len(scores)} linked pages, {len(images)} strips, their tick intervals, tap targets and DEX.")
