# WP-F.8: Transport and test-kit spec fixes — fake route, defaults, cloud resolution, close policy

| | |
|---|---|
| Repository | `aioloxone` |
| Branch | `wp/F.8-transport-and-test-kit` off `main` |
| Depends on | WP-F.6 (S-1 framing rule) and WP-F.7 (S-14/S-16 key and encryption table) merged — this package cites their final wording |
| Runs in parallel with | WP-F.9, WP-F.10, WP-F.11; R.3 wave 1 lanes (`protocol`, `auth`, `structure`, `contract`) |
| Size | M (≈ 1.5 days) |
| Blocking | **Must merge before R.3 lane `testing` starts** (wave 2). Also before WP-A.6/A.7 run |

```
R=~/github/aioloxone
git -C $R fetch --all --prune
git -C $R worktree add ~/github/wt/aioloxone-F.8 -b wp/F.8-transport-and-test-kit main
cd ~/github/wt/aioloxone-F.8
```

Read first: `AGENTS.md`; `docs/rework/prompts/WP-R-clean-room-rewrite.md` §3, §4, §5, §7.3;
`docs/rework/queue/RUN-R.2a.md`, paragraph **"Your role"** (binding: you are the spec team);
`docs/rework/queue/RUN-R.3.md` (the testing lane row); `docs/spec/transport.md`,
`docs/spec/testing.md`, `docs/spec/vectors/transport.json`; the merged WP-F.6 and WP-F.7
changes to `protocol.md` and `auth.md`; `docs/contract.md` §"Ordering guarantees";
`LIVE-CHECKS.md` LC-A.5-1, LC-A.5-2, F#10, F#11; *Communicating with the Miniserver* v16
p. 3–4, 8–13, 18–25, 31, 34–35; RE note `endpoints-and-hosts.md` (the `loxone-mac` RE-notes directory allow-listed in WP-R §3)
(the `/jdev/cfg/apiKey` row) [R]; `lxcommunicator` (commit `8cba727`)
`modules/WebSocket.js` (`_resolveHost`) and `vendor/WebSocketWrapper.js` as [X].

**Files this package may edit:** `docs/spec/transport.md` (everything **except §5.6**, which
WP-F.7 owns), `docs/spec/testing.md`, `docs/spec/vectors/transport.json`, appended
`LIVE-CHECKS.md` entries, and your report.

## Goal

The testing lane builds the fake Miniserver from `testing.md` and `transport.md`. Today the
fake would:
- decrypt the wrong route (S-23);
- use a different authentication deadline from `auth.md` (S-24);
- send no header before text replies (S-1, kit part);
- serve the structure file without authentication (S-26);
- answer the reachability probe in a shape the device never uses (S-27).

On the transport side, the cloud-resolution vectors contradict the document (S-28), an
unknown close code permanently stops the supervisor (S-29), and "initial tables applied" can
never be reached on a house without a weather subscription (S-25).

## Findings

### S-23 — blocking-for-R.3 (testing lane) — the fake decrypts the wrong route
`testing.md:80` says "`jdev/sps/enc/` decryption". The route is `jdev/sys/enc/` (and
`jdev/sys/fenc/`): v16 p. 27, `auth.md:358`, and the vector `encrypted-wire-form`.

### S-24 — major — three different authentication-deadline defaults
- `testing.md:101`: `auth_deadline` 10 s.
- `auth.md:46-47`: 5 s.
- `LIVE-CHECKS.md` LC-A.5-1 *Pass*: "5 s deadline".

### S-25 — major — "initial tables applied" cannot be detected as written
- `transport.md:173-175` and `:210-213` make CONNECTED wait for the value, text, daytimer **and
  weather** tables.
- v16 p. 22: weather tables arrive only "If an active Weather-Abo is up and running".
- `testing.md:106` defaults the fake to all four tables, while LC-A.5-2 (`LIVE-CHECKS.md:282-307`)
  says "default: value table, then text table".
- No completion predicate is specified. Contract ordering guarantee 1 (`docs/contract.md:85-88`)
  carries the same four-table wording; that is for the owner to decide.

### S-26 — major — how the structure file is downloaded, and with what authentication, is unspecified
- `transport.md:163-175` and `:199-206` fetch `LoxAPPversion3` and `data/LoxAPP3.json` over HTTP
  after the websocket login, without saying how the HTTP requests authenticate.
- v16 p. 4: basic authentication is for debugging only. v16 p. 31: HTTP requests use
  `?autht={hash}&user={user}`, which needs a fresh key.
- v16 p. 24–25 documents both requests **over the websocket**.
- `testing.md:108` turns the fake's HTTP authentication gate off by default. An unauthenticated
  download therefore passes every kit test and fails on hardware.

### S-27 — major — the `apiKey` probe reply shape is missing
- `transport.md:152-159` lists fields only.
- The LL `value` of `jdev/cfg/apiKey` is a **string holding single-quoted pseudo-JSON**
  (`{'snr': …, 'version': …, 'key': …, 'local': …, 'isInTrust': …}`). Evidence: [R]
  `endpoints-and-hosts.md`, `/jdev/cfg/apiKey` row, and the live capture
  `live/20261018-transport-auth/jdev_cfg_apiKey.txt`. [X] `_resolveHost` swaps the quotes
  before parsing.
- `httpsStatus` is absent in that capture (Gen 1).
- No vector exists.

### S-28 — major — the CloudDNS vectors contradict v16 p. 11–13
- `transport.md:137-145` and `transport.json:139-161` (`remote-003`, `remote-004`) treat
  `PortOpen` and `PortOpenHTTPS` as port numbers and `IP` as a bare host.
- What the document says:
  - v16 p. 12: `IP` is the "Current IP & port reported by the Miniserver", and `PortOpen`
    "indicates whether or not the port reported is open".
  - v16 p. 11: "Split up IPHTTPS into the {ip} and {port}". A TLS connection uses the host
    `{cleaned-ip}.{snr}.dyndns.loxonecloud.com` (dots, or IPv6 colons, become dashes, and
    brackets are stripped), because certificates do not cover IPs.
  - v16 p. 13: the `DataCenter` attribute selects the cloud domain, and the example `IP` is
    an `ip:port` string.
- `remote-003` expects `https` to a raw IP, which fails certificate verification under
  `ssl=None`.

### S-29 — major — an unknown close code ends `run()` for good, and the rule contradicts §6.5
- `transport.md:397-398` ("anything else | propagate") and `transport.json:340` (`close-4999`)
  end `run()` for any unlisted close code.
- §6.5 (`:339-347`) says an oversized frame "surfaces as a connection error and reconnect".
  The websocket then closes with 1009, which is not in the retryable list (1000/1001/1006/1011).
  The two rules contradict.
- Any new server close code (4009, or 1012/1013) would stop the supervisor until a human
  reloads the entry.

### S-30 — minor — error vectors break the house shape
`transport.json:31-48` (`url-005…007`) and `:163-174` (`remote-005/006`) put `"error"` next to
`"given"` with no `expect`. The file's own note and the convention in `RUN-R.2a.md` put it
inside `expect`.

### S-31 — minor — the websocket path is cited to the wrong page
`transport.md:88-90` and `url-011/012` cite v16 p. 26–27 for `/ws/rfc6455` and `remotecontrol`.
The source is v16 p. 8, step 3.

### S-32 — minor — `testing.md` §11 is wrong in two places and points at derived tests
- `testing.md:281` cites a §1.6 that does not exist.
- `:287-291` says "Gen-1 token acquisition (`gettoken`)", mixing up hardware generation and
  firmware version. A Gen 1 on firmware 17 uses `getjwt` (LC-R.2a-3).
- `:266-283` names the current test files, which the testing lane must not read (`RUN-R.3.md`).

### S-1 (kit part) — follows WP-F.6 S-1
`testing.md` §2 never says the fake sends an identifier-0 header before each text reply, or
identifier 1 before a text file. Corpus replay (§6.1) re-splits only binary frames.

### S-8 (kit part) — follows WP-F.6 S-8
`testing.md:76` and `:105` make the unobserved bare-string `authwithtoken` reply the fake's
**default**.

### S-9 (transport part) — minor — external-tracker issue numbers
`transport.md:319` names external-tracker issue numbers, which point implementers at a source
they must not read.

### S-52 (transport part) — follows WP-F.10 S-52
`transport.md:260-261` says escaping happens "per the controls spec and auth §3.5", while
`controls/README.md` defers escaping to the transport.

## Deliverables

1. **S-23.** In `testing.md` §2, use `jdev/sys/enc/` and `jdev/sys/fenc/`. The fake decrypts
   both and encrypts the `fenc` reply value according to the WP-F.7 table.
2. **S-24.** In `testing.md` §3, the `auth_deadline` default points to `auth.md` §1.2 (5 s).
   State the number once.
3. **S-25.** In `transport.md` §3.5, define the initial-tables completion predicate as one named
   helper, tagged [I] LC-A.5-2. Recommended:
   - the `enablebinstatusupdate` acknowledgement, then a value table and a text table (empty
     ones count, see WP-F.6 S-2);
   - daytimer and weather tables are applied when they arrive, but are not waited for;
   - a bounded wait after the acknowledgement (one named constant).

   Also:
   - Make the `testing.md` `initial_tables` default equal LC-A.5-2's stated default.
   - Add a vector family (`initial-*`: the sequence of identifiers → complete or not).
   - In your report, flag contract ordering guarantee 1's wording ("daytimer and weather") to
     the owner as a contract-gate question. Do not edit `docs/contract.md`.
4. **S-26.** Choose and specify the structure path end to end. *Owner decision.* Default (a):
   - (a) **websocket**: send `jdev/sps/LoxAPPversion3`, then `data/LoxAPP3.json`, on the
     authenticated socket. The reply is an identifier-1 header followed by a text frame
     (WP-F.6). The command is not encryptable (v16 p. 26).
   - (b) authenticated HTTP with `autht` and a fresh key.

   Whichever path is chosen:
   - Update §3.1's diagram and §3.4.
   - Make the fake enforce the authentication the real device needs, on by default.
   - Add a scenario row to `testing.md` §2: an unauthenticated structure request is refused.
5. **S-27.** In `transport.md` §2.7, add the probe-reply parse rule:
   - the LL value is a string;
   - normalise single to double quotes, then parse as JSON [R + X];
   - required fields: `snr`, `version`; optional: `key`, `httpsStatus`, `local`, `isInTrust`;
   - give the types, the behaviour when a field is absent, and the error for an unparsable
     value.

   Add `probe-*` vectors (synthetic serials only). In `testing.md` §2, the fake answers in
   exactly this shape.
6. **S-28.** Rewrite §2.6 step 2 and the `remote-003/004` vectors from v16 p. 11–13:
   - `IP` and `IPHTTPS` are `host:port`; split them, including bracketed IPv6;
   - `PortOpen*` are flags (a closed port gives a distinct reason word);
   - a TLS target uses the dyndns host built by `dyndns_hostname` (§2.4), extended with the
     IPv6 rule;
   - `DataCenter` replaces the cloud domain for later requests.

   Add vectors for IPv4, IPv6, `PortOpenHTTPS` false and `DataCenter`. Use synthetic serials
   and RFC 5737/3849 addresses only.
7. **S-29.** Split §7.2 and §7.4 into two cases:
   - **server-sent close codes not in the table** → retryable with back-off, with one log line
     per outage;
   - **"propagate"** → only exceptions raised by the library's own code.

   Add 1009, 1012 and 1013 to the retryable row. Change `close-4999` to retryable and add
   `close-1009`. Keep 4003 and 4006 fatal.
8. **S-30.** Move every `"error"` into `"expect": {"error": …}`.
9. **S-31.** Cite v16 p. 8 step 3 in §2.2 and in `url-011/012`.
10. **S-32.** Remove the dangling §1.6 reference. Reword gap 1 as "pre-10.2 firmware" (or drop
    it, following WP-F.7 S-18). Turn the §11 table into a capability checklist without test
    file names, and say it is non-normative.
11. **S-1 (kit part).** In `testing.md` §2 and §6.1: the fake sends an exact identifier-0 header
    (`nLen` = UTF-8 byte length) before every text reply, and identifier 1 before a text file.
    Corpus replay synthesises that header for `kind: "text"` inbound lines. Add the conformance
    row.
12. **S-8 (kit part).** In `testing.md` §2 and §3: the fake's default `authwithtoken` success is
    the LL object shape. The bare string is a knob (`auth_with_token_bare`, default off),
    tagged [I] with LC-F.6-1.
13. **S-9 (transport part).** Replace the issue numbers at `transport.md:319` with "externally
    reported, not captured here".
14. **S-52 (transport part).** In §5.1: the transport inserts the controls builder's action
    segment **verbatim** and never re-escapes it. Escaping is the builder's job (WP-F.10).
    Credential path segments keep `auth.md` §3.5.
15. Every new [I] rule gets an `LC-F.8-<n>` entry, appended.

## Tests / verification of the fix

- Recompute `remote-*`, `probe-*` and `initial-*` by hand against the rewritten prose. List
  each case with the rule number it exercises in the report.
- Check that no fake default contradicts `auth.md` or `LIVE-CHECKS.md`. Put a table in the
  report: knob, default, source.
- Check that the json shape is uniform:
  `python3 -c "import json;d=json.load(open('docs/spec/vectors/transport.json'));print([c['id'] for c in d['cases'] if 'expect' not in c])"`
  prints `[]`.

## Out of scope

- `transport.md` §5.6 (WP-F.7).
- `protocol.md`, `auth.md`, the controls and structure specs.
- `docs/contract.md`. Raise the S-25 wording as a question in your report.
- `tests/corpus/` (testing lane).
- Code.

## Rules

- **Spec-team rules:** `RUN-R.2a.md` "Your role" applies in full. In particular:
  - Write only the files listed above.
  - No code files.
  - Every rule carries a non-code source tag; [I] rules carry an LC id.
  - No old-project identifiers.
- `lxcommunicator` is [X]: cite the file and describe the behaviour; never paste its code.
- Vectors use synthetic serials and documentation address ranges only. No real hosts, serials
  or MACs.
- Never contact a Miniserver, Home Assistant or a Loxone cloud service. No `mcp__loxone__*`
  tools.
- Commits: conventional (`docs(spec): …`). **No AI attribution trailers** (no
  `Co-Authored-By`, no `Assisted-by`) and no `Signed-off-by` added by you. **Never push.**

## Verification commands

```bash
cd ~/github/wt/aioloxone-F.8
uv run python scripts/provenance/citations.py docs/spec
# clean-room gate grep: the second-to-last command of the verification block in docs/rework/queue/RUN-R.2a.md, run on docs/spec, prints nothing
grep -n 'sps/enc' docs/spec/testing.md        # empty
grep -rnE '#[0-9]{3}\b' docs/spec/transport.md   # empty
for f in docs/spec/vectors/*.json; do python3 -m json.tool "$f" >/dev/null || echo "BAD $f"; done
uv run prek run --all-files
```

## Report

`docs/rework/reports/WP-F.8.md`, committed and printed. It contains:
- each finding id and its disposition;
- the owner decision S-26 and its default;
- the contract-gate question from S-25;
- the knob/default/source table;
- the new vectors and LC entries.

Do not merge.
