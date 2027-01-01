"""Recover MIDI edges from the detail text verified against the linked APK."""

from collections import Counter
import csv
import re
from xml.etree import ElementTree

from harmony import catalogue
from score_notes import CATALOGUE, _read_edges

ANDROID = "{http://schemas.android.com/apk/res/android}"
NAMES = "C C♯ D D♯ E F F♯ G G♯ A A♯ B".split()
KEYS = {f"{NAMES[k % 12]}{k // 12 - 1}": k for k in range(128)}
COLUMNS = ("midi_path", "ticks_per_quarter", "track_channel_parts", "attacks", "releases",
           "distinct_onsets", "simultaneous_onsets", "max_attacks_at_one_tick",
           "carry_ins", "rest_segments", "strips", "pages", "source_vs_details")


def audit_score(path, pages):
    _, ppqn, attacks, releases = _read_edges((CATALOGUE.parent / path).read_bytes())
    starts, ends = [], []
    holds = rests = strips = previous = 0
    pending = Counter()
    for page in pages:
        for view in ElementTree.parse(page).iter("TextView"):
            if view.get(ANDROID + "id") != "@+id/detail":
                continue
            lines = view.get(ANDROID + "text").split(r"\n")
            start, end, rate = map(int, re.findall(r"\d+", lines[0]))
            if previous != start or end <= start or rate != ppqn:
                raise ValueError(f"{path} inconsistent clock at {start}")
            previous = end
            strips += 1
            source = None
            outgoing = Counter()
            for line in lines[1:]:
                if line.startswith("Part "):
                    _, track, channel = map(int, re.findall(r"\d+", line))
                    source = track - 1, channel - 1
                    continue
                if source is None:
                    raise ValueError(f"{path} missing part at {start}")
                if line.startswith("Rest"):
                    a, b = map(int, re.findall(r"\d+", line))
                    if not start <= a < b <= end:
                        raise ValueError(f"{path} invalid rest at {a}")
                    rests += 1
                    continue
                name, span, duration = line.split(" ")
                a, b = map(int, span.split("–"))
                key = KEYS[name.removeprefix("Hold ")]
                if a >= b or duration != f"({b-a})":
                    raise ValueError(f"{path} invalid printed length at {a}")
                if name.startswith("Hold "):
                    if not a < start < b:
                        raise ValueError(f"{path} invalid continuation at {start}")
                    pending[a, b, key, source] -= 1
                    holds += 1
                else:
                    if not start <= a < end:
                        raise ValueError(f"{path} misplaced start at {a}")
                    starts.append((a, key, *source))
                    ends.append((b, key, *source))
                if b > end:
                    outgoing[a, b, key, source] += 1
            if any(pending.values()):
                raise ValueError(f"{path} incoming holds differ at {start}")
            pending = outgoing
    if pending or sorted(starts) != attacks or sorted(ends) != releases:
        raise ValueError(f"{path} printed key events disagree with MIDI")
    groups = Counter(t for t, *_ in attacks)
    return (path, ppqn, len({(t, c) for _, _, t, c in attacks}), len(starts), len(ends),
            len(groups), sum(n > 1 for n in groups.values()), max(groups.values()),
            holds, rests, strips, len(pages), "PASS")


def audit(root):
    layout = root / "res/layout"
    rows = [audit_score(row["path"], sorted(layout.glob(f"score_{i:03}*.xml")))
            for i, row in enumerate(catalogue())]
    with (root / "intervals.tsv").open("w", encoding="utf-8", newline="") as record:
        writer = csv.writer(record, delimiter="\t", lineterminator="\n")
        writer.writerow(COLUMNS)
        writer.writerows(rows)
