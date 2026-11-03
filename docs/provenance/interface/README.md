# Interface snapshot (pre-R.3)

One `.pyi` per module that a WP-R R.3 lane rebuilds — the public
interface that RUN-R.3 and CG-5 make binding, captured before any body
is deleted and kept here instead of in git-ignored scratch (finding
L-10).

**This is interface only.** It lists which names exist, what they take,
and what they return. It carries no bodies, no docstrings and no
private names, and it is not a specification: the behaviour comes from
`docs/spec/`. Read it to know what must not be renamed or removed —
`python scripts/provenance/interface_check.py <module>` checks a
rebuilt module against it, and `similarity.py --mask-interface` uses it
to hide these same signatures from the pre-rewrite scan so keeping the
interface is not mistaken for copying the body (finding L-1).

## How it was generated

Commit `cdcfdce` (the pre-R.3 tree), from the repository root:

```
uv run python scripts/provenance/interface_snapshot.py --write
```

`stubgen` output, unedited, one file per module. Regenerate it only
when a contract ruling changes a public signature; the diff of that
regeneration is the review of the ruling.

## Modules

- `aioloxone/__init__.py`
- `aioloxone/contract.py`
- `aioloxone/controls/__init__.py`
- `aioloxone/controls/_shared.py`
- `aioloxone/controls/climate.py`
- `aioloxone/controls/daytimer.py`
- `aioloxone/controls/energy.py`
- `aioloxone/controls/inputs.py`
- `aioloxone/controls/intercom.py`
- `aioloxone/controls/lighting.py`
- `aioloxone/controls/media.py`
- `aioloxone/controls/security.py`
- `aioloxone/controls/shading.py`
- `aioloxone/controls/system.py`
- `aioloxone/controls/weather.py`
- `aioloxone/errors.py`
- `aioloxone/protocol/__init__.py`
- `aioloxone/protocol/auth.py`
- `aioloxone/protocol/commands.py`
- `aioloxone/protocol/const.py`
- `aioloxone/protocol/crypto.py`
- `aioloxone/protocol/framing.py`
- `aioloxone/protocol/ll.py`
- `aioloxone/protocol/messages.py`
- `aioloxone/protocol/tables.py`
- `aioloxone/protocol/timebase.py`
- `aioloxone/structure/__init__.py`
- `aioloxone/structure/diff.py`
- `aioloxone/structure/firmware.py`
- `aioloxone/structure/index.py`
- `aioloxone/structure/locks.py`
- `aioloxone/structure/model.py`
- `aioloxone/structure/parse.py`
- `aioloxone/structure/units.py`
- `aioloxone/testing/__init__.py`
- `aioloxone/testing/corpus.py`
- `aioloxone/testing/encoding.py`
- `aioloxone/testing/pytest_plugin.py`
- `aioloxone/testing/replay.py`
- `aioloxone/testing/server.py`
- `aioloxone/testing/structures.py`

`transport/` and `cli/` are absent on purpose: no R.3 lane rebuilds
them (they arrive in A.6/A.7 and A.15, written under the clean-room
rules), so there is no derived interface to preserve there.
