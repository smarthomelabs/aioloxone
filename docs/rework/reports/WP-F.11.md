# WP-F.11 report — `LIVE-CHECKS.md` clean-room rewrite (S-77), F#21 correction

| | |
|---|---|
| Branch | `wp/F.11-live-checks-clean-room`, branched off `main` `2c666d2`, rebased onto `main` `20fe4c5` (WP-F.4 merged while this package ran; the merge touches skills and agent files only, no `LIVE-CHECKS.md` and no `docs/spec/` — the rebase was clean); round 1 merges `main` `a85e084` (WP-F.7, WP-F.2, WP-F.3) — see *Review round 1* at the end |
| Kind | spec team — prose only (`LIVE-CHECKS.md`) + this report |
| Finding | S-77 (major, clean room), `docs/rework/reports/REVIEW-2026-11-02-lib-spec.md` |
| Files touched | `LIVE-CHECKS.md` (in place), this report — nothing else |
| Mandate | WP-R §3 spec-team row ("`LIVE-CHECKS` entries: results are facts; the spec team rewrites any entry that quotes code"), `RUN-R.3.md` (implementers read this file) |

## Why

`RUN-R.3.md` lets every implementer read `LIVE-CHECKS.md`. 66 lines carried an
earlier implementation's module paths, `file:line` positions, private handler
names, internal note numbers and "the earlier project did X" sentences. Read
next to a spec, those lines smuggle the derivation past the clean room — the
implementer would be rebuilding what they read here, not what the spec says.
Every one of them is now a behaviour statement with its evidence tag, pointing
at the specification section and design helper that own the rule.

Nothing was added, removed, renumbered or re-decided: 71 entry headings,
71 ids and 69 `**Result:**` blocks, byte-compared old vs new — ids identical
as a list, **0 Result blocks changed**.

## Gate numbers (before → after)

| Check (package Verification block) | before (`main`) | after (this branch) |
|---|---|---|
| `awk '/^### /{h=$0} /legacy\/\|_api\/\|[Ff]ork/{print h}' \| sort -u` | 39 lines (38 distinct entry headings + 1 preamble line) | **0 lines** |
| `grep -cE '\.py:[0-9]+\|legacy/\|_api/\|[Ff]ork'` | 66 | **0** |
| `RUN-R.2a.md` gate grep (`pyloxone\|jodehli\|d266d8e\|\bfork\b\|\blegacy\b`) on `LIVE-CHECKS.md` | 71 | **0** |
| `grep -c 'docs/spec/'` (Helper/doubt lines pointing at a spec section) | 28 | 78 |

Extra sweep, beyond the package's greps, for old-project tracking codes the
patterns do not see (`API-<n>`, `PS-<n>`, `PC-<n>`, `CORE-<n>`, `WP-<n>.<n>`,
`#<nnn>`, "the old project/client/library", "vendored"): 0 hits now. The one
remaining near-miss is "the pre-rewrite code" in LC-R.2b-5 (line 1693), which
names this repository's own superseded implementation, not the reference — kept.

## Per-entry dispositions (40 entries, plus the preamble and the Settled intro)

Headings are quoted with their **unchanged id**; where the title text changed,
that is called out. Ownership tags (`owned by A.n`) and every `**Result:**`
line stayed byte-identical.

**File preamble (lines 3–18).** No project name, no review-file path, no
commit hash. Meaning kept: the `F#<n>` entries were carried over from an
earlier review list and keep their numbers; that list's text is not in this
repository, so each entry states its doubt and result in full. Added the
file's own rule: an entry names its design helper and spec section, never code,
a `file:line` position or another implementation's behaviour.

| Id | What changed |
|---|---|
| F#8 (title: `(API-12)` dropped) | Helper now names `percent_encode_credential` and the password-hash input encoding as `auth.md` §3.5's two switch-points (was: a `legacy/…connection.py:218` pointer); doubt keeps latin-1 as the open alternative and tags the "same bug class elsewhere" hint [X] instead of an issue number. |
| F#9 (`(API-18)` dropped) | Helper → framing decoder header-then-body rule (`protocol.md` §3, replacement §2.4–2.5) fed by the transport pump (`transport.md` §4.1); old reader name and path gone. |
| F#10 (`(API-06)` dropped) | Helper → the websocket option pair beside the keepalive cadence (`transport.md` §6.2 policy, §6.3 watchdog); old option names/paths gone. Doubt, Pass, Fail untouched. |
| F#11 (`(API-11)` dropped) | Helper → `apply_redirect_target` (`transport.md` §2.5, parsing §2.1); "the old bug was" → the failure shape this entry guards, plus Loxone's own client's dialling order as [X]. |
| F#12 (`(API-17)` dropped) | Helper → the kill builder as `auth.md` §4.8's one call site (HMAC form, never-kill policy); "the legacy 32-char form" → "the documented HMAC form"; the raw-token variant kept as an unnamed [X] data point, its `file:line` removed. |
| F#20 (`(WP-6.9, CORE-19)` dropped) | Helper → the CLI probe's reply parser, with the honest note that **no `docs/spec/` section covers discovery** (spec gap, reported below); "the vendored original/format" → "the long-known format"; Fail's old parser name → "the reply parser". |
| F#15 (`(WP-3.4)` dropped) | Body's "ported from the same fork document" → "came over with the same carried-over review list (its `F#` number is kept for traceability)". Still a pointer to the integration's own file. |
| F#21 (`(WP-6.10, PS-27)` dropped) | **Corrected** (see next section) + Helpers → `structure.md` §7 (SR-7.1/SR-7.2) and `access-security.md` §NfcCodeTouch; Fail's rule-set constant → "the credential-state rule set or its applier"; "Confirmed meanwhile" keeps the fact and this repo's test path, drops the old test file and `PS-27`. |
| LC-A.3-1 | Helper → `header_is_estimated` (`protocol.md` §2.4); doubt: "the old fork tested bit 7 (`legacy/…message.py:125`…)" → "an earlier client is recorded as testing **bit 7** for the same flag [X]"; Test's "confirms the fork" → "confirms bit 7, the earlier client's reading [X]"; Fail's constant name → the flag constant in `header_is_estimated`. |
| LC-A.3-2 | Helper → the daytimer decoder (`protocol.md` §5.3, `vectors/tables.json`); "the old fork never implemented the table (`legacy/…message.py:262` returned `{}`)" → "nothing in this repository has ever decoded the table"; Test/Fail now say "the daytimer decoder" / "the daytimer record layout" instead of a private struct name. |
| LC-A.4-1 | Helper → the refresh point and the fixed permission (`auth.md` §4.6, §4.2); Fail/adjust: the padding evidence is now "`auth.md` §7.3 'zeros out, tolerant back' is [X]-implied, never observed here", with the two switch points named by section instead of by method name. |
| LC-A.4-2 | Carried item 1 — see *Carried items* below. Helper → the token-check branch (`auth.md` §1, §4.4, §4.7, §4.10); doubt and Fail carry no handler or machine names. |
| LC-A.5-1 | Helpers → the `FakeMiniserverConfig` knobs by name as `testing.md` §3 (deviation knobs) and §2 (rules the fake honours); Test's "the fork's captures" → "an old capture note … may be a read rather than a write". |
| LC-A.5-2 | Helper → the `initial_tables` knob (`testing.md` §3) with frame form and acknowledgement (`protocol.md` §5, `transport.md` §3.5); "any fork debug capture" → "an old debug capture". |
| LC-A.9-1 | Helpers → §On-state decision order (`ctl-lt-004…007`/`021`) and §States and details; (a) mood `0` is [D], id `778` is now tagged as the spec tags it (real project mood lists, no document — [I]) and the name-based readings are "an earlier client's rule [X]"; (b) id 99 "was fiction" → "documented nowhere … it is fiction here [X]"; (c) the 13-of-20 survey is [O — survey, not a capture here] instead of a work-package code. |
| LC-A.9-2 | Helpers → §Turn-on planning (`ctl-lt-013…015`); "fork ported 255/255 [O fork PC-03, F#13+30]" → "the shipped fallback is 100 %, from field traffic [O prior field survey, F#13+F#30]". |
| LC-A.9-3 | Helpers → the by-number builder + the by-name fallback as `lighting.md` §LightsceneRGB defines them; "the fork sent `scene/<name>` and its tests assert that" → "the by-name spelling circulates in other clients, whose tests assert it [X]"; Fail's builder name → "the by-name builder". |
| LC-A.9-4 | Helpers → pulse/hold builders and wire names as `inputs.md` §UpDownDigital / UpDownAnalog; "the fork pressed with the hold pair … PS-26" → "an earlier client pressed with the hold pair, F#18 … [O]"; "are the fork's" → "the shorter spellings seen on the wire". |
| LC-A.9-5 | Helper → the TextInput builder as `inputs.md` §TextInput's single flip point (`ctl-in-008`); "per the fork (F#31) and the README live recipe" → "the reading carried over from F#31 and the live recipe in the rework README"; "which the old library also used" → "which some other paths of an earlier client did". |
| LC-A.9-6 | Helper → `infer_digital_kind` and its two tables (`inputs.md` §Digital on/off, §InfoOnly…); the old `binary_sensor.py` citation → "the table an earlier client keyed device classes on (F#16, restated as behaviour [X])". |
| LC-A.9-7 | Helper → `text_state_icon_and_color` (`inputs.md` §InfoOnly…); the `sensor.py:1449` citation → "field-confirmed once — one sighting is not a contract [O/I, F#25]". |
| LC-A.10-1 | Helpers → gate stop / gate position / slat builders (`shading.md` §Gate, §Jalousie); (1) `[X fork F#34, cover.py:75-101]` → "[X, F#34] … reported as another client's behaviour"; (2) "the string comes from the fork [cover.py:88-101, X]" → "known only from that earlier client's behaviour [X]"; (3) `[I, fork PC-19]` → "[I, prior field note]" + the bound restated as behaviour. |
| LC-A.10-2 | Helper → the Window stop builder (`shading.md` §Window); `[X fork F#501/#502] the fork removed the Window stop` → "[X, two earlier user reports] some drives *reopen* on `stop` … an earlier client therefore removed it"; Test's "a drive that the fork thread named" → "the drive type those reports named (a chain drive)". |
| LC-A.10-3 | Helpers → the `windowStates` decoder (`shading.md` §WindowMonitor). Doubt **synced with the merged spec**: the bit table is now [D SF 6227-6240] (it was described as undocumented-and-fork-decoded); the open half is the bare `8`/`16` reading [I, F#24] and any wider/shifted field table. Fail's old table/field names → "replace the bit table and its two position/lock reads in that one decoder". |
| LC-A.10-4 | Helpers → `nfc_timestamp` / `nfc_access_events` (`access-security.md` §NfcCodeTouch); `[X fork F#21] … never captured unredacted` → "[I] the raw wire format … the earliest notes come from another client's field use [X], not from an observation here". |
| LC-A.10-5 | Helpers → `tracker_entries` (`access-security.md` §Tracker); `[X fork F#17] … observed by the fork, not here` → "[X, F#17 field report] … seen in another client's field traffic, never here"; "(the fork saw a project using `;`)" → "one project was reported using `;`". |
| LC-A.10-6 | Helpers → the five intercom readers by their spec names (`intercom.md` §Secured details, §States); (4) `[X fork event.py:45]` → "[I] the bell threshold 0.5 (the one threshold constant …)", which is also how the merged spec tags it; Fail's private suffix constant → "the v2 stream suffix inside `stream_url_from_address`". |
| LC-A.12-3 | Helper → the `Wallbox` alias (`energy.md` §Wallbox2 / WallboxManager, "both names stay until one is observed dead"); "the fork's live captures show" → "structure files seen in earlier field traffic [O — files observed elsewhere, never captured here]"; tag `[D vs X, I]` → `[D vs O, I]` because the evidence is files, not code. |
| LC-A.12-9 | Helpers → the entries-fetch literal, the severity buckets and the timestamp read (`system.md` §Message Center); "ported from the fork (`sensor.py:226`, `sensor.py:384-459`), whose own expected values were hand-derived" → "rest on another client's working literals and its hand-derived expected values, never on a capture here"; Pass's "the fork's buckets" → "the shipped buckets". |
| LC-A.11-1 | Helper → `override_command` (§Commands) and the `activeMode` read (§`activeMode` decoding (IRCv2)); the fork's alternative form kept as "[X]" with its `climate.py:262` citation removed; second doubt rewritten to what the merged spec actually asks (does firmware pack `activeMode` at all — the spec decodes `raw & 0x10`), and Fail's private split constant → "the one split constant of the `activeMode` read", with the instruction to report which reading hardware shows. |
| LC-A.11-2 | Helpers → the two mapping tables + the mode/fan/airflow builders (`climate.md` §AcControl, §Commands); "is the fork's [X fork `climate.py:1048-1069`]" → "is another client's [X], the only mapping available", plus the spec's guard that B.9 must not present those names as Loxone's. |
| LC-A.11-3 | Helper → the override-reason read and code table (`climate.md` §IRoomControllerV2, the *override reason* row, [D §IRCv2 3090-3111]); "The fork took 9-20 from an upstream pull request [X fork `sensor.py:110-128`], and this WP found…" → "Codes 9-20 reached this project first through an upstream contribution another client mirrored [X]; the v17 document carries the same table [D]…". |
| LC-A.11-4 (**title changed**) | "Legacy room controller: …" → "`IRoomController` (v1): …" — the gate word was in the title, and the spec's own name for the type is the honest one (id `LC-A.11-4` unchanged). Helpers → the five v1 builders (`climate.md` §IRoomController (v1), whose "[I — **LC-A.11-4**]" note points back). "The fork's fixture table … was fiction" → "An earlier client's fixture table … was invented, and its live check (F#4) ended *INCONCLUSIVE*". |
| LC-A.11-5 | Helpers → the preset builder and its two command choices (`climate.md` §IRoomControllerV2, the *"Back to the schedule" preset* paragraph); `[X fork climate.py:357-383]` → "[X — another client's shipped branch, restated as behaviour]"; "a deliberate trade-off inherited from the fork. Fork F#32 asked this…" → "…until hardware answers. F#32 asked this and stayed open." |
| LC-A.11-6 | Helpers → `command_timer` / `command_preset` / `command_automatic` (`ventilation.md` §Commands, §The model); the **pointer to `docs/decisions/A.11-ventilation-model.md` is gone** (that tree is not on the R.3 allow-list — see *Owner items*); the negative-half record is now "[O 2026-09-13, restated as **LC-F.10-2**; the earlier field runs F#2/F#3 asked it, *CONFIRMED NEGATIVE 2026-09-13*]" — outcome and date untouched. |
| LC-A.11-7 | Helpers → the two Eco+ builders (`climate.md` §Commands row marked "not in the v17 command list", §The set-temperature plan); "The fork only ever wrote the comfort and absent values, so nothing in it exercised this path" → "Nothing on the shipped writing surface exercised this path…". |
| LC-A.11-8 | Helper → the weekday→mode-id mapping and its base constant (`daytimer.md` §Mode ids and window bounds, `daytimer_mode_for_date`); "`IRCV2Daytimer` (the fork's fixture sub-controls)" → "(seen on sub-controls in field deliveries, not in a capture here)"; Fail's private constant and `loxone_type` ClassVar → "the one weekday-base constant" / "that one registered type name". |
| LC-R.2a-2 (**title changed**) | "The legacy `refreshtoken` path form" → "The pre-JWT `refreshtoken` path form" (id unchanged; the spec's builder name `refreshtoken_legacy` is kept — it is `auth.md` §4.9's own name); "an old-client behaviour note" → "an earlier client's behaviour note"; "the v16 document names the legacy refresh" → "…the pre-JWT refresh command"; "one legacy refresh" → "one pre-JWT refresh". Pass/Fail untouched. |
| LC-R.2c-2 | Carried item 2 — see *Carried items*. Doubt only. |
| F#28, LC-A.2-1, LC-A.8-1, LC-A.8-2, LC-A.12-1/2/4/5/6/7/8, LC-A.11-9, LC-R.2a-1/3, LC-R.2b-1…7, LC-R.2d-1/2, LC-R.2c-1, LC-F.6-1, LC-F.9-1, LC-F.10-1/3/4/5 | **Not rewritten.** The greps no longer flag them; they already name a current design helper or a `docs/spec/` section, not the reference. (The S-77 list in the package prompt also named **F#28**: it no longer matches any pattern — its Helper cites `structure/locks.py` and `errors.py`, i.e. this repository's own design, so it stayed as it is.) |
| Settled section intro | "The fork's 2026-09-10 live run settled no `F#` entry…" → "The 2026-09-10 live run settled no `F#` entry…". The intro's explanation, the three restatements and every outcome block are otherwise untouched. |
| LC-F.10-2 | Carried item 3 (nit 5b) — citation added to the entry's **Helper** line only; its `**Result (2026-09-13…)**` block is byte-identical. |

## The F#21 correction (deliverable 4)

Doubt (1) claimed *nothing documents the wire format of `codeDate`*. That is
wrong and now says so with the source:

* **(1) [D]** *Structure File* v17's NfcCodeTouch states document `codeDate` as
  a **Unix-millisecond** timestamp, `0` = "nothing yet" (§NFC Code Touch
  3855-3861), `historyDate` the same, while a history entry's `ts` is Unix
  **seconds** — the same reading `docs/spec/controls/access-security.md`
  §NfcCodeTouch carries.
* **(1b) [I]** the residual doubt: whether firmware actually writes that form.
  The raw value has never been captured unredacted here, and the converter still
  accepts an ISO-8601 text stamp as a fallback.

Doubt (2) (initial-push ambiguity) and (3) (`events` may echo the typed code)
are unchanged. `**Result:** open (partly confirmed — the credential half holds,
the date format does not)` is untouched: it records that the *observation* is
missing, which is exactly what (1b) now asks. LC-A.10-4 (the same reader, the
history half) keeps its cross-reference and got the same [D]/[I] split.

## Carried items from the merged lanes

**1. LC-A.4-2 (WP-F.7 review F-7, deferred on purpose) — closed.**
*Helper* named `AuthMachine.start → _handle_getkey2 → _handle_checktoken` and
*Fail* named `_handle_checktoken`'s fallback plus "a flag in `AuthMachine`".
Both now name the spec: the `TOKEN_CHECK` step of the startup pass
(`auth.md` §1, §4.4, §4.7, §4.10), and the single branch that decides what
happens to a rejected token — drop it, never kill it, exactly one password
login (§4.7). The doubt no longer says what an earlier implementation sent; it
says the startup sequence has never been recorded for a client of this shape.

Consistency with WP-F.7's amended *Test*/*Pass*: **that amendment is not on
`main`** (`main` still says the expected order is
`keyexchange, getkey2, checktoken, authwithtoken`; `wp/F.7-auth-and-encryption`
changes it to `keyexchange, getkey, authwithtoken` and says `checktoken` is
**not** on the path — I read that diff from the branch ref, it is not merged).
So I wrote Helper and Fail **sequence-agnostic**: they name no handler, no
fallback beyond §4.7's single drop-branch, and they keep the criterion the
review said the *Fail* bullet hunts ("`checktoken` answered unexpectedly with a
code other than 401/477, or a hang"). That text is correct under either
ruling, so this entry will not conflict when F.7 merges, and `docs/spec/auth.md`
§4.4's "[I] … unobserved for a client of this shape: **LC-A.4-2**" stays true
whichever command order firmware turns out to want.

> **Superseded by *Review round 1* (below).** WP-F.7 merged into `main` while
> this was being written, so the ruling it carried is now the merged one and
> "correct under either ruling" no longer holds: this entry's title, Helper,
> doubt and Fail were realigned with the merged *Test*/*Pass* and merged
> `auth.md` §4.4. The paragraph above is kept as the reasoning of the first
> pass, not as the state of the branch.

**2. LC-R.2c-2 (WP-F.10 cross-lane note 2) — closed.** The doubt said the specs
"keep the `, ` colour separator because that is what observed traffic shows
working". The merged `docs/spec/controls/lighting.md` §ColorPickerV2 emits the
documented **unspaced** `hsv(h,s,v)`/`temp(b,k)` form (`ctl-lt-013` pins it),
tolerates spaces **on read** only, and calls the older spaced traffic
"unverified as *required*", with one separator constant as the one-line flip.
The entry now says exactly that, cites `ctl-lt-013`, and keeps the id, the
`**Result:** open`, the open state and the whole *Pass*/*Fail* pair (the test
still sends both spellings, because that is how the flip point gets settled).

**3. WP-F.10 second-pass review, nits 5a/5b.**
*5a* — the `[O **LC-F.10-1** settled…]` tag is **not in `LIVE-CHECKS.md`**: it
lives in `docs/spec/controls/access-security.md:26` (and the same descriptive
form in `docs/spec/vectors/controls-shading-security-intercom.json:213, 225,
458`). Not my file, so **left untouched**; it belongs to the next person who
touches `docs/spec/controls/`. `LIVE-CHECKS.md` LC-F.10-1 already carries the
dated form ("**Result (2026-09-13, … )**").
*5b* — closed in my file: LC-F.10-2's Helper line now states that the
*manual timer, profile index −1* the result reports is borne by the same
2026-09-13 record as **LC-A.11-6** (where the profile-index rule is written
down, "(not `-1`)" being the open half), and that `ventilation.md` §Commands
cites LC-F.10-2 for the −1 default. The settled outcome block itself was not
touched.

## Criteria flagged for their owning package (not changed here)

1. **LC-A.11-1 — controls-climate lane (WP-R §3 `controls-climate`, after
   F.10).** Its *Pass* still asks for "`activeMode` shows the packed value
   (≥ 112) while a manual target is active", and its *Tests that depend on it*
   line still names `…::test_active_state_at_and_above_112_is_a_custom_temperature`.
   Merged `climate.md` §`activeMode` decoding **deletes** that size split in
   favour of the `raw & 0x10` flag test (`ctl-cl-008`, `ctl-cl-029…031`) and
   keeps only "does fw 17 pack it at all" open. The Pass bullet is a criterion,
   so I left it; it should be re-worded to the flag reading by that lane, and
   the test node id will not survive R.3 anyway.
2. **LC-A.5-1 — `testing` lane (F.8/F.12).** *Pass* lists the fake's defaults as
   "5 s deadline", while `docs/spec/testing.md` §3 sets `auth_deadline`
   default **10 s** and `docs/spec/auth.md` §1.2 says "default 5 s". Two specs
   disagree; the live check should settle the number *and* the spec pair.
3. **LC-A.5-2 — `testing` lane.** *Pass* says "value then text … the fake's
   default needs no change", but `testing.md` §3 now defaults `initial_tables`
   to value, text, daytimer, weather. The criterion predates F.8's knob default.
4. **F#20 — CLI/discovery (A.15, and F.12 if the surfaces are specced).** No
   `docs/spec/` section owns LoxLIVE discovery at all, so the entry cannot point
   at a spec section and its reply format has to stay [X]. Spec gap.
5. **All entries with a "Tests that depend on it" line (`LC-A.11-1…9`,
   F.10's `LC-F.10-4/5` style aside).** Those node ids point at *this*
   repository's current tests, which the R.3 lanes delete and rebuild from
   vectors. `LIVE-CHECKS.md` still cites them. Not old-project leakage (they are
   allow-list paths), but after R.3 they are stale; the lanes own re-pointing
   them at `docs/spec/vectors/*` ids.
6. **LC-A.9-7 — owner.** The entry has **no `**Result:**` line** — it is the only
   real entry without one (F#15 also has none, by design: it is a pointer to the
   integration's file, not a check). Predates this branch. Adding one is a
   content change, not a rewrite, so I did not; it should read
   `**Result:** open`.
7. **F#15 — integration repo.** Nothing in this file can settle it; it waits for
   `ha-loxone-miniserver/LIVE-CHECKS.md` (B.1/B.4).

## Three owner items outside `docs/spec/`

Files on, or reachable from, the R.3 implementer allow-list that still carry
reference-project words or point at material that is not allow-listed. Reported,
not edited (out of scope).

1. **`docs/controls/security.md`** — allow-listed (`WP-R` §3 implementation row:
   `docs/controls/`). Five gate hits, including its own provenance line naming
   the project and commit hash, and four "the fork did / the fork also observed"
   sentences. An implementer may read this file and learn the reference's
   behaviour from it.
2. **`docs/decisions/A.11-ventilation-model.md`** — **not** allow-listed (the
   `docs/decisions/` tree is not in the R.3 read list), and it carries seven
   gate hits with `file:line` citations. F.10 already removed the pointer from
   `docs/spec/controls/ventilation.md`, and this package removed the last
   pointer to it from `LIVE-CHECKS.md` (LC-A.11-6's Helper). Decision the owner
   needs: either the ADR is a clean input (then it must be scrubbed and added to
   the read list) or it stays out of the clean room (then its content belongs in
   `docs/spec/controls/ventilation.md`, which already carries the model).
3. **`tests/fixtures/structure/fork-synthetic.json`** — the fixture whose **file
   name** is the forbidden word; ten-plus references from
   `tests/structure/*` and `tests/controls/*` (`fixtures.py`, `conftest.py`,
   `test_parse.py`, `test_diff.py`, `test_climate.py`, `test_lighting_structure.py`,
   `test_structure_mapping.py`). F.9 removed the *pointer from*
   `docs/spec/structure.md`; the name and its docstring references ("The fork
   fixture …") remain. Tests are allow-listed except for a lane's own rebuild
   targets, so a rename (e.g. `field-shapes-synthetic.json`) plus a docstring
   sweep is an owner-sized change, and `tests/fixtures/recorded/**` is not
   involved.

Also worth one line: `docs/contract.md`, `docs/corpus.md`, `docs/structure.md`
and `docs/controls/intercom.md` cite a numbered "verification debt *N*" list;
that table lives in `.agents/skills/loxone-protocol/reference/verification-debt.md`,
which is not on the R.3 read list. `LIVE-CHECKS.md` keeps its two existing
pointers (F#28, LC-A.8-2) untouched since the numbers are unchanged, but the
indirection is unreadable from inside the clean room.

## Verification

```
awk '/^### /{h=$0} /legacy\/|_api\/|[Ff]ork/{print h}' LIVE-CHECKS.md | sort -u    # empty
grep -nE '\.py:[0-9]+|legacy/|_api/|[Ff]ork' LIVE-CHECKS.md                        # empty
grep -niE 'pyloxone|jodehli|d266d8e|\bfork\b|\blegacy\b' LIVE-CHECKS.md            # empty   (RUN-R.2a gate, retargeted)
uv run python scripts/provenance/citations.py LIVE-CHECKS.md    # "citations: 0 hit(s) … no citations found"
git diff --stat main..HEAD            # LIVE-CHECKS.md + docs/rework/reports/WP-F.11.md only
git diff -U0 main..HEAD -- LIVE-CHECKS.md   # 71 headings, id list identical; 69 Result blocks, 0 changed
uv run prek run --all-files           # every hook Passed (see the pyc note below)
uv run pytest                         # 1806 passed, coverage gate held
git log main..HEAD --format=%B | grep -icE 'co-authored-by|assisted-by|signed-off-by'   # 0
```

On the pre-rebase base, `prek`'s `agent files meta test` hook rewrote the then
tracked `scripts/__pycache__/sync-agent-files.cpython-314.pyc` on every run —
WP-F.4's known churn. It was never staged (`git add` named `LIVE-CHECKS.md` and
this report only, never `-A`/`-a`) and was restored with `git checkout --` after
each run. After the rebase onto `20fe4c5` that file is untracked and ignored, so
the full hook set is green with a clean work tree.

## Not done here, by design

No entry added or removed, no result changed, no date changed, no pass/fail
criterion changed beyond wording (the seven flagged ones above are reported
instead), no `docs/spec/` or `docs/decisions/` edit, no code, no protected file,
no push. The branch is left for review with `docs/rework/queue/REVIEW-template.md`.

Reviewer notes: `docs/spec/` was read, never written; no reference-project or
`legacy/` file was opened (the WP-F.7 and review-branch material quoted above
came from `git show`/`git diff` on this repository's own refs); no hardware was
contacted; `tests/fixtures/recorded/**` values were not used anywhere in this
pass. The three deferred items the orchestrator carried in (LC-A.4-2, LC-R.2c-2,
nits 5a/5b) are closed as described, with 5a explicitly refused because the
string is not in this file.

## Review round 1 (`REVIEW-F.11.md`, verdict NOT MERGED: one PROBLEM, five nits)

`main` moved during the review: WP-F.7 (`49ba471`), WP-F.2 and WP-F.3 merged, so
`main` is now `a85e084`. This branch merges `main` in (merge commit `8d6916c`,
no conflicts — the merge-tree prediction held) and applies the six findings in
the follow-up commits (`a0be0a8` `LIVE-CHECKS.md`, `e971a27` this report,
`aa7717f` a line-wrap fix so a hyphenated compound survives the markdown
render). New base for the merge note: **`main` `a85e084`**.

| # | Finding | Disposition in `LIVE-CHECKS.md` |
|---|---|---|
| 1 | **PROBLEM** — LC-A.4-2's title/Helper/doubt/Fail still encoded the pre-F.7 startup sequence its merged *Test* denies | Title → "First connect after an HA restart: token reuse without the password" (id untouched). Helper → "the token-auth branch of the auth state machine — the startup pass over a stored token" + the same four `auth.md` pointers, matching merged §4.4's own "helper: the token-auth branch". Doubt premise → "reuses the persisted token through the stored-token command (`authwithtoken`) instead of logging in with the password again"; the rest of the bullet and `**Result:** open` verbatim. Fail first clause → "`authwithtoken` is answered unexpectedly (error codes other than 401/477, or a hang) → …", §4.7 sentence and the plain-form second clause (§1.1, §7.2) unchanged. The entry now reads coherently against the merged *Test*/*Pass*. |
| 2 | LC-R.2a-2 Helper pointed at a removed builder and a deleted vector (pre-existing, from the F.7 merge) | Helper → "the pre-JWT refresh builder, removed with the 10.2 firmware floor (`docs/spec/auth.md` §4.9; see the Withdrawn note below)". |
| 3 | F.7's merged additions stale: the Withdrawn note's "unedited above", three `WP-F.7`-coded mentions | Withdrawn note rewritten to address the reader: heading "Withdrawn (2026-11-03, with the 10.2 firmware floor)", and "the firmware-floor decision removed this path, it did not re-decide the entry above". LC-A.4-2's Test parenthetical now cites `docs/spec/auth.md` §4.4/§4.4a instead of `WP-F.7 S-15 and S-14`; LC-R.2d-1's block-alignment pin keeps the vector id and drops `WP-F.7 S-11`. **Kept on purpose** (provenance, not steering, and resolvable in `docs/rework/reports/REVIEW-2026-11-02-lib-spec.md`): the bare review-finding codes inside F.7's own merged bullets — LC-A.4-2 *Pass* "S-15 keeps the token …", LC-F.7-1 "the exact defect the review found (S-14)", LC-F.7-3 "the failure the review recorded as S-14". Those three lines are *criteria* text owned by the auth lane, which this package does not re-word. |
| 4 | F#21 doubt (1) presented `ts` = Unix seconds inside the [D] cite | Now "(… while a history entry's `ts` is a plain unix timestamp — seconds by contrast, [I])": the [D] covers `codeDate`/`historyDate` milliseconds only, the seconds reading is [I] by contrast. |
| 5 | LC-A.3-2 named this repo's own work-package code (`WP-A.3`) | "could not be fetched during an earlier spec pass". |
| 6 | Report said "the six flagged ones" over a 1–7 list | Corrected to **seven** (`## Not done here, by design`). |

**Auth-lane ack needed at merge.** Finding 1's *Fail*-bullet realignment moves
the criterion from `checktoken` to `authwithtoken`, which is where F.7's merged
*Pass* already sits; it is the reviewer's own wording, but it touches the
criterion the auth lane owns (`auth.md` §4.7's drop-branch). The merge note
should carry that ack rather than opening a second round.

Two residuals, reported and deliberately **not** changed (findings 1–6 only):

1. **LC-A.10-4** carries the same unit contrast as F#21 inside its `[D SF
   3855-3861, 3897-3945]` tag ("Unix seconds (`events.ts`)"). v17 says only
   "unix timestamp in utc" for `ts`, so the seconds half is [I] there too. The
   A.10/B.11 lane owns that tag; finding 4 was scoped to F#21.
2. `uv sync` on the merged base **rewrote the owner-only `uv.lock`** (main's
   lock predates WP-F.3's dev-dependency additions, which arrive as owner patch
   `docs/provenance/owner-patches/09-uv-lock-r3-dev-deps.patch`). It was restored
   with `git checkout --` and never staged; the owner still has patch 09 to apply.

### Verification after the merge (round 1)

```
awk '/^### /{h=$0} /legacy\/|_api\/|[Ff]ork/{print h}' LIVE-CHECKS.md | sort -u   # empty
git grep -nE '\.py:[0-9]+|legacy/|_api/|[Ff]ork' -- LIVE-CHECKS.md                # empty
RUN-R.2a gate grep (pyloxone|jodehli|d266d8e|\bfork\b|\blegacy\b)                 # empty
dropped-identifier sweep (API-/PS-/PC-/CORE-/WP-n.n/#nnn/the old project/vendored) # empty
grep -n 'None yet' LIVE-CHECKS.md                                                  # empty
uv run python scripts/provenance/citations.py LIVE-CHECKS.md    # "citations: 0 hit(s) …"
entry-id list vs main (74 headings incl. F.7's three new entries)  # identical
**Result:** blocks vs main (69)                                     # 0 differ
grep -c 'docs/spec/' LIVE-CHECKS.md                                # 84 (main: 34)
uv run pytest                                                      # 1810 passed
uv run prek run --all-files                                        # every hook Passed
git diff --name-only main..HEAD                                    # LIVE-CHECKS.md + this report
```
