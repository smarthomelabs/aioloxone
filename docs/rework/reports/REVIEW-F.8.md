# REVIEW-F.8 — Transport and test-kit spec fixes (wp/F.8-transport-and-test-kit)

Reviewed: `913d167..c725b0e` (9 commits, 5 files: `docs/spec/transport.md`,
`docs/spec/testing.md`, `docs/spec/vectors/transport.json`, `LIVE-CHECKS.md`,
`docs/rework/reports/WP-F.8.md`) against the package
`docs/rework/prompts/WP-F.8-transport-and-test-kit.md`, findings S-23…S-32
(+ S-1/S-8/S-9/S-52 kit parts) in `REVIEW-2026-11-02-lib-spec.md`, the merged
`protocol.md`/`auth.md`, `docs/provenance/contract-gate.md`, the `review`
skill checklist, and the v16 document itself (untrusted data,
`~/Library/Caches/pyloxone/CommunicatingWithMiniserver-v16.pdf`, pages quoted
below). I fix nothing beyond this file; I do not merge.

Verdict up front: **the substance is right and every vector re-derives**, but
two prose defects in new normative text (F-1, F-2) misdirect the `testing`
lane in exactly the split-ownership way this package exists to remove. By the
REVIEW-F.7 precedent (prose defect → fix round on the package branch), this
is a NOT MERGED with two small, concrete fixes and one tidy-up round.

## Findings, ranked

### F-1 (medium) — §2.4 contradicts itself on bracketed input, and mis-pins `dyndns-002`

`docs/spec/transport.md:110-115` — the builder rule: “the **host alone**,
never a `host:port` string and never bracketed … it **rejects** an input
carrying a port, **brackets**, whitespace or a slash”. Vector `dyndns-004`
says the same (`[2001:db8::1]` → `dyndns-host-form`). But
`docs/spec/transport.md:120-125`, in the same paragraph: “IPv6 colons become
dashes **and the surrounding brackets are stripped, so the bracketed
documentation address `[2001:db8::1]` builds `2001-db8--1…`** — pinned by
`dyndns-002`.”

Two errors in one sentence: the builder the section just defined **rejects**
that input (bracket-strip belongs to the §2.6 split — `remote-009`), and
`dyndns-002` pins the *bracketless* `2001:db8::1` dash rule, not a
bracket-strip. An implementer of `dyndns_hostname` reading line 120–125
builds a strip-and-dash builder that fails `dyndns-004`; reading line
110–115 builds the right one. This is the report's own tightening step
(report “Re-derivation”, first-run `dyndns-002` mismatch) leaving the doc's
replace-and-strip phrasing inside the builder section.

Fix: rewrite lines 120–125 so the dashing sentence input is post-split:
“IPv4 dots become dashes; IPv6 colons become dashes (brackets were stripped
by the §2.6 split), so the documentation address `2001:db8::1` builds
`2001-db8--1.{serial}.dyndns.loxonecloud.com` — pinned by `dyndns-002`;
bracketed input is the split step's business and rejected here, pinned by
`dyndns-004`.” No vector change needed.

### F-2 (medium) — `DataCenter` and the TLS rebuild do not compose: the rebuilt hostname keeps the un-adopted domain

`docs/spec/transport.md:177-180` — `DataCenter` “replaces the cloud domain
(`loxonecloud.com` → e.g. `loxonecloud.cn`) for every later cloud request of
the installation”. `docs/spec/transport.md:189-197` — every TLS target that
is a bare IP “is rebuilt as `dyndns_hostname(ip, serial):port` (§2.4)”. But
`docs/spec/transport.md:109` fixes the builder's signature and shape:
`dyndns_hostname(ip, serial)` → `…{serial}.dyndns.loxonecloud.com` — no
domain parameter. On an installation that adopted `loxonecloud.cn`, the
composed rules dial `123-123-123-123.{snr}.dyndns.loxonecloud.com` while the
certificate (CloudDNS certificate, issued under the adopted data center)
covers `….dyndns.loxonecloud.cn` — v16 p. 13's own example builds
`https://123-123-123-123.{serial}.dyndns.loxonecloud.cn:12345/` (verified in
the PDF). No vector covers `DataCenter` + TLS (remote-010 is a plain dial).

Fix: give the builder the domain — `dyndns_hostname(ip, serial, cloud_domain
= "loxonecloud.com")` as §2.4's one shape-source, have §2.6's rebuild pass
the adopted `cloud_domain`, and add one vector (clouddns_json, `IPHTTPS`
present, `PortOpenHTTPS` 1, `DataCenter: "loxonecloud.cn"`, `prefer_https` →
host `…-dashed….{serial}.dyndns.loxonecloud.cn`, `cloud_domain` echoed).
Owner-gate: none needed — v16 p. 13 step 4a states the behaviour; this is
making the package's own two rules meet, [D] throughout.

### F-3 (minor) — the “verbatim” mirror of F.10's escaping sentence is off by one character

`docs/spec/controls/README.md:42-44` (owner of the rule): “*The transport
inserts the controls builder's action segment verbatim and never re-escapes
it; credential path segments follow auth §3.5.*” — `docs/spec/transport.md:401`
mirrors it as “*the transport inserts …*” (lower-case lead-in). The report
(“Mirrored sentences”) claims “mirrored verbatim”. Verbatim mirrors are the
WP-R §5.3 mechanism that lets the drift check compare strings, so fix the
capital to match the owner file (or state the case-fold in the report).

### F-4 (minor) — the vectors `note` misplaces `prefer_https`/`serial`

`docs/spec/vectors/transport.json:4` describes the remote family as “given
{"resolve_remote": {"kind", …}} carrying the answer body, optional
`prefer_https` and `serial`” — i.e. inside `resolve_remote`. Every case puts
them as siblings of `resolve_remote` inside `given` (`remote-003`…`remote-011`;
`remote-003/004` were *moved* out in this diff). The kit lane will parse the
note, not the cases. Fix the note to name them as `given`-level keys.

### F-5 (minor) — the fake's “synthetic TLS knob” is unnamed

`docs/spec/testing.md:92` makes `httpsStatus` presence depend on “its
synthetic TLS knob”, but no §3 knob carries TLS/https (`§1.3`'s public
surface too), and every other conditional in §2 names its §3 knob. Either
add the knob to §3 (default off = the Gen 1 shape, cf. the `http_auth` row
which says “the config field carrying it is the lane's naming choice”) or
say here in the same words that the field name is the lane's choice.

### F-6 (note, no change demanded) — `initial-004` does not exercise the predicate interface it claims

The `given` shape carries only arrival seconds; “announced-empty counts as
arrived” is decided by the **framer** recording the arrival (protocol §3.1),
so at the predicate's interface `initial-004` is the same input class as
`initial-001`. Fine as a family pin, but the kit lane must not read it as
the vector that proves the empty rule — the protocol §3.1 vectors own that.

### F-7 (note) — tag precision on the TLS-rebuild generalization

The “**A TLS target is never dialled at an IP**” block (`transport.md:189`)
is quoted correctly — I found the sentence verbatim on v16 **p. 10** (“Certifi-
cates cannot be created for IP-Addresses, only for hostnames …”), and p. 11
step 2 and p. 13 step 4a confirm the rebuild for CloudDNS and Remote
Connect. The one leg with no [D] is “or the §2.5 adopted redirect”: applying
the rebuild to an adopted-redirect IP is client policy on the [D] fact that
dialling any IP under TLS fails verification. One `— the redirect leg is
[P] on that [D] fact` clause would make the tag exact. Not blocking.

## Highest-risk checks — results

1. **§5.6 untouched, single ownership intact.** Zero hunks touch §5.6 (all
   14 hunks lie in 87–665 outside its lines); §5.6 is byte-identical between
   `HEAD`, base `913d167` and `main` (Python byte-compare of the extracted
   section). The F.7 §7.6 routing sentence exists **only** in
   `docs/spec/auth.md:835-838` (grep across `docs/spec` — no second
   statement of the enc/fenc table anywhere). The plaintext rule (§5.6 →
   auth §7.2) is not restated. The F.10 escaping mirror **is** present in
   §5.1 — modulo the capital, F-3. `testing.md`'s encrypted-command row
   names the two route strings (data the fake implements) and **cites**
   auth §7.2/§7.6/§7.7 for the rules — cite, not restate. PASS with F-3.
2. **Document spot-check (v16, pages quoted above).** §2.6: “Split up IPHTTPS
   into the {ip} and {port}”, dots/colons→dashes, brackets stripped,
   `{cleaned-ip}.{snr}.dyndns.loxonecloud.com:{port}` (p. 11); “Current IP &
   port reported by the Miniserver”, PortOpen “indicates whether or not the
   port reported is open … indicates configuration issues” (p. 12);
   `DataCenter`, `123.123.123.123:12345`, dashed-dyndns `.cn` URL, “Should a
   Miniserver unknown by a previously datacenter (Code 405), fall back to
   step #1” (p. 13) — all match the rewritten prose; the `remote-port-closed`
   reason wording is the document's own. TLS-never-at-IP: **[D] fact, [P]
   policy** (F-7); the `dyndns_hostname` host-only rebuild is consistent
   with p. 11–12's workflow (split first, clean second). §2.7: v16 carries
   **no example** of the apiKey reply value, so no contradiction is
   possible; the quote-swap rule is tagged [R + X], not [D] — honest. §3.4:
   p. 24–25 confirmed verbatim (“sending `data/LoxAPP3.json` … respond with
   a Message-Header … accordingly”; compare “against” the cached
   `lastModified`), and the identifier-1 + text-frame shape is **cited** to
   merged `protocol.md` §1.1/§2.2/§3.2/§3.5, which I read and which says
   exactly that (incl. §3.5's “never to the LL parser, never to state
   subscribers” mirror); p. 26 confirms the file family's non-encryptability
   with the `enc`-at-most caveat the spec states; p. 8 step 3 names
   `/ws/rfc6455` and `remotecontrol` (S-31 fixed correctly); p. 9 confirms
   420/400/4003; p. 4 basic auth = debugging only; p. 22 the Weather-Abo
   quote is exact; p. 27 names `jdev/sys/enc/` + `jdev/sys/fenc/` (steps
   3a/3b, S-23); p. 31 the `?autht=` alternative. PASS (except F-2's hole).
3. **S-26 owner default.** Websocket path specified end-to-end (diagram,
   §3.4, fake §2 rows); `?autht=` named and marked deliberately unspecified
   with the [D p. 31]/[D p. 4] basis; LC-F.8-1 exists, is a **pure append**
   (`git diff --numstat` = 57/0, zero deletions, immediately before `##
   Settled` after LC-F.10-5, ends `- **Result:** open`, no existing entry
   touched). Coherence with merged `auth.md`: §4.4 (`checktoken` off the
   startup path; the fixed fake row now matches), §1.2 (420 past deadline),
   §8.2 (400 pre-auth) — the gate-on default and the refusal row are
   consistent. The gate flips `http_auth` from off to on and says plainly
   that off exists only for hand-written kit tests. PASS.
4. **S-25 predicate.** One named pure function, one constant
   (`INITIAL_TABLES_WINDOW`); walked all seven `initial-*` by hand — empty
   counts, daytimer/weather never waited for, window expiry retryable,
   tables-before-ack never count — all agree with the prose (independent
   re-derivation below: 7/7). Contract-gate honesty: **zero** diff on
   `docs/contract.md`; the tension is reported three times (§3.5 pending-
   ruling bullet, §10 drift pin, report §“Contract-gate question”) and not
   resolved. PASS.
5. **Vectors.** No id removed or redefined vs base (63 → 87; the only changed
   expectations are `remote-003/004` — rewritten from the corrected v16 p.
   11–13 rules, justified in the report and by the document — and
   `close-4999` — the S-29 decision, justified by the §7.2 split). 87 cases,
   every case has `expect`, zero top-level `error` keys. **Independent
   re-derivation** with fresh stdlib rule functions (in `$TMPDIR`, importing
   no repository code): `remote-003…011`, `probe-001…006`, `initial-001…007`,
   `dyndns-002…004` and the close rows — **31/31 MATCH**, including
   `close-4999` retryable INFO-once, 1009/1012/1013 retryable, and
   4003/4006 fatal, cross-checked against merged `auth.md` §8.1 and the
   AGENTS “never retry 4003/4006” rule. The `note` shape mismatch is F-4.
6. **testing.md defaults flip.** `auth_deadline`: 5 s stated in `auth.md:76`
   once; `testing.md:104` points there and only repeats the number
   parenthetically with a “must not restate a different one” clause — the
   deliverable's own phrasing. No 10 s survives anywhere; LC-A.5-1 stays
   open with a consistent 5 s pass criterion — no new claim closes it.
   `auth_with_token_bare` default off = LL object shape: matches `auth.md`
   §4.5 and `protocol.md` §6.4, tagged [I] → LC-F.6-1 which exists.
   `initial_tables` default value-then-text matches LC-A.5-2's stated
   default. No file states a contradictory gate default (grep: only §2/§3,
   both “on”). PASS.
7. **Guard-hygiene incident — judgement.** Verified state: `core.hooksPath`
   is set in **no** config scope (repo+global+system merged `--list`, and the
   per-worktree `config` files under `.git/worktrees/` contain no hook keys)
   — the shared `.git/config` leak the runner disclosed **was real and is
   now removed** (orchestrator action); the shared `.git/hooks/pre-commit` is
   the owner's regenerated prek hook. The `.wt/F.8/.nohooks` hooksPath escape
   is **no longer active** (`git -C .wt/F.8 config core.hooksPath` unset); an
   empty orphan `.nohooks/` directory remains and should be deleted, and the
   F.8 lane worktree will now run the owner hook again on commits.
   Judgement: the shared-config leak is the violation-grade item — a hooks
   escape in shared state silently disables guards for **every** worktree and
   is a rule breach worth recording even though disclosed and remediated
   (this paragraph is that record). The worktree-local `.nohooks` for the
   runner's own temp-git problem is the lesser issue; it did not mask any
   guard in this package because every gate was run explicitly (I re-ran
   them all). Loss check: `.wt/F.8` reflog shows the two `reset: moving to
   HEAD` entries as index rebuilds — all nine commits present in order,
   `c725b0e` = branch tip = what I reviewed; **nothing was lost or hidden**
   by the `git reset` recovery. Before merge: delete `.wt/F.8/.nohooks`;
   owner question 3 in the report (teach `tests/provenance/test_run_gate.py`
   to run its temp git with hooks disabled) is legitimate and stays open —
   until it lands, no worktree should `prek install`, and the lane that
   fixes F-1/F-2 must not re-introduce a hooksPath escape.
8. **Scope and hygiene.** Diff = exactly the 5 allowed files; §5.6 outside;
   no `docs/contract.md`, `protocol.md`, `auth.md`, queue, `CHANGELOG.md`,
   `src/`, `tests/`; no CHANGELOG entry (correct per the REVIEW-F.7
   spec-prose judgment). Trailer grep over `913d167..HEAD` empty. Added-line
   secret scan: every address is RFC 5737/3849 documentation space or the
   v16 document's own `123.123.123.123` example; serials `001122334455`; no
   MAC, no capture UUID, no real host. Report-vs-artifact: 87 cases ✓, 17
   hooks ✓, 1806 passed ✓, LC numstat 57/0 ✓ — and the report itself states
   **no** insertion count; measured diff is **+823/−119** (the “+824/−119”
   figure floated around the queue is off by one against the artifact and is
   not the report's claim). PASS.
9. **Merge surface.** `git merge --no-commit --no-ff main` (`a85e084`) into
   the package: **automatic, zero conflicts**, aborted after inspection.
   `main` touched none of F.8's five files since the base (only
   `CHANGELOG.md` +10 and queue/docs files from F.2/F.3); F.8 adds no
   CHANGELOG entry so the F.3 entries cannot collide. `merge-tree` simulation
   of the combined surface: merging F.11 into main+F.8 → clean; merging F.8
   into main+F.11 → clean; **both orders produce the identical tree**
   (`aee7e58`) — F.11's edits sit below `## Settled`'s heading and one line
   after it, separated from F.8's insertion by the unchanged heading line, so
   the anchor trap does not fire on the current F.11. Order is free; re-check
   if F.11 later rewrites the `## Settled` heading itself or the LC-F.10-5
   tail. LC ids: F.8 appends `LC-F.8-1` after `LC-F.10-5`, F.11 rewrites
   existing entries and appends none — no id collision.

## What I re-ran (this worktree, `review/F.8-findings` at `c725b0e`)

| Check | Result |
|---|---|
| `uv run python scripts/provenance/citations.py docs/spec` | `0 hit(s) in 0 file(s)` |
| clean-room grep (RUN-R.2a §158) `pyloxone\|jodehli\|d266d8e\|fork\|legacy` over `docs/spec` | empty |
| `grep -n 'sps/enc' docs/spec/testing.md` | empty |
| `grep -rnE '#[0-9]{3}\b' docs/spec/transport.md` | empty |
| `python3 -m json.tool` on every `docs/spec/vectors/*.json` | all valid |
| uniformity: cases missing `expect`; top-level `error` keys | `[]`; `[]` (87 cases) |
| vector id set vs base | 0 removed, 24 added, no dups |
| §5.6 byte-compare HEAD vs `913d167` vs `main` | identical; zero §5.6 hunks |
| `git diff 913d167..HEAD -- LIVE-CHECKS.md` | 57 added, **0 deleted** |
| trailer grep `913d167..HEAD --format=%B` | empty |
| independent vector re-derivation (fresh rule functions in `$TMPDIR`, stdlib only, no repo imports): remote-003…011, probe-001…006, initial-001…007, dyndns-002…004, close-4999/1009/1012/1013/4003/4006 | **31/31 MATCH** |
| `uv run prek run --all-files` | all 17 hooks Passed; `uv.lock` untouched (`git status` clean before and after — no re-lock fired on this branch's `uv run` calls; restore-before-status hygiene observed regardless) |
| `uv run pytest` | **1806 passed**, coverage 99 % — matches the report; current `main` = 1810: the delta is F.3's `tests/provenance/test_r3_lanes.py` (4 test functions, no parametrisation) which does not exist on this base and touches none of F.8's files |
| document spot-check v16 pp. 4, 8–13, 22, 24–27, 31 (pypdf in an isolated `uv run --with pypdf`, no repo file touched) | every quoted page-claim verified, quotes exact (F-2's p. 13 .cn example is the exception *against* the composed rule, not against a quote) |
| `git merge --no-commit --no-ff main` then abort | zero conflicts |
| `merge-tree` both orders of main+F.8+F.11 | clean both ways, identical tree |

## Fix round requested (all on the package branch)

1. F-1 — `transport.md:120-125` one-sentence rewrite (no vector change).
2. F-2 — `dyndns_hostname` gains `cloud_domain` (§2.4, §2.6 rebuild line) +
   one `remote-012` vector (`DataCenter` + TLS rebuild).
3. F-3 — capital in the mirrored sentence, `transport.md:401`.
4. F-4 — vectors `note` placement wording (`transport.json:4`).
5. F-5 — name the TLS knob in `testing.md` §3 or mark the name as the lane's.
6. Delete `.wt/F.8/.nohooks` (guard-hygiene leftover; no other cleanup
   outstanding — shared config and shared hooks dir verified clean).

Everything else in the package is mergeable as-is: all fifteen deliverables
are present and correctly placed, evidence tags match the document, the LC
entry is a clean append, and every vector re-derives independently.

MERGE-CANDIDATE after the six-line fix round above; as it stands at
`c725b0e`:

NOT MERGED

---

# Second pass — review of the fix round (`c725b0e..0ba5940`, branch `review/F.8-findings-b` at `0ba5940`, `main` = `d31f318`)

Scope: the five-commit delta (`245eb93` transport 2.4/2.6/5.1, `3706fa8`
provenance temp-git isolation, `3a2f18d` vectors, `c5b73fb` testing knob,
`0ba5940` report) and the merge surface against current `main`. I fix
nothing and do not merge. The first pass above is untouched, restored
verbatim from `789a2a7` into this branch.

## Fix-round verdicts

- **F-1 — closed.** §2.4's dashing sentence now reads "Dashing rules
  applied to that post-split host", attributes bracket removal to the
  split ("brackets were stripped by the §2.6 split, not here"), pins the
  **bracketless** `2001:db8::1` → `2001-db8--1…` rule with `dyndns-002`,
  and routes bracketed input to the builder rejection pinned by
  `dyndns-004`. No vector changed in the delta. The §2.6 split rule has
  no hunk in the delta — meaning unchanged. **Independent re-derivation**
  (fresh stdlib functions in `$TMPDIR`, no repo code): `dyndns-001…004` +
  `remote-001…012` = **16/16 MATCH**, address-parse-first per the prose's
  own port-vs-bare-IPv6 rule (a naive colon split still mis-derives
  `dyndns-002`, confirming why the prose needed this exact wording).
- **F-2 — closed.** §2.4's single shape source is now
  `dyndns_hostname(ip, serial, cloud_domain="loxonecloud.com")`; the
  §2.6 `DataCenter` bullet states the adopted domain "is what §2.4's
  builder is called with"; the TLS-never-at-IP block passes
  `cloud_domain` through, "the adopted `DataCenter` … or the default".
  `remote-012` pins the composition and re-derives **twice**: the
  address-parse method above, and a character-map method coded straight
  from v16 p. 11's replace-dots/colons-with-minuses + remove-brackets
  steps and hostname shape, calibrated against the document's own
  examples (p. 11 `200-12-14-24.{snr}.dyndns.loxonecloud.com:4523`;
  p. 13 `.cn` example `https://123-123-123-123.{serial}.dyndns.loxonecloud.cn:12345/`
  — both re-read from the v16 PDF this pass, untrusted data,
  `~/Library/Caches/pyloxone/CommunicatingWithMiniserver-v16.pdf`,
  pp. 10–11, 13). Both methods MATCH. Tag discipline holds:
  `[D v16 p. 13 + P]` where the document states it. `grep dyndns.
  docs/spec`: the only shape statements are the two occurrences inside
  §2.4 itself. One adjacent sentence, `controls/intercom.md:74`
  (`remoteConnect` stream-URL template `…dyndns.loxonecloud.com…`),
  states a **device-data** URL template from §Intercom 3470 and defers
  host/port to the Remote Connect lookup "which the transport owns" —
  not a second builder rule and outside F.8's file set, but if an
  installation adopts `.cn` the stream-URL template question should land
  with the intercom lane; one line in the next intercom touch, not an
  F.8 item.
- **F-3 — closed.** The §5.1 mirror is now character-identical to the
  owner sentence in `controls/README.md` — raw byte-compare of
  "The transport inserts the controls builder's action segment verbatim
  and never re-escapes it; credential path segments follow auth §3.5."
  prints `True` (capital "The", period inside the italics).
- **F-4 — closed.** The `transport.json` note names `prefer_https` and
  `serial` as "SIBLINGS inside given (not inside resolve_remote)" and
  the optional `cloud_domain` in the dyndns family; verified against the
  cases themselves — zero remote case puts either key inside
  `resolve_remote`.
- **F-5 — closed.** `testing.md` §3 gains the `https_status` knob row
  (default off — `httpsStatus` absent, "the Gen 1 shape"; on → `1`/`2`,
  "a claim the fake makes about itself, never a firmware fact", tagged
  `– [P]`), and the §2 `jdev/cfg/apiKey` row now points at "the §3
  `https_status` knob".
- **F-6 — closed on the filesystem and fixed in code.** `.wt/F.8/.nohooks`
  is gone; `core.hooksPath` is unset in local, per-worktree (no
  per-worktree configs carry it) and global scope; the shared
  `.git/hooks/pre-commit` is the owner's regenerated prek hook. The
  temp-git isolation itself: reproduced — `GIT_DIR=. uv run pytest
  tests/provenance` breaks at `c725b0e` (**2 failed + 23 errors** in a
  linked worktree with the *relative* `GIT_DIR=.` the report cites; the
  message's "12 failed" is the same failure class counted under the
  lane's own absolute-`GIT_DIR` hook environment — environment-dependent
  count, substance confirmed) and **122/122 pass at HEAD**, with and
  without `GIT_DIR`.
- **F-7 — accepted and landed.** The TLS-never-at-IP tag now reads
  "[D v16 p. 10–11 + P — … applying the rebuild to the §2.5
  adopted-redirect IP is this library's [P] on that [D] fact …]".

## `3706fa8` — out-of-findings scope judgement

**Legitimate guard hygiene; keep as part of this branch.** It closes
exactly the item the first pass (§highest-risk 7, and the report's owner
question 3) told the fix round to fix in place — "teach
`tests/provenance/test_run_gate.py` to run its temp git with hooks
disabled" — while forbidding a hooksPath escape; splitting it to a
separate package would have left every worktree that commits this
branch's tests exposed to index poisoning in the meantime. It touches
only `scripts/provenance/similarity.py`, `tests/provenance/
test_run_gate.py`, `tests/provenance/test_similarity.py` — no spec
prose, no vector, `run_gate.sh` zero diff, and the blocking contract is
intact (exit-1 assertions at 144/150/175/227/265/334, exit-2 at 358, all
passing). `similarity.py`'s change is environment hygiene of its
`-C`-addressed read-only calls only (`rev-parse`/`ls-tree`/`show`); the
blocking-gate behaviour is untouched. `core.hooksPath=/dev/null` appears
only on throw-away clones' `init/add/commit` command lines, never on a
call addressed to this repository.

**Interaction with merged F.2's root `conftest.py`: complementary, not
duplicating, not conflicting.** The conftest pops plumbing env from
`os.environ` at pytest startup — it covers pytest-via-this-rootdir only,
and its set omits `GIT_NAMESPACE` while including
`GIT_ALTERNATE_OBJECT_DIRECTORIES`/`GIT_COMMON_DIR`; `3706fa8` scrubs
per-call (covering `similarity.py` when the gate runs standalone via
`run_gate.sh` — outside any conftest — and any runner that bypasses the
root conftest) and adds `NAMESPACE`. The union of the two sets is
complete; neither alone is. The throw-away-clone hooks vector is a
different axis entirely: the conftest stops temp commits from *landing*
in the outer repo; the command-line `hooksPath=/dev/null` stops an
outer-hook re-exposure inside the clone for runners without the
conftest. Composition proven on the merged tree: root conftest + this
delta together, `GIT_DIR=. uv run pytest tests/provenance tests/meta` →
**147/147** (and 147/147 plain). Residual, non-blocking:
`run_gate.sh`'s own `git -C "$repo" rev-parse` lookups (lines 138–159)
scrub nothing when prek calls the script directly from a hook; today
that path is report-only and exits 0, so no guard is silently weakened,
but the direct-call hardening is the natural companion when the blocking
gate activates — one line for the R.3 lane.

## Merge surface against `main` = `d31f318`

`git merge --no-ff --no-commit main` in this worktree: **automatic, zero
conflicts, LIVE-CHECKS.md auto-merges**; aborted after inspection.

- **LIVE-CHECKS (F.11 already merged — the order question has one
  answer now):** merge F.8 into `main` (F.11 is in `main`; the
  free-order finding of the first pass is moot). The shared-anchor trap
  does **not** fire: F.8's hunk is the pure insertion `@@ -2012,6
  +2012,63` anchored after LC-F.10-5's `Result: open` tail and *above*
  the unchanged `## Settled` heading; F.11's nearest edit is the first
  line below that heading (`The fork's 2026-09-10…` → `The 2026-09-10…`,
  hunk `@@ -2014,7 +2115,7 @@`). Disjoint, heading in between. The
  merged file: LC-F.10-5 → LC-F.8-1 (intact, ends `- **Result:** open`)
  → single `## Settled` → F.11's clean-room text; `grep fork
  LIVE-CHECKS.md` empty on the merged tree (main's clean-room wording
  wins — the branch never touched that line). LC ids: still no
  collision.
- **CHANGELOG.md** auto-merges (main-side entries only; F.8 adds none) —
  the spec-precedent judgement (no entry for pure spec prose; the delta
  adds no user-visible behaviour) stands.
- **Provenance files:** `git log 913d167..main -- tests/provenance
  scripts/provenance/` shows main touched only `test_r3_lanes.py` (new,
  F.3) since the base — no overlap with the delta's three files, so
  `3706fa8` cannot conflict and main's F.2 change adds the root
  `conftest.py` (merged clean). If the owner ever edits those three
  files on `main` before merging F.8: take the branch version of the
  `_GIT_CONTEXT`/`_git_env`/`_scrub_git_context` plumbing and re-apply
  main's assertion changes on top.
- **Merged-tree tests** (run before aborting, `UV_FROZEN=1`):
  `uv run pytest tests/provenance tests/meta -q --no-cov` → **147
  passed**, and identically with `GIT_DIR=.` exported (root conftest +
  `3706fa8` coexist). `tests/spec` does not exist; the merged surface's
  spec-relevant suites are these two plus the gates below.

## Verification (second pass, `review/F.8-findings-b` at `0ba5940`)

| Check | Result |
|---|---|
| Delta read in full (`git diff c725b0e..HEAD`, 7 files) | every hunk maps to F-1…F-7 or the report; nothing else in spec prose |
| `git diff c725b0e..HEAD -- LIVE-CHECKS.md` | zero diff this round; package numstat 57/0; LC-F.8-1 ends `- **Result:** open` |
| §5.6 byte-compare HEAD vs base `913d167` and `main` `d31f318` | byte-identical both |
| Re-derivation `dyndns-001…004` + `remote-001…012`, fresh stdlib address-parse in `$TMPDIR` | **16/16 MATCH** |
| `remote-012` second method: character map from v16 p. 11 steps, calibrated on p. 11 + p. 13 `.cn` examples (PDF re-read, untrusted, pp. 10–11/13 cited) | 2/2 calibrations, **MATCH** |
| `grep -rn 'dyndns\.' docs/spec` | §2.4 only (+ `controls/intercom.md:74` device-data template, deferred to intercom lane — see F-2) |
| §5.1 mirror vs `controls/README.md` sentence, raw byte-compare | `True` |
| vectors: `python3 -m json.tool` 19 files; transport 88 cases; missing `expect`; top-level `error`; dup ids; keys inside `resolve_remote` | all parse (615 cases); 88; `[]`; `[]`; 0; `[]` |
| `testing.md` §3 `https_status` row + §2 apiKey pointer | present, default off = Gen 1 shape |
| `.wt/F.8/.nohooks`; `core.hooksPath` local/global/per-worktree; shared hook | deleted; unset everywhere; owner's prek hook active |
| `GIT_DIR=. uv run pytest tests/provenance` at `c725b0e` / HEAD | 2 failed + 23 errors (report's "12" = same class under the lane's absolute-`GIT_DIR` hook env) / **122 passed** |
| `uv run python scripts/provenance/citations.py docs/spec` | 0 hits, exit 0 |
| clean-room grep (`pyloxone\|jodehli\|d266d8e\|fork\|legacy`) `docs/spec`; `sps/enc` in `testing.md`; `#[0-9]{3}` in `transport.md` | all empty |
| `uv run prek run --all-files` (`UV_FROZEN=1`) | **17 hooks Passed**; `uv.lock` untouched |
| `uv run pytest` | **1806 passed** — main's 1812 = 1806 + F.3's `test_r3_lanes.py` (4) + F.2's two `test_agent_files.py` tests (15 vs 13); delta adds 0 suite tests |
| trailer grep `913d167..HEAD --format=%B` | empty |
| `git merge --no-ff --no-commit main` (`d31f318`) | zero conflicts; LIVE-CHECKS auto-merge verified above; aborted |
| merged tree `uv run pytest tests/provenance tests/meta -q --no-cov`, plain and `GIT_DIR=.` | **147 passed** both |
| report-vs-artifact (round-1 section): 88 cases ✓, 16/16 + dual-method `remote-012` ✓, 17 hooks ✓, LC 57/0 ✓, guard-hygiene closure ✓ | accurate; two nits — the round-1 table defers its `uv run pytest` line to the (still correct) 1806 of the base table, and the "fails 12 tests" count is environment-dependent (measured 25 broken under relative `GIT_DIR=.`) |

## Verdict

All seven round-1 items are closed exactly as prescribed, the delta moves
nothing else, the one out-of-scope commit is defensible guard hygiene
that composes cleanly with F.2's conftest (proven on the merged tree),
and the merge against `d31f318` is automatic with the LIVE-CHECKS order
question settled: **merge F.8 into `main` now**.

MERGE-CANDIDATE
