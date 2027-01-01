# Leipzig for Android · Rhythm

Open **BWV 784, bar 25**. Look at the two 1s under beat 3.
Start both As together. Hold A₂ through the end of the bar. Above it
play A₄ E₄ C₄ E₄ in sixteenths, then hold A₃ for one quarter.

**109 pieces** opens the collection. **Next** and **Prev** turn pages
within the piece. **Back** returns to where you opened it. The first
page of a long piece has a bar index below the music. Tap any strip
to see notes, rests, track, channel and exact tick intervals. Tap again
to hide them.

## Reading a strip

| Mark | Meaning |
| --- | --- |
| Numbers across the top | Quarter notes counted from the start of the MIDI bar. In 6/8 these count quarters, even though the musical pulse may be a dotted quarter. |
| Large and small digits in the row | Scale degrees. Larger digits mean longer key holds. On the same clock four sixteenth-note steps occupy one quarter. |
| Small number below a degree | Octave. Middle C is C4. A slight rise or fall helps trace pitch within a row. |
| Sharp or flat above a degree | Change only this note by one semitone. |
| Aligned digits | Strike together, even across parts. |
| Solid stroke with a short upright at the left | Strike here and hold until the stroke ends. A break before the next stroke separates repeated attacks. |
| Hook on the right or left edge | Continue into or from the adjacent strip. Do not strike the note again. |
| Dots | Silence in that part. A dot below the line marks a gap too short to fit at the displayed scale. |
| Number at the left | One track and MIDI channel. A part can have several simultaneous lines. |

Every digit uses `#333`. Octaves, clock numbers and holds use `#666`.
Hue is available for a future harmony layer. The page names the fixed
reference for degree 1. It comes from the catalogue title, otherwise
the first key signature. Minor uses the natural minor scale. MIDI does
not settle enharmonic spelling, local modulation, hand or fingering.
The details use sharp keyboard names and one-based track and channel
numbers. Ticks are absolute. Parentheses give the duration in ticks.

## Passages to compare

| Passage | What to check |
| --- | --- |
| BWV 779, bars 1–2 | The upper part waits an eighth. The second part rests for a full bar and an eighth before answering below. |
| BWV 846, bar 1 | Hold C4 and then E4. G4 C5 E5 plays twice above them. Restart on beat 3. |
| BWV 846, bar 35 | Five simultaneous notes end together. |
| BWV 849 Prelude, bars 1–2 | Keep C♯3 down for twelve quarters. The A4 struck at tick 1920 ends at tick 2446, between grid marks. |

**Practice** keeps the 0.5 pitch display for the 25 bars of BWV 784 and 35
bars of BWV 846. It has letters, digits, tempo, looping and count-in.
**846 chords** opens the hand-marked guide. Here wider gaps separate
groups. The eight notes in bar 1 are equally spaced sixteenths. Play
C₄ E₄ G₄ C₅ E₅, then G₄ C₅ E₅. Repeat that eight-note sequence.
The player uses Bach-Gesellschaft III (1853) via Mutopia 59 and Kroll,
Bach-Gesellschaft XIV (1866). The catalogue is silent.
[Leipzig Harmony](harmony.md) remains a separate analysis build.

## How the score reaches the phone

1. [score_events.py](score_events.py) pairs each positive-velocity
   note-on with a note-off or zero-velocity note-on by track, channel
   and pitch. For overlapping unisons MIDI gives no individual note ID,
   so the first release ends the oldest pending note. Key intervals
   include the start tick and exclude the release tick. No pedal extension
   is inferred. The 109 inputs contain no sustain-pedal messages.
2. [score_notes.py](score_notes.py) checks file size, catalogue and MIDI
   hashes, pitch range and both edge lists independently. Its original
   quarter projection remains a regression fixture. The APK uses
   `checked_events` and retains all 106,215 starts and releases at
   59,733 distinct file-local attack times.
3. [rhythm.py](rhythm.py) cuts at MIDI meter changes and divides long
   or fast bars into shorter strips. Pickups can offset printed bar
   numbers. One linear map sets every part’s x coordinates in a strip.
   Magnification can change between bars. Before rounding for display,
   all endpoints are integer ticks. Each onset has one digit. Carries
   retain their order across breaks. Rests complement the union of key
   intervals in a part, including opening and closing silence.
4. [digits.py](digits.py) sends original Bézier centerlines for digits
   and accidentals to the host framebuffer. It caches 85 glyph masks
   at their display sizes. [strip.py](strip.py) places them with nine
   duration sizes, a bounded vertical offset of 2.5 pixels per semitone
   and a separate line for each overlapping key. [rhythm_pages.py](rhythm_pages.py)
   packs equal gray planes once using lossless WebP. One page loads at
   most eight strips and 2.4 million source pixels. The 768-pixel-wide
   strips scale with the screen and remain fixed when Android font
   size changes.
5. [Leipzig.idric](../examples/autogenerated/rhythm/Leipzig.idric)
   compiles directly to DEX. Android ImageViews display the host-rendered
   strips. Page turns replace the current content. Only the two-piece
   practice player uses a local WebView with Web Audio. The separate
   [Prelude summary](contour.py) uses the continuous 5×7 instrument
   font through [contour.c](contour.c). No permissions,
   network requests or native libraries are needed.

## Build the test APK

Use these host inputs, Python 3.10+ with Pillow and lossless WebP support,
and Node.js 18+ for the retained practice player. The font license is in
[font.css](practice/font.css).

| Input | Revision or path |
| --- | --- |
| Frontend | [isomorphisms/Idric](https://github.com/isomorphisms/Idric/tree/740bbf2b1d9e811fd00c719c3473eede17ceea3b) with Chez and the matching base libraries |
| DEX compiler | [isomorphisms/android-NDK](https://github.com/isomorphisms/android-NDK/tree/1f9c30aeb7cc719075ed470b6135c4cc8ce194ca/dex/idric) under `dex/idric/build/exec/idric-dex` |
| Independent reader | [isomorphisms/dex-reader-ndk](https://github.com/isomorphisms/dex-reader-ndk/tree/d14bcfd53afc620ad00bfdc98710bd7dd51cffde) executable `read-dex` |
| Packager | [build-direct-dex-activity.grease](https://github.com/isomorphisms/android-NDK/blob/1f9c30aeb7cc719075ed470b6135c4cc8ce194ca/apk/build-direct-dex-activity.grease) |
| Test signer | [Wegert public test keystore](https://github.com/isomorphismes/wegert/blob/89dcfb840cec1a66ee04c7f7404954cbd6c09839/_/build/app/wegert-debug.keystore) |
| Android SDK | Platform 34 and Build Tools 35.0.0, with keytool, zip, rg and sha256sum on PATH |
| Framebuffer | [isomorphisms/rough.framebuffer](https://github.com/isomorphisms/rough.framebuffer/tree/02b85394d94ba7bf70198f502cae9421a89b0368) with its pinned ICK and Ike preview target, executable `subpixel/build/ick/path-render` |
| Prelude font | [rough.framebuffer with the instrument font](https://github.com/isomorphisms/rough.framebuffer/tree/83ea1bf4989a8857b9d70c9ae238aa9e0932bf0e) |
| Host build | x86-64 Linux, [ICK](https://github.com/dilapidated-shed/ick/tree/c61e448251744a2f40ad743ebef1a027bdcd2f9d) host compiler, [Ike](https://github.com/dilapidated-shed/ike/tree/a92fe68bf8aad8dfcfe9f7a7abd84e07290f7fe0) with Grease recipes, `/usr/bin/cc` to link objects and ImageMagick `convert` to encode lossless PNG |

Use a separate checkout for the Prelude font and keep `src` and `subpixel`
clean there. The two framebuffer revisions supply the path renderer and
the shared instrument font respectively.

Set `CHEZ`, `IDRIS2_PREFIX` and `IDRIS2_PACKAGE_PATH` for the matching
frontend. Point `IDRIS2_PATH` to the backend’s `build/ttc`. Supply
absolute paths and an unused output directory.

```grease
"$grease" "$repo/reader/build.grease" "$grease" "$compiler" "$inspector" \
  "$producer" "$sdk" "$test_keystore" "$repo" "$output" "$path_render" \
  "$rough_font" "$ick_cc" "$ike"
```

The build writes `Leipzig.apk`, package `org.isomorphisms.leipzig.rhythm`,
version 0.6 (6), minimum API 23 and target 34. It uses the public
development certificate. Leipzig Rhythm installs alongside Leipzig 0.5
and Leipzig Harmony. Use only for testing.

The build runs the host tests and reads the linked resources back
from the signed APK. It checks every displayed interval, the decoded
gray bytes, references and navigation targets. It also reconstructs
key events from the verified details, compares both edges with the
raw file and writes one row per piece to `intervals.tsv`. The DEX harness uses
stand-ins for Android calls. To check the separate practice player,
run `node "$repo/reader/practice/test.cjs" "$chromium" "$output/package/evidence/received-payload/assets_practice.html"`
with Playwright and Chromium on the host. Neither check establishes
Android installation, actual screen legibility or touch response.
