# System surface (`aioloxone.controls.system`)

Built by work package A.12. Sources: the structure-file document for the
Message Center section and `globalStates` [D], the local research note R4
§2.9/§2.12 (including the one live capture of `/jdev/sys/info` and
`/jdev/cfg/api`) [O], and the fork port [X] where noted. Open questions:
`LC-A.12-6`, `LC-A.12-7`, `LC-A.12-9`.

This module parses *sections and endpoints*, not control types — `TYPES`
is empty. Secrets: `SysInfo.ip`/`.name` and `CfgApi.snr` are personal data
— redact before logging (skill `untrusted-input`).

## Message Center

The `messageCenter` section (fw 10+ [D]) is typed by A.8;
`MessageCenter.all_from_structure(structure)` lifts it into consumer
objects (identity, `changed` state uuid, `uuid_action` falling back to the
uuid [O]). `get_entries_command()` sends `getEntries/2` at the control's
command address [X fork `sensor.py:226`] — the `/2` suffix's meaning is
unverified (LC-A.12-9).

`parse_message_entries(payload)` accepts the reply as `{"entries": [...]}`
or a bare list, JSON text or mapping [O shape]; entries without a usable
`entryUuid` and malformed items are skipped [policy]. `MessageEntry` keeps
the raw `severity`; `Severity.from_entry_value` buckets it with the fork's
boundaries (`>3` critical, `>2` error, `>0` warning, else informational)
into the neutral `Severity` enum — the integration maps those to its
repair severities (B.29) [X, LC-A.12-9]. `occurred_at` reads the first
`timestamps` element as Unix epoch seconds [X fork, guards never raise].
`message_center_summary(entries)` counts only *active* entries [X fork];
`message_center_issue_id(entry_uuid, namespace=…)` builds the stable issue
id, the namespace keeping two Miniservers on one consumer apart [X fork].

## Push notifications

`globalStates.notifications` carries `{"uid", "ts", "type": 10, "title",
"message", "data": {"lvl": 1|2|3, "uuid"?}}` [D shape];
`parse_notification` returns `None` for the plain-text payloads the state
sometimes carries [X fork mirrored them as a text sensor] and maps an
out-of-contract `lvl` to `None`.

## `/jdev/sys/info`

`parse_sys_info(payload)` parses the undocumented diagnostics XML [O]:
input above 1 MiB or unreadable XML raises `LoxoneProtocolError`; a UTF-8
BOM is stripped [O the live reply carries one]. Root attributes are
lifted (`Version`, `Boot`, `Load`, `IP`, `Name`; `ContentVersion` is a
counter, not a schema version — never cache on it [O]). Children group
into `SysInfoNode`s (counters live in their attributes [O]);
`KNOWN_SYS_INFO_CHILDREN` splits known from unknown, and unknown names are
kept, never dropped. The known set's completeness is LC-A.12-6.
`xml.etree` is used without `defusedxml` (no new dependency, policy D6):
the input is size-capped and Miniserver replies carry no entity
declarations [O].

## `/jdev/cfg/api`

`parse_cfg_api(payload)` accepts the raw LL envelope, the inner `LL`
object, plain JSON or the value mapping itself. The `value` field arrives
as a *Python-repr-like string with JS-style `true`/`false` tokens* [O live
capture] — plain JSON is tried first, then Python literal syntax with the
tokens swapped. Result: firmware `version` and the capability flags
(`hasEventSlots`, `isInTrust`, `local`); `snr` is the serial — redact.

## Sun times

`sun_times(sunrise_raw, sunset_raw)` applies the structure-file document's
literal, self-contradictory reading — sunrise in *seconds*, sunset in
*minutes* since midnight [D, inconsistent]; which units the stream really
carries is LC-A.12-7 (uuid side: LC-A.8-2). Each unit is one named
constant in the helper — the flip point. Out-of-range values decode to
`None`.
