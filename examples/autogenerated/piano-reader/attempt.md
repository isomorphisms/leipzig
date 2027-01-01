# Read Bach from a piano stand

A player sees the five starting pitches, harmony and repeated motion of
BWV 846 at a glance. A tap on a bar reveals its attacks. The library
opens one piece at a time. Back returns to the previous page.

## Contract before implementation

* create_view receives an Android Activity. Choose the prelude by default
  and a packaged page for an internal navigation request.
* receive_action receives the Activity and the actual tapped View. A
  bar changes only its own detail visibility. Back closes the current
  page. A named destination opens the corresponding layout.
* Compile these exports to DEX with the checked Activity adapter. Use
  platform layouts and resources. No network, files or MIDI parser at
  runtime. Keep the score data separate from navigation.
* Verify every destination, correspondence to the catalogue, every
  prelude attack and the independent decoding of the signed build.
  Record actual device observations separately from package checks.

## First build

The checked compiler produced a direct Activity DEX. Two clean builds
produced identical signed packages. The [build](../../../reader/build.grease)
runs nine tests and compares every linked note page with its input.
Decoding the DEX with an independent reader found the framework callbacks.
A separate host exercise stepped through the DEX with stand-ins for
Android objects, using the linked IDs. It checked the default page, 111
destinations, out-of-range requests, Back and independent expansion of
two bars. This exercise was outside the build.

The layout range from `guide` through `score_108` is contiguous in this
build. Changing the catalogue size requires changing both the bound and
the package check. Each bar must own a detail view. The query for that
view starts at the clicked bar, so the repeated IDs are local to the row.

## On-device checks still open

Launch on a C67. Check the digit colors, octave subscripts, long group
in bar 33, narrow-screen wrapping and scroll position after Back. Open
bars 16 and 17 together, then close just one. Open a fugue in the library
and check that all simultaneous notes remain legible. No device or
emulator result has been recorded.

## Jazz catalogue and optional local scores

The existing Idriç activity dispatches a named view to the layout of the same
name. The jazz index and individual pages use this same contract. Their names
sort between `guide` and `library`, inside the existing checked layout range.

On the build host each Weimar solo ID selects one metadata row and optionally
one local SMF. The input is an explicit directory or no directory. A present
file has to match the ID and published number of attacks. This catches many
mixups but cannot establish the identity of a performance. A missing file
produces a labelled catalogue entry. Only supplied inputs yield note groups.
The host adapter in [score-notes](../score-notes/attempt.md) already implements
the required SMF decoding and grouping. No new phone-side decoder is needed.
