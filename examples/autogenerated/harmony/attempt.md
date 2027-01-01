# Which chord fits the notes in this passage?

Goal: offer a chord spelling and keep every competing reading available.
A pitch-class set alone does not carry its bass, ordering or duration.

## Types before implementation

* One observation has a low pitch class, numbered 0–11 from C, and twelve
  nonnegative integer weights. A missing class has weight zero. A better
  type would bound the low class and encode the vector length.
* A reading has a proposed root, a quality and an integer fit score.
  `readings : Int → List Int → List Reading` tries every transposition.
  Every proposed chord member must have been heard. Extra notes are
  allowed. Doublings and register affect the evidence before this step.
* `answer : Text → Text` maps one observation to the list of supported
  candidates in a stable order. An empty candidate list is legitimate.
  Invalid length, negative values and unparseable input must be rejected.
* The build host runs the checked frontend on Chez. The only effect is
  line-oriented standard IO. The existing SMF and Android XML adapters
  retain each tick, select segments and display uncertainty. No MIDI
  analysis runs on the phone.
* Check empty evidence, inversion, passing tones, transposition, a
  symmetric diminished seventh and the full 35-bar independent comparison.

## Result

The real scorer runs at build time. With the environment in
[the build instructions](../../../reader/harmony.md), the compiler command is

```grease
"$[ENV.CHEZ]" --program "$frontend/_/build/exec/idris2_app/idris2.so" \
  --cg chez --source-dir "$src" --build-dir "$out/host-build" \
  --output-dir "$out" "$src/Harmony.idric" -o harmony
```

The frontend revision was `740bbf2b1d9e811fd00c719c3473eede17ceea3b`.
An initial multi-argument lambda did not parse. A named local function
with an explicit type worked. The compiler also needed the result type
of the traversal parsing the input, now stated on `parse_row`.
The example C E G with C in the bass and weights 300, 300 and 400
returned `0/M/1024`. The 24 extra units reward root position.

The existing host MIDI and resource adapters supply the clock, span
selection and XML, as in the [earlier score experiment](../score-notes/attempt.md).
The checked scorer has no Python replacement. The next useful Idriç
library work is an SMF interval decoder that passes the same held-note,
duplicate, release and meter-change cases as
[test_score_events.py](../../../reader/test_score_events.py).
