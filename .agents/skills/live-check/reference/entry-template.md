# `LIVE-CHECKS.md` entry template

`LIVE-CHECKS.md` has these sections, in order: an intro with the debug-logging snippet and
the read-only watch command, **Blocking** (entries that send commands to hardware),
**Non-blocking** (correctness of detail), **Regression sweep** (user-visible symptoms to
confirm after a release), **Resolved** (entries with an outcome heading, newest first).

Copy this block, fill every line, keep the bold labels.

```markdown
### LC-<n>. <Control type>: <the question in a few words> (<finding id or issue>)

- **Helper:** `<function_name>` in `<path/to/module.py>`
- **Tests that depend on it:** `<tests/path.py::test_name>` (marked `unverified (LC-<n>)`)
- **The doubt:** <what the code assumes, and why it is a guess. Name the evidence tag:
  [I] inferred / [X] other implementation / [R] Config binary / [D] documented but
  contradicted. One short paragraph.>
- **Observe first (read-only):** <what to watch, e.g. "watch the control's `armed` and
  `disabledMove` states while you arm it from the Loxone app", and which values to note.>
- **Test (owner runs it):** <numbered steps. Each write names the exact command or HA action,
  and the state to read back afterwards. Never a step that relies on the reply code.>
- **Pass:** <the observed state values that confirm the helper.>
- **Fail:** <the observed values that refute it, and the one-line change to the helper.>
- **Why it matters:** <user-visible consequence of a wrong guess: security, a moving
  part, wrong energy data, cosmetic.>
- **Result:** open
```

When the owner reports back, replace `**Result:** open` with:

```markdown
- **Result (<YYYY-MM-DD>, <Gen 1|Gen 2|Go|Compact>, fw <x.y.z.w>, run by <handle>):**
  <raw observation, redacted: state names and values before/after, e.g.
  `on/0 -> armed=1, disabledMove=1`. Then the conclusion in one sentence.>
```

Then move the entry under **Resolved** with a heading
`## CONFIRMED|RESOLVED|CONFIRMED NEGATIVE|INCONCLUSIVE <date>: <title>`.

## Rules for the text

- Write the doubt so someone without the code can run the test from the Loxone app alone.
- One question per entry. Split compound doubts.
- No IPs, hostnames, serials, MACs, user names, room or project names, tokens or codes.
  Use "the Alarm block", "a 50–100 % dimmer circuit".
- Record the firmware and Miniserver generation: a result holds for that pair only.
- A negative or inconclusive result is recorded as carefully as a positive one.
