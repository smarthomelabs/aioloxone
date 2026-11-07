# Proposed owner patches — delivery area (owner ruling 2026-11-04)

The owner ruled (verbatim):

> Option 4: do not use ALLOW_PROTECTED_EDIT. Deliver every new owner patch (23, 20,
> 21, 22/22i) as a committed file under docs/provenance/proposed-patches/ (not
> owner-only) on the package's branch, reviewed and merged normally. Do not add or
> edit anything under docs/provenance/owner-patches/. Each package's README/report
> names the patch, its sha256, the base it was generated against, and the apply
> order. When the owner applies a patch, the owner moves it into owner-patches/ in
> the same commit. Note this convention in H-QUEUE.md and the owner-patches README
> is not yours to edit — put the note in proposed-patches/README.md.

Rules that follow from the ruling:

- A package that changes protected files (`scripts/guard/**`, `.claude/**`,
  `opencode.json`, `.opencode/**`, `.pre-commit-config.yaml`, `scripts/provenance/**`,
  `scripts/r3/**`, `docs/provenance/interface/**`, …) delivers the change as a patch
  file **committed under this directory** on its own branch; the branch is reviewed
  and merged normally. The patch is never applied by an agent.
- Nothing is ever added to or edited under `docs/provenance/owner-patches/`; that
  directory stays owner-only. **When the owner applies a patch, the owner moves the
  file into `owner-patches/` in the same commit** (and adds its README row there).
- `ALLOW_PROTECTED_EDIT` is not used by agents — the switch is a human act
  (`scripts/guard/protected-paths.txt` header).
- Every patch is named in its package's report (`docs/rework/reports/WP-<ID>.md`)
  with its sha256, the base commit it was generated against (where
  `git apply --check` passes), and its place in the apply order.
- The table below is maintained by the orchestrator on `main` as patches merge;
  package branches do not edit this README.

## Landed proposed patches

| # | patch | package | sha256 | base | apply order |
|---|---|---|---|---|---|
| 20 | `20-r3-lane-repository-sandbox.patch` | WP-H.2 (merged `32a1418`, report `docs/rework/reports/WP-H.2.md`) | `45accaf36f9b58d738d741405a88051309d55f227e6794c6f30650165eb63b75` | applies clean on `main` from its merge tip (plain `git apply` proven on `63599d4`) | after `17`; regenerate `-3` if drifted; mirror `scripts/guard` bytes to the integration + regenerate both `PARITY.sha256` |
| 23 | `23-interface-snapshot-cg-g10-ruling.patch` | WP-H.1 (merged `0ea650c`, report `docs/rework/reports/WP-H.1.md`) | `b17772f03a1b020fe14f7ae6e30949fd5c4050a7d35ad58118d0e50f1a9fcb05` | applies clean on `main` at its merge tip `0ea650c` (checked again at `git apply --check`) | after `18`, before the R.3 window; independent of 20/21/22 |
| 21 | `21-r3-false-positives.patch` | WP-H.4 (merged `4aa7c05`, report `docs/rework/reports/WP-H.4.md`) | `c0c7641f4da5dcf120ec830327e6339db53d5aa1512e811b22b03e9e0b9867ce` (re-rolled at review round 2; supersedes `4b3df018…` which deleted patch 17's G-8 `file://` denial) | applies clean with 17+20 applied at its merge tip `cdb1c4a` (chain `17→20→21→24` check+apply proven twice in scratch clones) | after `17` and `20`, before `24`; moves `scripts/guard/_policy.py` + `guard_paths.sh` bytes and regenerates `PARITY.sha256` in-patch — mirror `scripts/guard` bytes to the integration + regenerate both `PARITY.sha256` |
| 24 | `24-r3-dispatch-lane-verification.patch` | WP-H.4 (merged `4aa7c05`, report `docs/rework/reports/WP-H.4.md`) | `89dc1c83eb6e3fcc402826639fa871d1dd6ce0bfd9d2becd7bf096321d539cd9` | applies clean on the chain after `17`, `20`, `21` (proven on `cdb1c4a` in scratch) | after `20` and `21`; touches only `scripts/r3/dispatch.sh`; no guard bytes, no PARITY duty |
| 25 | `25-r3-gate-outside-the-lane.patch` | WP-H.3 (merged `fa38973`, report `docs/rework/reports/WP-H.3.md` §6) | `206118790bd26a86d0336c0f13111f12aa17911ba38c928290d4eba596efde11` | applies clean on the chain after `17`, `20`, `21`, `24` (full-chain check+apply + `--reverse --check` byte-exact proven twice in scratch); reduced chain `20 → 24 → 25` also clean, so independent of `17`/`21` | after `24`; touches only `scripts/r3/gate.sh`, `scripts/r3/dispatch.sh` (composes with 24's verify block, byte-identical across it), `scripts/provenance/run_gate.sh`; no guard bytes, no PARITY duty |
| 22 | `22-guard-defence-in-depth.patch` | WP-H.5 (merged `f0921a5`, report `docs/rework/reports/WP-H.5.md` incl. round-2 closure) | `971759d7f65dcf2a04f1357e18061f3ff9afedf6b4c5c2dba3bde18b2a28a2cb` (re-rolled at review round 2 for the mis-pinned A-10 rows; supersedes `6ef26752…`) | applies clean on the chain after `17`, `20`, `21`, `24` (round-trip + PARITY 12/12 + `diff -r` tree identity proven twice in scratch) | after `24`; moves `scripts/guard/**` bytes and regenerates `PARITY.sha256` in-patch — mirror `scripts/guard` bytes to the integration + regenerate both `PARITY.sha256` (use `22i`) |
| 22i | `22i-guard-defence-in-depth.patch` | WP-H.5 (integration mirror, delivered in the library per the owner ruling; owner applies in `ha-loxone-miniserver`) | `8736cf5ef73c695fb03adf68c926df8224a33d2049d1319c67b10191fdfaa01b` (not re-rolled at round 2 — the re-roll moved no guard bytes; verified still byte-identical post-apply) | applies standalone on integration `main` `5756ec5` (combines the guard bytes of 17+20+21+22; proven on a fresh clone) | after library `22`; post-apply `scripts/guard/**` + `guard.ts` byte-identical to library post-`22`, integration parity 12/12 |
| 26 | `26-gitleaks-loxone-state-uuids.patch` | R.3 wave 0 follow-up (orchestrator, 2026-11-07) | `60dfbd5a63787c1fc51c9eedf4065f7020e5961c5f1f74aab8e96513436ccf11` | applies clean on `main` `80caefd` **after `owner-patches/12b-gitleaks-history-allowlists.patch`** (12b is not yet applied; checked `git apply 12b && git apply --check 26`) | apply `12b` then `26`, before `r3/integration` merges wave 0: the new `synthetic-house.json` carries invented NFC state uuids (covered by 12b) and a `keyPadAuthType` state uuid the generic api-key rule flags (covered by 26, which allows only the 8-4-4-16 Loxone object-id shape on a single `"name": "uuid"` line; a non-uuid value under the same name still reports, tested) |
| 27 | `27-r3-protocol-allowlist.patch` | R.3 lane `protocol` review (orchestrator + Opus reviewer, 2026-11-07; review in the lane report round 2) | `2e9ec6806332fc20889a1995800531aca8db8b66e6958bc3e3366f53002bbb71` | applies clean on `main` `37ce24c` | any time before the `protocol` lane's re-gate; adds 16 `scripts/provenance/allowlist.toml` entries for spec-forced overlap (the §6.9 auth word set, interface import lists, contract field maps, pytest boilerplate); each entry proven necessary (dropping one re-flags a lane file) and no file outside the lane changes flagged status |
| 28 | `28-r3-gate-clean-files.patch` | R.3 lane `contract` review (Opus reviewer, 2026-11-07; `/tmp` review notes summarised in the contract lane report round 2) | `5bd75da822329057f8d7a223e62ae31ef249ea4979aa88361c0a1af34bb621fd` | applies clean on `main` `e645831` | before the `contract` re-gate; `similarity.py --clean-baseline REV` (passed by `run_gate.sh` to the prerewrite scan only): a file the pin's own `AUDIT.md` classes Clean is judged only on windows touching lines changed since its pin version, windows its own pin version already produced count as inherited, and the pin's Clean files leave the prerewrite corpus (Ported/Exposed fingerprints stay). 9 new tests fail without it and pass with it; reproduced on the contract lane: prerewrite flags 5 → 2 (the 2 left are spec-forced, allowlist patch 29) |
| 30 | `30-r3-auth-allowlist.patch` | R.3 lane `auth` review (Opus reviewer, 2026-11-07) | `b1ca8ceab13784407b7df7bd6fa2ce501dcf97ef71599433eebb3b4e9eb7c442` | applies clean on `main` `c7216b7` | before the `auth` re-gate; 9 `allowlist.toml` entries for spec-forced spans (command builders pinned by `commands.pyi`, `Token.to_data` field map, `cryptography` AES-CBC calling convention, pinned import lists, DER SPKI test call); each proven necessary; no file outside the lane changes flagged status; the one DERIVED span (`commands.text_input_value`) goes back to the lane. Textually appends at the end of the file like the future patch 29: whichever lands second is re-appended |
| 31 | `31-guard-home-spellings.patch` | CI applied-world fix (Opus agent, 2026-11-07) | `01f421acbab24a0317f7d4982a7791f94199dd511dff7adf795dc3c2f70b744b` | applies clean on library `main` `e3455ec` **and unchanged on integration `main`** (same `scripts/guard` bytes; checked with `git apply --check` in both) | any time; the guard's `ALLOWED_TEXT` recognised the home only as `~`, `$HOME` or `/Users/<name>`, so on Linux (`/home/runner`) the documented PDF cache read was denied while `expand()` allowed it. Adds `_home_spellings()` (also the literal `$HOME` value), regenerates the `_policy.py` line of `PARITY.sha256`. Apply the same file in ha-loxone-miniserver so both PARITY files stay equal; `tests/r3/test_guard_patch21_false_positives.py::test_the_cache_directory_spelled_from_the_absolute_home_is_a_clean_input` un-skips by itself |
