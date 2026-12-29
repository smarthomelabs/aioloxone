# System surface — behaviour spec

Family: Message Center blocks, push notifications, sun times,
`/jdev/sys/info`, `/jdev/cfg/api` — sections and endpoints, not control
types: nothing registers in the area registry. Shared rules:
[README](README.md). Anchors: v17 §globalStates 309-345, §Message Center
section 470-478; observed endpoint shapes: the RE endpoint walkthrough
[live run 2026-10-18 §11 (`/jdev/cfg/api`) and §13 (`/jdev/sys/info`)] and the
field readings recorded under `LIVE-CHECKS.md` LC-A.12-6 / LC-A.12-7 /
LC-A.8-2.

## Message Center

The structure's `messageCenter` section exists from Miniserver 10.0;
below that it is simply absent — an empty list of blocks, not an error
[D §Message Center 470-478]. Each block carries uuid, name, its command
address and one documented state:

* `changed` — pushed when the entry list changed; it says *"re-fetch"*,
  nothing more; the entries themselves are not in the state stream [D
  470-478].

The entries fetch is the literal `getEntries/2` at the block's command
address [X another client's literal, settled-working in the field]. The
meaning of the `/2` argument is **not documented anywhere** — do not
"fix" it to another number; **LC-A.12-9** asks [X + I].

Entry decoding (reply is `{"entries": [...]}` or a bare list, JSON text
or loaded — all accepted) [O shape]:

* an item without a non-empty string `entryUuid` is **skipped** — one
  corrupt entry must never abort the sync [S, policy];
* `severity` coerces to an int (int, integral float, numeric string);
  junk becomes **0** so a corrupt value can never escalate the summary
  [S];
* `timestamps` are Unix **seconds** and the entry's *occurred-at* is the
  **first** element — the base and the pick are both unverified
  [X another client, mirrored from its hand-derived tests], **LC-A.12-9**;
  out-of-range or non-numeric heads decode `None`, never a raise [S];
* `isHistoric` marks resolved entries: they are kept but **never
  counted** in the severity tally [X, boundaries].

Severity buckets [X another client's working boundaries, kept; the raw
Loxone class set is undocumented, [I] — LC-A.12-9]: raw > 3 →
**critical**, > 2 → **error**, > 0 → **warning**, else **info**. The
empty summary is *no counts, max = info*. Class 0 is informational,
which is deliberately **not** a problem-level entry [X comment, I].

[P] `message_center_issue_id(entry_uuid, *, namespace="")` replaces
the final 12 hex digits of an 8-4-4-16, 8-4-4-4-12 or dashless 32-hex
UUID with `*` before hashing the entry text (SHA-256, UTF-8, lowercase
hex). The optional
`namespace:` prefix stays literal. A namespace must distinguish devices
whose entries differ only in that hardware slot. The raw entry is unchanged.

## Push notifications

`globalStates.notifications` carries one JSON object per push [D
§globalStates 322-337]:

```
{"uid": …, "ts": <unix seconds>, "type": 10, "title": …, "message": …,
 "data": {"lvl": 1|2|3, "uuid": <optional control uuid>}}
```

* `type` 10 is the only documented type; a payload with a numeric type
  is kept as-is, a missing/non-numeric one reads as 10 [D + S].
* `data.lvl`: 1 Info, 2 Error, 3 SystemError [D]; any other value decodes
  as *no level* — not Info, not an error [S].
* The state sometimes carries **plain text** instead of the object [O];
  that is not a parse failure, the decoder returns *no notification* and
  the consumer decides what to show [X + S].
* A missing or non-string `uid` → *no notification* (the object is not
  the documented shape) [D + S]; optional fields degrade to empty
  defaults; `ts` out of range → timestamp `None`, the notification
  itself survives [S].

## Sun times [D, inconsistent in the document itself]

`globalStates.sunrise` is documented in **seconds** since local
midnight, `globalStates.sunset` in **minutes** — the asymmetry is in the
document [D §globalStates 309-345; field reading: LC-A.12-7]. The spec applies exactly
that reading, via **two named unit constants** so a hardware answer
flips one line each [I]. Out-of-range values (negative, or landing at
or beyond the next midnight after conversion) decode `None` — a clock
has no 25th hour [S]; `0` is valid and means midnight [S]. Which unit
the *state stream* actually carries (the uuids differ from the section's
and may carry a different base) is open: **LC-A.12-7**, with the uuid
side under LC-A.8-2 [I].

## `/jdev/sys/info` — undocumented diagnostics [R live run 2026-10-18 §13]

The endpoint is not in the *Structure File*; everything below is
observed behaviour of a firmware-17 device [R live run 2026-10-18 §13]:

* the reply is UTF-8 XML **prefixed by a BOM** — strip before parsing;
* refuse anything above **1 MiB** before the parser sees it [S, memory
  policy];
* unreadable XML raises a protocol-level error: a peer that answers this
  route with non-XML is not a Miniserver [S];
* root attributes of stable meaning: `Version`, `ContentVersion`,
  `Boot`, `Load`, `IP`, `Name` — lifted to named fields; **all**
  attributes stay on the raw mapping;
* child elements are counters/diagnostics, grouped by tag, each with
  its attribute map and text; the **known child names** are
  `WatchdogWarnings`, `RebootReason`, `CrashedPicoC`, `CarrierErrors`,
  `SdUsage`, `Suspicious`, `AuthErrors`, `SocketErrors`, `ResolvErrors`,
  `MissingFileErrors`, `BootAreaErrors`, `TooLessMemoryErrors`,
  `WeatherErrors`, `FilesystemErrors`, `ProtocolErrors`, `NTPErrors`,
  `MailErrors`, `SiaErrors`, `LastTimeChanged`, `SDerrors`, `SDlocks`,
  `MaxHeap`, `RdPerf`, `WrPerf`, `Link`, `LAN` — the frozen
  `KNOWN_SYS_INFO_CHILDREN` set [R live run 2026-10-18 §13 + research/04
  §2.12]; the error-counters carry their count in the attribute `n`, and
  the NTP one is exposed as **`ntp_errors_n`** (that spelling only: the
  earlier `npe_errors_n` is a typo that must not return; `ctl-sy-009`)
  [R + S]; unknown children are **kept, never dropped** — the set is
  firmware-specific and its completeness is unverified: **LC-A.12-6**
  [R + I];
* `ContentVersion` is a **counter**, not a schema version — never cache
  parsed trees on it [R live run 2026-10-18 §13];
* `IP` and `Name` are personal data: redact before logging [S,
  `AGENTS.md` rule 2].

## `/jdev/cfg/api` — firmware and capability flags [R live run 2026-10-18 §11]

The reply text is **either** plain JSON **or** a Python-repr-style
object literal carrying JS tokens (`true`/`false`/`null`) [R
live run 2026-10-18 §11]. Parse order is fixed: plain JSON first; on failure swap the
three tokens for their Python spellings and read as a literal; anything
that is still not an object is a protocol error [O + S]. The LL
envelope (`{"LL": {"value": …}}`) is unwrapped at either depth. Fields:
`snr` (device serial — **secret**, redaction material, never logged),
`version` (firmware string), `hasEventSlots`, `isInTrust`, `local`
(coerced to booleans; their meaning belongs to the auth layer's
spec, not here) [R live run 2026-10-18 §11 + S]. Key spellings stay the
documented camel-case even though routes are case-insensitive
(`docs/spec/protocol.md` §5).

## Improvements (WP-R §5)

* **§5.1 truthiness sweep — system:** `severity` 0 and `lvl`-less
  notifications are *values* (informational / out-of-contract), not
  absence; `isHistoric` true is resolved, not deleted; a sun value of 0
  is midnight, missing is `None`; an empty entries list is "no open
  issues", an unparseable reply is an error — different facts;
  `hasEventSlots`/`isInTrust`/`local` false are read facts, absent keys
  coerce false because the flags are capability bits [S]; an unknown
  sys/info child is kept, not treated as zero; a `None` notification is
  "plain text arrived", not "no notification" [O].
* **§5.3 pins:** severity bucket boundaries, historic exclusion, the
  notification shape and lvl table, the sunrise-seconds/sunset-minutes
  reading with its out-of-range edges, BOM stripping, the 1 MiB cap, the
  known/unknown child split and the cfg/api token-swap parse belong in
  tests the docs cannot drift from [D + O].
* **Frozen public names** (N6): `MessageCenter`, `MessageEntry`,
  `MessageCenterSummary`, `Notification`, `NotificationLevel`,
  `Severity`, `SysInfo`, `SysInfoNode`, `CfgApi`, `coerce_severity`,
  `parse_message_entries`, `message_center_summary`,
  `message_center_entry_timestamp`, `message_center_issue_id`,
  `parse_notification`, `parse_sys_info`, `parse_cfg_api`, `sun_times`,
  `MESSAGE_CENTER_GET_ENTRIES_COMMAND`, `MAX_SYS_INFO_BYTES`.
* **Open flips:** LC-A.12-9 (`getEntries/2` argument, severity class
  set, timestamp base), LC-A.12-7 / LC-A.8-2 (sun units, state-stream
  side), LC-A.12-6 (sys/info child-name completeness).
