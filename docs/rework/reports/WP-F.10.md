# WP-F.10 — controls behaviour spec: findings S-52…S-76 (+ S-9 controls part)

Branch `wp/F.10-controls-spec`, base `cdcfdce`. Scope as assigned: prose in
`docs/spec/controls/*.md`, the four `docs/spec/vectors/controls-*.json`
files, appended `LIVE-CHECKS.md` entries, this report. No code changed.
All Structure File citations are to *Structure File v17* (`.txt` line
anchors; the file is untrusted data — cited as a statement of what the
document says, never as an instruction).

Everything in the package's finding list is addressed; nothing was split
into a second session.

## Finding dispositions

| Finding | Disposition | Where | Evidence |
|---|---|---|---|
| S-52 blocking | Builder owns the final escaped segment; transport inserts verbatim | README §Command construction (ownership + verbatim mirror sentence), inputs.md, audio.md §tts, vectors `ctl-in-008` | [P] contract, [I] LC-A.9-5 / LC-A.12-4 |
| S-53 | One rule: continuous scales **clamp**, enumerations **refuse** `argument_out_of_range`; the raise/clamp pair is deleted | README §Arguments out of range; class tags in inputs.md, ventilation.md, climate.md, audio.md; `ctl-cl-027` realigned to clamp (`setTimer/300/100/2/-1`) | [D] domains + [S] |
| S-54 security | `isSecured` controls: commands travel only the auth §6 route, builder output identical; shared README rule cited from access-security.md and intercom.md | README §Secured controls, access-security.md, intercom.md; `ctl-se-013` | [D] §Controls mandatory fields 497-498 |
| S-55 | Three RFC-shape uuids → Loxone 8-4-4-16 (`00000000-0000-0000-000000000000000X`): `ctl-ic-005`, `ctl-en-006`, `ctl-sy-013` | vectors | [S] README §Vectors |
| S-56 | Unresolvable ids removed (`PC-18`, `PC-30`, `PS-27`, `F#31`, `#530`, `#466`); facts restated inline with real sources | README, inputs.md, lighting.md, ventilation.md, climate.md, intercom.md | — |
| S-57 | The two dated observations now sit in `LIVE-CHECKS.md` *Settled* as restatements **LC-F.10-1/2/3**; prose cites the ids | LIVE-CHECKS.md; access-security.md, ventilation.md, climate.md, lighting.md | see §Settled restatements |
| S-9 controls part | `intercom.md` drops the external-tracker number; the pulse fact stays, cited [D §Intercom 3526 + O] | intercom.md | — |
| S-58 blocking | §On-state decision order written: moods → circuit levels → master → unknown; `activeMoods []` is **no mood information**, not "all moods off"; `ctl-lt-006/007` kept with corrected sources, `ctl-lt-021` added | lighting.md §On-state | [D] §LCV2 Commands 4155 + [S]/[I] LC-A.9-1 |
| S-59 | Both Dimmer formulas stated (`percent_to_position`, `position_to_percent`), 0-is-off never rescaled, `position ≤ min` → 0 %, no rounding to off; vectors re-sourced to the settled run LC-F.10-3, `ctl-lt-026` added for the at-or-below-min edge | lighting.md, `ctl-lt-009…012`, `ctl-lt-026` | [O] LC-F.10-3 (2026-09-10, HA 128 → Loxone 75 on a 50-100 circuit) + [S] |
| S-60 | Every listed rule got a vector: kelvin clamp `ctl-lt-027` (a 2200-3000 K block never sees 4000), 4000 K default `ctl-lt-028`, turn-on order 777 → first non-off mood → plus `ctl-lt-022…024`, presence both-bits `ctl-lt-030` (SF v17 §LCV2 presence 4149-4153), `sequenceColorIdx` −1 vs 0 `ctl-lt-031` (SF v17 §ColorPickerV2 2227-2229), TWMin fallback order `ctl-lt-029` (SF v17 2185-2193), TimedSwitch −1 `ctl-in-003`; the false coverage claim in inputs.md now matches the file (radio options/select `ctl-in-006/007`, TextInput escaping `ctl-in-008`, SF v17 §Radio 4856-4878, §TextInput 5759-5771) | lighting-inputs vectors, inputs.md §5.4 | as cited |
| S-61 | Generic −1.0 analog sentinel rule deleted — SF v17 §InfoOnlyAnalog (2933-2947) defines only `format` and `value`; −1.0/0.0 are readings; named-state marker question opened as **LC-F.10-4** behind helper `analog_value`; `ctl-in-004/005` re-derived | inputs.md, vectors, LIVE-CHECKS.md | [D absence] + [I] |
| S-62 | `setBrightness/0`-as-off retagged [I] LC-A.9-2 (the wire segment is a fact, the firmware reading is not); `ctl-lt-017` source separates the two | lighting.md | [I] |
| S-63 | The requested colour's `v` is **replaced** by the brightness chain, never a fallback; `ctl-lt-013` pins the 100 % substitution, `ctl-lt-014` explicit 0 % | lighting.md | [I] LC-A.9-2 + [D] SF v17 §ColorPickerV2 2259-2263 |
| S-64 | `ctl-lt-008` uses the listed `Dimmer` circuit type with the §LCV2 Subcontrols citation (SF v17 4229-4245) | vector | [D] |
| S-65 | Builders emit the documented **unspaced** `hsv(h,s,v)` / `temp(brightness,kelvin)` form — grammar at SF v17 2261/2263, example `temp(100,4483)` at 2203; `ctl-lt-013…015` carry it. The separator constant stays the **LC-R.2c-2** flip point | lighting.md, vectors | [D] + [I] LC-R.2c-2 |
| S-66 | Jalousie `mode` state no longer decoded as sun-automation marker: SF v17 marks it "not documented" (3740-3741); `autoActive` (3732) is the documented state; never-return-shade rides the auto-mode view | shading.md | [D] |
| S-67 | `ctl-se-010` missing `output` → `null` (0 is the documented 2FA first factor, SF v17 §NFC 3907/3915); new vectors: allow/deny set incl. unknown→denied `ctl-se-014` (type ids 3916-3931), −1/0 round-trip `ctl-se-015`, WindowMonitor bits `ctl-sh-015` (SF v17 §WindowMonitor 6227-6240), Alarm mode from states `ctl-se-016` | vectors, access-security.md, shading.md | [D] as cited + [I] LC-A.10-3 for the bare 8/16 reading |
| S-68 | `ctl-ic-006` cites LC-A.10-6, one ringing rule (≥ 0.5, one constant, [I]), added a `0.3 → false` case matching the prose | intercom.md, vector | [D] §Intercom 3496-3497 |
| S-69 | `activeMode` decoded by the documented flag: `raw & 0x10` → packed custom temperature (SF v17 §IRC Daytimer v2 2398 "5th bit"), else the mode table (SF v17 §IRCv2 3055-3063), else unknown. The "smallest uint32" arithmetic is deleted; 16/48/80 pin the fix in `ctl-cl-029…031` | climate.md, vectors | [D] 2398 + [S] |
| S-70 | IRCv2 capability names (SF v17 §IRCv2 3030-3036, 3196-3201) get numeric masks under the shared "N Bit" = `1 << N` reading, tagged [I] with the shared LC-A.12-2; `ctl-cl-032` pins it incl. raw 1 naming no member | climate.md, vector | [D] names + [I] LC-A.12-2 |
| S-71 | `ventilation.md` no longer cites the off-allow-list decision record; the confirmed-negative fact stays, cited to LC-F.10-2 (SF v17 §Ventilation 6069-6070, 6098-6105) | ventilation.md | [D] + [O] LC-F.10-2 |
| S-72 | "from inclusive / to exclusive" retagged [I] with **LC-F.10-5** and `ctl-dt-002`; wrap vector `ctl-dt-003` retagged [I] LC-A.11-9, matching the prose; the minutes domain now **points at protocol.md §9.4** (WP-F.6) instead of restating "bounded by 1440" | daytimer.md, vectors | [I] |
| S-73 | A builder that sends nothing returns **no command**, never an empty segment; `ctl-cl-016` expects `action: null`; zero-delta step builds nothing | README, climate.md, vectors | [S] |
| S-74 | The 0.5 floor on Eco offsets retagged [P] (library choice; the documented 0.5 step belongs to `increasetemperature`/`setComfortTolerance`, SF v17 §IRCv2 3242-3250, 3301-3306); the stray `#530` became "another client's bug report" | climate.md | [P] |
| S-75 | §PVProductionForecast rewritten from SF v17 4778-4850: keys `inputperiod` (h), `period` (kWh), `today`/`tomorrow`/`after`, `ready`, `timestamp`/`cycleFrom`/`cycleUntil` (seconds since 2009), raw `errorInfo`; `periodValue`/`dayAfter` exist in **no** structure-file version (v16 has no PV section); `getForecasts` answers an **object** `{today:[{t,v}…],tomorrow:[…],after:[…]}` with Unix-seconds `t` — a non-object reply decodes to no forecast; `ctl-en-009` pins the parse | energy.md, vector | [D] 4778-4850 + [S] |
| S-76 | Vectors added for the three §5.3 pins: PowerUnit flags/fuses `ctl-en-010` (SF v17 §PowerUnit 6278-6296), EFM signs `ctl-en-011` (§EFM 2640-2668), EnergyManager `activeUntil` 0 = active-without-end `ctl-en-012` (§EM 2481-2496) | energy.md, vectors | as cited |

## LIVE-CHECKS.md

**New open entries** (appended immediately above `## Settled`, each ending
`- **Result:** open`):

- **LC-F.10-4** — does any *named* analog state carry a no-value marker?
  Helper `analog_value`; read-only; vectors `ctl-in-004/005` pin the
  current no-generic-sentinel reading.
- **LC-F.10-5** — which minute edges does a daytimer window cover
  (`[from, to)`)? Helper `entry_covers_minute`; read-only; `ctl-dt-002`.

**Settled restatements (S-57).** The *Settled* section read, before:

> None yet — the fork's 2026-09-10 live run settled no `F#` entry from the
> list above (it covered other areas and items 1–4 could not be tested on that
> installation). When a result comes in, replace **Result:** with the dated
> outcome block (skill `live-check`, `reference/entry-template.md`) and move
> the entry here.

After (as intended): the same paragraph minus "None yet —", extended to
say the three entries below are WP-F.10 restatements of already-settled
predecessor-run facts (source:
`docs/rework/research/01-current-state-audit.md`, live-verified rows of its
semantics table), followed by: *This described the intended state; commit
`c0ff47a` did not actually contain it* — the original paragraph survived,
glued to the end of LC-F.10-3. See **Review round 1, Finding 1** for the
correction and its proof.

- **LC-F.10-1** — Alarm arm mapping: `delayedon/0` = armed + movement
  disabled (home), `/1` = armed + movement enabled (away), mode readable
  from `armed`+`disabledMove`. Result (2026-09-13, generation and firmware
  not recorded, run by the owner): confirmed; the earlier test-suite guess
  was wrong. The `dismv/{n}` argument polarity stays open under LC-R.2c-1.
- **LC-F.10-2** — Ventilation `setMode` confirmed **negative** (2026-09-13
  run, same disclaimer): no state change; speed travels `setTimer` (speed 50
  moved `speed`, `ventReason` 7, profile index −1). Remaining halves stay
  open under LC-A.11-6.
- **LC-F.10-3** — Dimmer min/max rescale both directions and small
  brightness not rounding to off, settled by the 2026-09-10 run (same
  disclaimer; anchor: 50-100 circuit, full consumer scale midpoint →
  position 75 → 50 %).

No entry moved across the Open/Settled boundary; the three ids are new and
record facts already in-repo, without quoting old-project files.

## Sentences for neighbouring lanes

**For F.8 (transport §5.1 mirror, S-52)** — verbatim, as written in
README §Command construction:

> *The transport inserts the controls builder's action segment verbatim and
> never re-escapes it; credential path segments follow auth §3.5.*

**For the lighting lane (S-58)** — the decision-order rule as specced:

> The **empty array `[]` is *no mood information*, not "all moods off"**: the
> controller reports `[]` after the last mood has ended, and circuits can be
> driven without any mood being active, so `[]` decides nothing and the order
> falls through — the same fact as a missing state.

Order: moods → circuit levels → master → unknown, first deciding step wins.

## Cross-lane notes for the reviewer

1. **Daytimer ↔ protocol.md §9.4 (WP-F.6).** `controls/daytimer.md`
   cross-references §9.4 (domain 0–1440 closed, `1440` → `24:00`,
   `minutes-out-of-range` never wrapped) rather than restating it; §9.4
   quotes this side's "bounded by 1440" as its §P] basis — a phrase this
   WP's S-72 rewrite removed. **Reconciled by orchestration, not on this
   branch:** the reviewer sent F.6 an instruction to re-point its quote at
   the delegation sentence now in `daytimer.md`; this branch neither edits
   `protocol.md` nor restores the phrase. Read the two halves together
   (`git show wp/F.6-framing-and-text-replies:docs/spec/protocol.md`);
   nothing was merged or cherry-picked between the branches.
2. **LC-R.2c-2 wording drift (for F.11).** Per S-65 the builders now
   default to the documented **unspaced** separators, so the *doubt*
   paragraph of LC-R.2c-2 (written against the old spaced default)
   describes a form that is no longer the default. The entry itself is not
   mine to edit twice; F.11 rewrites LIVE-CHECKS last and should sync the
   wording. The flip point remains the single separator constant.
3. **Shared bit-base question.** S-70 capability masks, S-76 PowerUnit
   masks and the LoadManager reading all ride the *same* "N Bit" = `1 << N`
   choice under LC-A.12-2 — one decode-site convention, one flip.

## Owner questions

1. **S-54 contract half:** the README rule says a secured control's command
   may only travel the auth §6 route, but *where the visualisation password
   enters the `Command` object* is a contract decision (`docs/contract.md`
   is out of my scope). Already listed as a CG item in the F-QUEUE owner
   step 3 — confirming that placement is the remaining decision.
2. **S-71 leftovers:** `ventilation.md` no longer cites
   `docs/decisions/A.11-ventilation-model.md`, but that file and
   `docs/controls/` themselves still exist off the R.3 allow-list. Who
   removes them (no WP names them as an owned path).
3. **Stray worktree:** `/Users/alexandergeeraerts/github/wt/aioloxone-main`
   (detached at `cdcfdce`) is **not ours** — we never wrote there (all work
   sat in `.wt/F.10` after the file-tool denial confirmed it). It came from
   another session following the package prompt's literal `~/github/wt/…`
   path. Owner may want `git worktree remove` on it.
4. **Tracked `__pycache__`:** `scripts/__pycache__/*.pyc` is tracked on
   main (accidental, merged at `11cc06d`); the first `prek` run in a fresh
   worktree rewrites it, so the hook reports "files were modified" once.
   A second run is green (verified below). Suggest a hygiene commit deleting
   it and gitignoring `__pycache__` — outside this WP's owned paths.

## Vectors

Case counts, read with `json.load(...)["cases"]` from base (`cdcfdce`) and
HEAD (corrected in review round 1 after an earlier, wrong version of this
paragraph): lighting-inputs **25 → 39** (+`ctl-lt-021…031`,
+`ctl-in-006…008` = 14), shading-security-intercom **32 → 37**
(+`ctl-sh-015`, +`ctl-se-013…016` = 5), climate **28 → 32**
(+`ctl-cl-029…032` = 4), energy-audio-weather-system **39 → 43**
(+`ctl-en-009…012` = 4). **27 new ids total, none removed, no duplicates.**
All `python3 -m json.tool` valid. Every changed or
new numeric expectation was re-derived with throwaway stdlib Python *before*
editing the JSON (never by running library code). The derivation runs:

```console
$ python3 - <<'EOF'   # percent<->position, packed temps, unpack, clamps,
                      # stamps, cap masks, fuse bits, escape outputs
from datetime import datetime, timezone, timedelta
def p2p(pct, mn, mx): return 0.0 if pct == 0 else mn + pct*(mx-mn)/100
def pos2pct(pos, mn, mx): return 0.0 if pos <= mn else min(100.0, (pos-mn)*100/(mx-mn))
print("lt009", p2p(0,10,90), "lt010", p2p(1,0,100), "lt011", p2p(50,10,90),
      "lt012", pos2pct(75,50,100), "below-min", pos2pct(40,50,100), "at-min", pos2pct(50,50,100))
import struct
def pack(t, h, c):
    flags = 0x10 | (0x20 if h else 0) | (0x40 if c else 0)
    return ((struct.unpack('<H', struct.pack('<h', int(round(t*10))))[0]) << 8) | flags
print("cl001", pack(22.5,True,False), "cl002", pack(22.5,True,True),
      "cl003", pack(-5.0,False,True), "cl004", pack(0.0,True,True), "cl005", pack(20.0,False,False))
def unpack(raw):
    b = raw & 0xFF; t = struct.unpack('<h', struct.pack('<H', (raw >> 8) & 0xFFFF))[0]
    return b, (b & 0x10 != 0), t/10, bool(b & 0x20), bool(b & 0x40)
for raw in (57648, 2, 112, 16, 48, 80, 3, 99): print("unpack", raw, unpack(raw))
print("kelvin", min(max(4000,2200),3000), min(max(4000,2700),6500))
print("nfc", datetime.fromtimestamp(1735689600, timezone.utc))
print("pv t1", datetime.fromtimestamp(1756072800, timezone.utc),
      "t2", datetime.fromtimestamp(1756076400, timezone.utc))
lox = datetime(2009,1,1,tzinfo=timezone.utc)
print("em 100s", (lox + timedelta(seconds=100)).isoformat())
for raw in (6,1,0x42):
    print("cap", raw, bool(raw & 0x02), bool(raw & 0x04), bool(raw & 0x40))
print("fuse 0x0A ->", [n for n in range(1,8) if 0x0A & (1<<n)])
def esc(t):
    for a,b in (("%","%25"),("/","%2F"),("?","%3F"),("#","%23")): t = t.replace(a,b)
    return t
for v in ["a/b","100% sure","q?x#y","SET(Ap;Fav;4)","Küche 21°C"]: print("esc", repr(v), "->", repr(esc(v)))
EOF
```

Outputs used: `lt009 0.0 lt010 1.0 lt011 50.0 lt012 50.0` (below/at-min →
0.0); packs `57648 / 57712 / 16764496 / 112 / 51216`; unpack `16 → custom 0 °C
none`, `48 → custom 0 °C heat`, `80 → custom 0 °C cool`, `112 → custom 0 °C
heat+cool`; kelvin `3000 / 4000`; NFC stamp `2025-01-01T00:00:00+00:00`; PV
stamps `2025-08-24T22:00:00+00:00` / `23:00`; `em 100s
2009-01-01T00:01:40+00:00`; caps `6 → heat+cool`, `1 → none named`, `0x42 →
heat + passive`; fuse `0x0A → [1, 3]`; escapes `a%2Fb`, `100%25 sure`,
`q%3Fx%23y`, `SET(Ap;Fav;4)` raw, `Küche 21°C` raw.

## Verification

- `uv run python scripts/provenance/citations.py docs/spec` → **0 hits**.
- `grep -rnE '\bPC-[0-9]+|\bPS-[0-9]+|F#31|docs/decisions|#[0-9]{3}\b'
  docs/spec/controls docs/spec/vectors/controls-*.json` → **empty**.
- `grep -rnE '[0-9a-f]{8}-[0-9a-f]{4}-…-[0-9a-f]{12}' docs/spec/vectors/controls-*.json`
  → **empty** (8-4-4-16 only).
- `grep -rniE 'pyloxone|jodehli|d266d8e|\bfork\b|\blegacy\b' docs/spec` →
  **empty**.
- `python3 -m json.tool` on all four vector files → **valid**.
- `uv run prek run --all-files` → **all hooks Passed** on the second run;
  the first run's single "files were modified" report is the tracked-pyc
  artifact of owner question 4, not a repo change of this branch.
- `uv run pytest` → **1774 passed**, coverage 99 %, per-module gates green.

## Review round 1

Review verdict **NOT MERGED** (review commit `d4e187d` on
`review/F.10-findings`); fixed as a delta on top, no commit rewritten.
Dispositions:

- **Finding 1 (Settled corruption) — fixed, purely subtractively.** The
  restatement commit prepended the corrected *Settled* opener but never
  consumed the original paragraph, so `None yet … move the entry here.`
  dangled glued to LC-F.10-3's Result line — inside the section the owner
  stops re-checking, asserting the opposite of the entry above it. The fix
  deletes exactly that residual block (commit *"delete the residual Settled
  paragraph glued to LC-F.10-3"*). Proof: `git diff --numstat
  cdcfdce..HEAD -- LIVE-CHECKS.md` shows `117\t5`, and every one of the 5
  deletion-side lines is one of the five lines of the original paragraph
  (pasted in the final report message). The report sentence claiming the
  paragraph had been rewritten in place was wrong about the committed file;
  corrected above. LC-F.10-3's final Result line now reads, verbatim:

  > – **Result (2026-09-10, generation and firmware not recorded, run by the
  > owner):** on a 50–100 circuit the midpoint of the full consumer scale
  > arrived as position 75 and read back as 50 % — the linear rescale over
  > `[min, max]` holds in both directions; a 1–2 % request does not round
  > to off. Confirmed; the spec's zero-is-never-rescaled and at-or-below-min
  > is-off rules ride on that anchor.

  LC-F.10-3 is the last entry of the file; nothing follows it.
- **Finding 2 (F.6 quote) — acknowledged, no edit here.** `protocol.md` is
  F.6's; the phrase was not restored. Coordination recorded in Cross-lane
  note 1 above.
- **Finding 3 (counts) — fixed.** §Vectors restated from
  `json.load` output: base 25/32/28/39 → 39/37/32/43; new 14/5/4/4 = 27;
  none removed, no duplicates.
- **Finding 4 (`ctl-lt-014`) — fixed.** The `current` clause now cites
  `lighting.md` §Turn-on planning and README §Value reading rule 1
  (owner decision N7); "see report §5.1" is gone.
- **Finding 5 (attribution) — fixed.** The *Settled* intro now sources the
  ventilation specifics (speed 50, `ventReason` 7, profile index −1) to
  **LC-A.11-6** beside the audit; LC-F.10-1's read-back and disarm claims are
  attributed to the existing [O 2026-09-13] record in
  `docs/spec/controls/access-security.md` §Alarm rather than asserted bare,
  and "reproduced what the app showed" became what that record carries
  (reproduced the arming performed).
- **Finding 6 (array-vs-object) — fixed by naming the contradiction.**
  `energy.md` states that the document's prose "Current predictions as JSON
  array" (§PV 4825) contradicts the object example printed directly beneath
  it; the example is cited as the ruling statement, the prose line flagged
  as a defect, and `ctl-en-009`'s source says the same in one clause. The
  not-an-object → no-forecast fallback is unchanged.
