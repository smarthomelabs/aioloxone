# The `aioloxone` command line

A read-only tool for looking at a Miniserver from a terminal, and for
recording an anonymised corpus entry. **No subcommand sends a control
command** (`io`/`ios`), and the parser has no subcommand that could.

```text
aioloxone {raw,pretty,web,info,discover,record} [options]
python -m aioloxone …          # the same, without the console script
```

## Credentials

The password is never an argument (argv is visible in `ps`): it comes from
`LOXONE_PASSWORD`, or the CLI prompts for it on a terminal. The user comes
from `--username` or `LOXONE_USERNAME`. Use a read-only Miniserver user.

## Connection options

| Option | Meaning |
|---|---|
| `--host` | Miniserver name or IP, without scheme |
| `--port` | HTTP(S) port; default 80, or 443 with `--tls` |
| `--username` | Miniserver user (default `$LOXONE_USERNAME`) |
| `--tls` / `--no-tls` | force HTTPS/WSS, or plain; default: the Miniserver's probe decides |
| `--verify` / `--no-verify` | verify the TLS certificate (default), or accept a self-signed one |

[P] For TLS, set `--host` to a hostname covered by the certificate.
The CLI has no serial option. `--tls --host <ip>` raises
`tls-target-no-serial` even with `--no-verify`. Automatic TLS upgrades
at an IP also require a serial.
See [migrating direct TLS connections](transport.md#migrating-direct-tls-connections).

Every subcommand that logs in removes its token from the Miniserver
(`killtoken`) when it ends, on success and on error alike: the CLI never
stores a token, so a token it left behind would be orphaned.

## Subcommands

| Subcommand | What it prints | Own options |
|---|---|---|
| `raw` | every state update and event, one per line | `--uuid` (repeatable), `--format json\|text`, `--duration` (default: until Ctrl-C) |
| `pretty` | the room → control → state tree with current values, once | `--uuid`, `--format text\|json` |
| `web` | the same tree, refreshed every 2 s, on `http://127.0.0.1:<port>/` | `--uuid`, `--web-port` (default 8099), `--duration` |
| `info` | firmware, generation, counts; `msInfo` with personal fields `[redacted]` | `--format text\|json` |
| `discover` | `ip:port` (and MAC) of the first Miniserver answering the LoxLIVE probe; exit 3 when none answers (2 is a usage error) | `--timeout` (default 2 s), `--format text\|json` |
| `record` | writes an anonymised, redacted corpus entry (below) | `--duration` (default 600 s), `--out` |

`--uuid` takes a control uuid (all its states and sub-controls), a
`uuidAction`, or a state uuid.

## What is never shown

* **NFC credentials.** The NFC Code Touch's `lastcode`, `lasttag` and
  `events` (and the rest of the structure's credential row) show
  `[redacted]` in every format, in `raw`, `pretty` and `web` alike.
* **Tokens.** A token event is printed through the redaction hook.
* **Your project in `info`.** Serial, names, URLs and location read
  `[redacted]`. (`pretty`, `raw` and `web` do show your own room and
  control names: they are for your own terminal.)

## The web view

`aioloxone web` binds `127.0.0.1` only — there is no option to bind another
address — and answers `400` to any request whose `Host` header is not
`localhost`, `127.0.0.1` or `[::1]` (with the bound port, or none). That
stops a DNS-rebinding page from reading the tree through your browser.

## Discovery

`aioloxone discover` broadcasts the LoxLIVE probe (one zero byte to UDP
`255.255.255.255:7070`) and listens on UDP 7071. It is best-effort: Docker
bridge networking, Wi-Fi client isolation or a VLAN boundary drop the
broadcast, and the probe then reports nothing. The reply format is open live
check `LC-A.15-1` (formerly F#20). The library API is
`aioloxone.discovery.discover(timeout)` and `parse_discovery_response`.

## Recording a corpus entry

```bash
export LOXONE_PASSWORD=…   # never committed, never on the command line
aioloxone record --host <miniserver> --port <port> --username <user> \
    --duration 600 --out <outside-repository>/<entry-name>
```

Choose a private destination. The recorder creates each payload exclusively
with mode `0600` and writes `meta.json` last. On platforms without
`fchmod`, access also depends on the directory's permissions. If a file
already exists, recording stops and leaves that file intact.

The recorder connects read-only, keeps the event stream from
`enablebinstatusupdate` on, and writes `meta.json`, `structure.json` and
`frames.jsonl` (`docs/corpus.md`). Nothing raw touches the disk:

1. the structure and every kept frame pass the anonymiser
   (`aioloxone.anonymise`): uuids remapped in their Loxone shape, names
   (in any case, from two characters), serial, MAC, IPs, URLs, hosts,
   phone numbers and e-mail addresses replaced; the structure is walked by
   a schema of the structure spec — a key the spec does not describe at that
   place is removed with its value (unknown and untyped sections included),
   a value is kept only in its documented kind (a number in its documented
   range, a protocol word from its documented set, a custom icon
   `Icons/<uuid>.png`), a state name only when the controls spec documents it
   for the control's type, and control `details` blocks are left out; the
   values of undocumented states read `0` or a pseudonym, text states of
   documented ones are kept only when they are a measurement (a number with
   an allowed unit, or a clock time), and coordinate-shaped text (`51.0543`,
   `0013,1275`, `51°3'N`, `53.26; 0.00`) is replaced everywhere; location states (`sunrise`, `sunset`, `miniserverTime`, the
   sun's position, day length, a time-zone offset, in any spelling) read `0`;
   the weather forecast is kept (owner ruling 2026-12-06); NFC
   credential records are dropped and the NFC reader's codes and history
   and an intercom's address always replaced;
2. every payload then passes the one redaction hook (CG-3, owner ruling
   2026-11-01): personal fields read `[redacted]` and control `details`
   blocks are left out — there is no flag that turns either step off;
3. the anonymiser's self-check scans everything for any original value,
   and for anything *shaped* like an address, a MAC, a serial, a phone
   number, an e-mail address, a coordinate or a long digit run that is not a
   pseudonym, validates the structure against the same schema and checks
   that every location state and every undocumented state reads `0`, and
   refuses to write when anything survived.

Text replies from the Miniserver (every identifier-0 message, whatever
websocket type carried its body), encrypted or hashed commands and files are
not recorded; their counts go into `meta.json`'s notes. The anonymiser seed
is drawn at random unless `AIOLOXONE_RECORD_SEED` sets it (keep it secret:
it keys every pseudonym).

The anonymiser is a best-effort local tool: keep the entry outside any clone,
review it with [`scripts/record-checklist.md`](../scripts/record-checklist.md)
before voluntary sharing, and never commit a hardware recording — the corpus
of this repository is synthetic only (owner decision 2026-12-06).
