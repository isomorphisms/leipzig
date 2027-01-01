"""Run Leipzig's emitted DEX against host stand-ins and aapt2 dump resources.

Only the instructions and object calls used by this activity are implemented.
This checks navigation, local expansion, page changes and WebView configuration.
Android inflation, rendering, audio and ART verification require independent checks.
"""

import hashlib
import re
import struct
import sys
import zlib
from pathlib import Path

if not __debug__ or len(sys.argv) != 3:
    sys.exit("usage: python3 check_activity.py CLASSES.DEX RESOURCES.TXT (enable assertions)")

dex = Path(sys.argv[1]).read_bytes()
table_text = Path(sys.argv[2]).read_text(encoding="utf-8")
package = "org.isomorphisms.leipzig.rhythm"
assert f"Package name={package} id=" in table_text
resources = {"id": {}, "layout": {}}
for key, kind, name in re.findall(r"^\s*resource (0x[\da-fA-F]+) (id|layout)/(\w+)\b", table_text, re.M):
    assert name not in resources[kind], (name, "duplicate")
    resources[kind][name] = int(key, 16)
ids, layouts = resources["id"], resources["layout"]
by_id = {key: name for name, key in ids.items()}
assert len(by_id) == len(ids)
pieces = [[] for _ in range(109)]
score_name = re.compile(r"score_(\d{3})(?:_(\d{3}))?")
for name in sorted(layouts):
    match = score_name.fullmatch(name)
    if match:
        number = int(match[1])
        assert number < len(pieces), name
        piece = pieces[number]
        suffix = f"_{len(piece):03}" if piece else ""
        assert name == f"score_{number:03}{suffix}", name
        piece.append(name)
assert all(pieces) and any(len(piece) > 1 for piece in pieces)
scores = [name for piece in pieces for name in piece]
pages = ["guide", "library", "opening", "practice", "prelude"] + scores
assert set(layouts) == {*pages, "score_bar"}
assert [layouts[name] for name in pages] == list(range(layouts["guide"], layouts["score_bar"]))
assert set(ids) >= {"sheet", "bar", "back", "detail", "library", "guide", "practice", "prelude"}
assert {name for name in ids if score_name.fullmatch(name)} == set(scores)
score_keys = {layouts[name] for name in scores}
print("Host DEX SHA-256", hashlib.sha256(dex).hexdigest())


def read(fmt, pos):
    return struct.unpack_from("<" + fmt, dex, pos)


def u16(pos):
    return read("H", pos)[0]


def u32(pos):
    return read("I", pos)[0]


def signed(value, bits):
    return value - (1 << bits) if value & (1 << (bits - 1)) else value


def uleb(pos):
    value = 0
    for shift in range(0, 35, 7):
        octet = dex[pos]
        pos += 1
        value |= (octet & 127) << shift
        if octet < 128:
            return value, pos
    raise ValueError("uleb overflow")


def entries(offset, width):
    count, pos = read("II", offset)
    return range(pos, pos + width * count, width)


def string(pos):
    size, pos = uleb(pos)
    assert dex[pos + size] == 0
    return dex[pos:pos + size].decode("ascii")


def prototype(pos):
    _, result, params = read("III", pos)
    args = [types[u16(params + 4 + 2*i)] for i in range(u32(params))] if params else []
    return "(" + "".join(args) + ")" + types[result]


assert dex[:8] == b"dex\n035\0"
assert u32(32) == len(dex) and zlib.adler32(dex[12:]) == u32(8)
assert hashlib.sha1(dex[32:]).digest() == dex[12:32]
strings = [string(u32(pos)) for pos in entries(56, 4)]
types = [strings[u32(pos)] for pos in entries(64, 4)]
protos = [prototype(pos) for pos in entries(72, 12)]
methods = [(types[u16(p)], strings[u32(p+4)], protos[u16(p+2)]) for p in entries(88, 8)]
clazz, = entries(96, 32)
own = types[u32(clazz)]
assert own == "LIdric/Generated;" and types[u32(clazz+8)] == "Landroid/app/Activity;"
offset = u32(clazz + 24)
counts = []
for _ in range(4):
    count, offset = uleb(offset)
    counts.append(count)
assert counts[:2] == [0, 0]
code = {}
for count in counts[2:]:
    method = 0
    for _ in range(count):
        delta, offset = uleb(offset)
        flags, offset = uleb(offset)
        pos, offset = uleb(offset)
        method += delta
        typ, name, sig = methods[method]
        assert typ == own and flags & 1 and name not in code
        assert bool(flags & 8) == (name not in ("onClick", "onCreate", "<init>"))
        regs, ins, outs, tries, debug, size = read("HHHHII", pos)
        assert tries == 0
        code[name] = (sig, regs, ins, outs, read(f"{size}H", pos + 16))
assert code["<init>"][0] == "()V"
assert code["onClick"][0] == "(Landroid/view/View;)V"
assert code["onCreate"][0] == "(Landroid/os/Bundle;)V"
seen = set()


def execute(name, *args):
    sig, regs, ins, outs, words = code[name]
    assert len(args) == ins
    registers = [None] * (regs - ins) + list(args)
    pc = 0
    result = None
    for _ in range(1000):
        assert 0 <= pc < len(words)
        seen.add((name, pc))
        op, high = words[pc] & 255, words[pc] >> 8
        a, b = high & 15, high >> 4
        if op in (1, 7):  # move, move-object
            registers[a] = registers[b]
        elif op in (2, 8):
            registers[high] = registers[words[pc + 1]]
            pc += 1
        elif op in (10, 12):  # move-result, move-result-object
            assert (op == 10) == isinstance(result, int)
            registers[high] = result
        elif op == 14:
            return
        elif op in (15, 17):
            return registers[high]
        elif op == 18:
            registers[a] = signed(b, 4)
        elif op == 19:
            registers[high] = signed(words[pc + 1], 16)
            pc += 1
        elif op == 26:
            registers[high] = strings[words[pc + 1]]
            pc += 1
        elif op == 31:  # check-cast of the specific view returned by the activity
            assert types[words[pc + 1]] == WebView.owner
            view = registers[high]
            assert isinstance(view, WebView)
            view.checked = True
            pc += 1
        elif op == 34:
            assert types[words[pc + 1]] == Intent.owner
            registers[high] = Intent()
            pc += 1
        elif op in (40, 41):  # goto, goto/16
            pc += signed(high, 8) if op == 40 else signed(words[pc + 1], 16)
            continue
        elif 50 <= op <= 55:
            x, y = registers[a], registers[b]
            condition = [x == y, x != y, x < y, x >= y, x > y, x <= y][op - 50]
            pc += signed(words[pc + 1], 16) if condition else 2
            continue
        elif 110 <= op <= 114 or 116 <= op <= 120:  # invoke or invoke/range
            owner, target, descriptor = methods[words[pc + 1]]
            pick = words[pc + 2]
            if op < 116:
                assert b <= 5
                indices = ([(pick >> (4*i)) & 15 for i in range(4)] + [a])[:b]
            else:
                indices = range(pick, pick + high)
            assert len(indices) <= outs
            params = [registers[i] for i in indices]
            if owner == own:
                assert op in (113, 119) and code[target][0] == descriptor
                result = execute(target, *params)
            else:
                receiver, *arguments = params
                if receiver is None:
                    raise RuntimeError("null receiver for " + target)
                assert owner == receiver.owner, (owner, target)
                if target == "<init>":
                    assert op in (112, 118) and descriptor == "()V"
                    receiver.created = True
                    result = None
                else:
                    assert op in ((111, 117) if target == "onCreate" else (110, 116)), target
                    assert receiver.api.get(target) == descriptor, (owner, target, descriptor)
                    result = getattr(receiver, target)(*arguments)
            pc += 2
        else:
            raise ValueError((name, pc, hex(op)))
        pc += 1
    raise ValueError("step limit")


class Resources:
    owner = "Landroid/content/res/Resources;"
    api = {"getIdentifier": "(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)I",
           "getResourceEntryName": "(I)Ljava/lang/String;"}

    def getIdentifier(self, name, kind, pkg):
        assert pkg == package
        return resources[kind].get(name, 0)

    def getResourceEntryName(self, key):
        return by_id[key]


class Intent:
    owner = "Landroid/content/Intent;"
    api = {"getIntExtra": "(Ljava/lang/String;I)I",
           "setClassName": "(Ljava/lang/String;Ljava/lang/String;)Landroid/content/Intent;",
           "putExtra": "(Ljava/lang/String;I)Landroid/content/Intent;"}

    def __init__(self):
        self.extras = {}

    def getIntExtra(self, key, fallback):
        assert key == "page"
        return self.extras.get(key, fallback)

    def setClassName(self, pkg, name):
        assert self.created and (pkg, name) == (package, "Idric.Generated")
        self.target = (pkg, name)
        return self

    def putExtra(self, key, value):
        self.extras[key] = value
        return self


class View:
    owner = "Landroid/view/View;"
    api = {"getId": "()I", "findViewById": "(I)Landroid/view/View;",
           "getVisibility": "()I", "setVisibility": "(I)V"}

    def __init__(self, name, child=None):
        self.key = ids[name]
        self.child = child
        self.visible = 8

    def getId(self):
        return self.key

    def findViewById(self, key):
        return self.child if self.child and self.child.key == key else None

    def getVisibility(self):
        return self.visible

    def setVisibility(self, value):
        self.visible = value


class Settings:
    owner = "Landroid/webkit/WebSettings;"
    expected = {"setBlockNetworkLoads": 1, "setAllowFileAccess": 0, "setAllowContentAccess": 0,
                "setDomStorageEnabled": 1, "setJavaScriptEnabled": 1}
    api = dict.fromkeys(expected, "(Z)V")

    def __init__(self):
        self.options = {}

    def __getattr__(self, name):
        def set_option(value):
            assert name in self.expected and value == self.expected[name], (name, value)
            self.options[name] = value
        return set_option


class WebView:
    owner = "Landroid/webkit/WebView;"
    api = {"getSettings": "()Landroid/webkit/WebSettings;", "loadUrl": "(Ljava/lang/String;)V"}

    def __init__(self):
        self.checked = False
        self.settings = Settings()
        self.loaded = False

    def getSettings(self):
        assert self.checked
        return self.settings

    def loadUrl(self, url):
        assert self.checked and not self.loaded and self.settings.options == Settings.expected
        assert url == "file:///android_asset/practice.html", url
        self.loaded = True


class Activity:
    owner = "Landroid/app/Activity;"
    api = {"onCreate": "(Landroid/os/Bundle;)V", "getResources": "()Landroid/content/res/Resources;",
           "getIntent": "()Landroid/content/Intent;", "setContentView": "(I)V",
           "findViewById": "(I)Landroid/view/View;", "finish": "()V",
           "startActivity": "(Landroid/content/Intent;)V"}

    def __init__(self, intent, expected_page):
        self.intent = intent
        self.closed = self.ready = False
        self.started = []
        self.displays = 0
        self.page = self.sheet = None
        execute("<init>", self)
        execute("onCreate", self, None)
        assert self.ready and self.displays == 1 and not self.started and not self.closed
        assert self.page == layouts[expected_page], (expected_page, self.page)
        if expected_page == "practice":
            assert self.sheet.loaded

    def onCreate(self, bundle):
        assert self.created and not self.ready
        self.ready = True

    def getResources(self):
        assert self.ready
        return Resources()

    def getIntent(self):
        assert self.ready
        return self.intent

    def setContentView(self, key):
        assert self.ready and not self.closed and layouts["guide"] <= key < layouts["score_bar"]
        if self.page is not None:
            assert self.page in score_keys and key in score_keys
        self.displays += 1
        self.page = key
        if key == layouts["practice"]:
            self.sheet = WebView()

    def findViewById(self, key):
        assert self.sheet is not None and key == ids["sheet"]
        return self.sheet

    def finish(self):
        assert not self.closed
        self.closed = True

    def startActivity(self, intent):
        assert not self.closed and intent.target == (package, "Idric.Generated")
        self.started.append(intent)


def open_page(source, name):
    before, displays, extras = len(source.started), source.displays, source.intent.extras.copy()
    execute("onClick", source, View(name))
    assert len(source.started) == before + 1 and not source.closed
    assert source.displays == displays and source.intent.extras == extras
    intent = source.started[-1]
    assert intent is not source.intent and intent.extras == {"page": layouts.get(name, 0)}
    return Activity(intent, name if name in layouts else "opening")


def back(activity):
    before, displays = len(activity.started), activity.displays
    execute("onClick", activity, View("back"))
    assert activity.closed and len(activity.started) == before and activity.displays == displays


def check_details(activity):
    before, displays, extras = len(activity.started), activity.displays, activity.intent.extras.copy()
    bars = [View("bar", View("detail")) for _ in range(2)]
    for index, expected in [(0, [0, 8]), (1, [0, 0]), (1, [0, 8]), (0, [8, 8])]:
        execute("onClick", activity, bars[index])
        assert [bar.child.visible for bar in bars] == expected
        assert not activity.closed and len(activity.started) == before and activity.displays == displays
        assert activity.intent.extras == extras


def turn(activity, name):
    before = activity.displays
    execute("onClick", activity, View(name))
    assert not activity.started and not activity.closed, name
    assert activity.displays == before + 1 and activity.page == layouts[name], name
    assert activity.intent.extras == {"page": layouts[name]}, name
    # A new instance reading the updated intent must reopen the current page.
    restored = Activity(activity.intent, name)
    back(restored)


home = Activity(Intent(), "opening")
check_details(home)
bad_requests = [-2**31, -1, 0, ids["bar"], layouts["guide"] - 1, layouts["score_bar"],
                layouts["score_bar"] + 1, 2**31 - 1]
for key in bad_requests:
    Activity(Intent().putExtra("page", key), "opening")
Activity(Intent().putExtra("page", layouts["opening"]), "opening")
assert "sheet" not in layouts
back(open_page(home, "sheet"))
for featured in ("score_000", "score_030", "score_033", "score_004"):
    back(open_page(home, featured))
practice = open_page(home, "practice")
print("PASS default opening, missing target,", len(bad_requests), "invalid requests and offline Practice")

prelude = open_page(practice, "prelude")
check_details(prelude)
back(open_page(prelude, "guide"))
back(open_page(prelude, "library"))
back(open_page(prelude, "score_000"))
back(prelude)
back(practice)

library = open_page(home, "library")
turns = 0
for piece in pieces:
    activity = open_page(library, piece[0])
    check_details(activity)
    for name in piece[1:]:
        turn(activity, name)
        check_details(activity)
    for name in reversed(piece[:-1]):
        turn(activity, name)
    # Longer pieces also expose a bar index on page one and a direct return.
    if len(piece) > 2:
        for name in piece[1:]:
            turn(activity, name)
            turn(activity, piece[0])
    turns += activity.displays - 1
    back(activity)
    assert not library.closed and library.page == layouts["library"]
back(library)
back(home)
print("PASS", len(pieces), "pieces,", len(scores), "score layouts,", turns,
      "in-place turns, intent restoration, Back and independent details.")
print(len(seen), "host DEX instruction addresses exercised.")
