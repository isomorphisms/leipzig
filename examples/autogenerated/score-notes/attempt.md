# Read the next note without a staff

The Idriç grammar check passed on Chez. The host adapter independently passed the full Leipzig catalogue checks.

## What a line means

A number counts quarter notes from the start of the MIDI file. A dot separates successive attacks. A plus sign joins simultaneous notes, low to high, including doubled pitches. C4 is middle C. Sharp labels identify black keys. A missing number means no new note started in that quarter. The display leaves out duration, exact timing within a quarter, original enharmonic spelling, dynamics and voice assignment. It makes no claim about meter, fingering or harmony.

## Type-system sketch

MIDI pitches are integers 0–127. The time coordinate is the absolute tick across all tracks at one pulses-per-quarter-note resolution. A quarter has a one-based index and a time-ordered list of attack groups. Each group contains one or more pitch labels.

The pure operations are `together : List Text → Text` and `quarter : Text → List (List Text) → Text`. The intended domain excludes empty groups. The current example uses lists and a supplied index label, so it does not enforce nonemptiness at the type level. The caller must preserve all positive-velocity note-ons when grouping by tick. Equal ticks in separate tracks belong to the same group. The index is one plus the integer quotient of tick by resolution.

Reading files, checking digests, printing the example and writing Android XML require IO. The generator checks the catalogue and all inputs before writing pages. Invalid hashes, malformed track boundaries and discrepancies in register, count, track count or resolution stop the build.

## Host check

The Idriç frontend was at `740bbf2b1d9e811fd00c719c3473eede17ceea3b`. Directly launching the compiler image failed because its shebang named a different host’s Chez path. Invoking Chez explicitly worked. With the checkout in `$frontend` and its bootstrap environment active, the commands were

```sh
"$frontend/_/.tools/bin/scheme" --program "$frontend/_/build/exec/idris2_app/idris2.so" --cg chez -o score-notes ScoreNotes.idric
cp "$frontend/_/build/exec/idris2_app/libidris2_support.so" build/exec/score-notes_app/
build/exec/score-notes
```

The synthetic input printed `1  C4+E4 · G4 · D5+D5`. This checks register labels supplied to the grammar, the two separators and doubled notes. The APK build does not need this example.

## Build-time fallback

The checked frontend libraries and examples had buffer support but no ready SMF reader or SHA-256 helper. Reimplementing both would duplicate existing score inspection work. The host-only `reader/score_notes.py` adapts the SMF track walk from Leipzig’s `inspect_smf.py` (SHA-256 `5a372405d120d97443aed69318ff1346a5b31dfdf0fe08d21cf8b8b89890befb`). It uses the Python standard library for digests, TSV and XML. No parser, Python runtime or synthesizer goes on the device.

Inputs are `bach.tsv` and the 109 MIDI files it names at Leipzig revision `dd7e87974f4c8b4f49b0d04eee57dbd2eddfb6d1`. The catalogue pins the source editions, file hashes and index order. Its own SHA-256 is `0abec9d319829024f93091379961843ed0320851d0851c972a59f4f57dcf2ed6`. Check the editions and library index before revising this pin.

Run the following from `reader/` and pass the generated Android resource directory as the first argument. The default catalogue is `../bach.tsv`. To stage against a different checkout use `--catalogue /absolute/path/to/bach.tsv`.

```sh
python3 score_notes.py /absolute/path/to/res
python3 -m unittest -v test_score_notes
```

Five tests passed. The XML round trip compared all 106,215 note starts in 59,733 distinct onset groups across 109 layouts. Synthetic tests cover running status, missing quarters, doubled notes on one tick, malformed tracks, bad hashes and inconsistent counts. The views use one TextView per sixteen populated quarters, at most 56 TextViews including labels on any page. A zero-width break after each plus sign lets long simultaneous groups wrap. Layout generation and XML tests alone cannot establish device rendering.

## Next Idriç work

The first missing library operation is a checked decoder of SMF 0/1 tracks into absolute ticks and pitches. A small library function over existing byte buffers can return an explicit parse error or a PPQN value and the ordered events. The first acceptance case is the two-track fixture in `test_tracks_and_clock`. A complete replacement must also verify the input digests and reproduce every onset group in `test_all_pages`.
