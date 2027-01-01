# Read two rhythms against the same clock

## Contract

A note carries a key, a track and channel, and a nonempty half-open interval
of ticks on the file’s clock. Register belongs to the key. Each strip has a
start, an exclusive end and a shared horizontal scale. Clip holds at strip
boundaries, emit the attack once, and expose original endpoints on demand.
Separate pitches that overlap even in one source stream. A blank engraving
row does not imply a rest if another row of its stream is sounding.

The Android boundary is the existing Idriç Activity. The inputs to
`create_view : Activity → IO ()` and
`receive_action : Activity → View → IO ()` are an optional linked page
number and an actual tap target. Opening a piece pushes one Activity.
Turning pages within it replaces its content, never growing the Back stack.
A tap on a strip toggles only the detail in that strip. Only Practice opens
the local player. Out-of-range page numbers return to the opening example.

Reuse Leipzig’s checked host SMF and Android resource generators. The Idriç
base lacks their SMF, XML, PNG and whole-path framebuffer adapters.
The host resolves the digit masks through rough.framebuffer once per size.
Android inflates one bounded set of strips and scales them uniformly.
The generated DEX needs no C library or WebView for the rhythm pages.

## Build and checks

The [build](../../../reader/build.grease) runs the pinned direct compiler
on this source with `--cg dex` and emits a single Activity. The frontend
source build ran out of memory during Chez code generation. The
[verified compiler cache](https://github.com/isomorphisms/ib/actions/runs/53036863665)
at the [same pins](../../../reader/README.md#build-the-test-apk) reproduced the
earlier 0.1 and 0.2 APKs byte for byte and compiled the new Activity.
The host checker inspects the packaged DEX against actual resource IDs.
It covers launches, invalid page numbers, two open detail panels,
forward and reverse turns, index jumps, Back and practice settings.

The checked DEX shell currently supplies Activity callbacks. An on-device
renderer would need a checked View draw callback and a bounded pixel
transfer. The acceptance case is a live redraw of BWV 784 bar 25 after
rotation, with its simultaneous As aligned, three duration sizes and
the same decoded grayscale mask coverage. The present build scales
host-rendered strips. ART, Android presentation and physical C67 acceptance
are separate tests.
