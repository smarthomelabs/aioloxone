# Checklist: reviewing a recording before it is committed

`aioloxone record` anonymises and redacts every payload before it touches the
disk, and refuses to write when its self-check finds an original value. This
checklist is the human second look. Run it on the `git diff` of the new entry
directory **before** `git add`. If any box cannot be ticked, delete the entry
and record again; never hand-edit a recording to fix it.

## 1. What the recorder printed

- [ ] The run ended with `wrote …/meta.json`, `structure.json`, `frames.jsonl`
      and no `AnonymiserLeakError`.
- [ ] The `anonymised:` and `dropped:` lines show counts only — no names, no
      addresses. (`dropped` normally lists `text_replies` and `commands`.)

## 2. `meta.json`

- [ ] `"source": "recorded"`, `"evidence": "O"`.
- [ ] `firmware` is the Miniserver's firmware text and `generation` one of
      `gen1`, `gen2`, `go`, `compact`.
- [ ] `date` is the capture date; `redaction` is
      `{"tool": "aioloxone.anonymise", "version": "<n>"}`.
- [ ] `notes` names the duration and counts only.

## 3. `structure.json` — search it, do not skim it

Search the diff for each of these; every hit is a reason to stop:

- [ ] your house, project, Miniserver or street name, your town;
- [ ] any room, category, control or operating-mode name you recognise
      (they must read `[redacted]`, `Room …`, `Control …`, `Mode …`);
- [ ] your user names or e-mail addresses;
- [ ] your serial or MAC in any spelling (`504F94…`, `50:4F:94:…`,
      lower case) — the entry's serial must be a synthetic value;
- [ ] any IP address of your network (`192.168.`, `10.`, `172.16–31.`); only
      `192.0.2.x` documentation addresses may appear;
- [ ] any host name, `loxonecloud.com` address or URL other than
      `….example.invalid`;
- [ ] coordinates other than `0`;
- [ ] `msInfo` fields `serialNr`, `projectName`, `msName`, `location`,
      `localUrl`, `remoteUrl` and `currentUser.name`: each is `[redacted]`.
- [ ] Controls carry no `details` block (the redaction hook leaves it out).
- [ ] The uuids are remapped: compare one uuid you know from Loxone Config —
      it must not appear. The last block of a remapped uuid may start
      `ffff504f94…`; the six digits after that must not be your MAC's.

## 4. `frames.jsonl`

- [ ] Only `"dir": "in"` binary frames and `"dir": "out"` lines that read
      exactly `keepalive` or `jdev/sps/enablebinstatusupdate`.
- [ ] No `"kind": "text"` line from the Miniserver (`"dir": "in"`).
- [ ] No NFC code or tag: the reader's `lastcode`, `lasttag` and `events`
      records are dropped by the anonymiser. Decode one text table if in
      doubt (`uv run python -c "from aioloxone.testing import load_corpus,
      to_expected; …"`) and check no reader state uuid appears.
- [ ] Text states read as numbers with short units or `Text …` pseudonyms,
      never as a sentence you recognise.

## 5. Validation and commit

- [ ] `uv run pytest tests/test_corpus_schema.py` passes with the entry in
      place.
- [ ] The entry replays: `uv run pytest tests/cli/test_record.py` still
      passes (it does not read your entry, but proves the recorder you used).
- [ ] Commit the entry on its own, without a work-package change, with the
      evidence tag and firmware in the message, for example:
      `corpus: house recording (O, fw 17.2.8.28, gen1)`.
- [ ] Nothing else from the recording (a shell history line with the
      password, a scratch copy) is left anywhere in the repository.
