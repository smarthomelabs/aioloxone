# Daytimers (WP-A.11)

Typed classes for the schedule blocks in `aioloxone.controls.daytimer`:
`Daytimer`, `IRCDaytimer`, `IRCV2Daytimer` and `PoolDaytimer`. Source of
truth: Loxone *Structure File* v17 ("Daytimer", "Intelligent Room
Controller Daytimer v2", "Intelligent Room Controller Daytimer", "Pool
Daytimer") [D]. Nothing is ported here: the fork threw the schedule table
away (`legacy/pyloxone_api/message.py:262` returned `{}` [O]), so this model
is new, and the two genuinely inferred rules sit behind named helpers with
`LC-A.11-8` and `LC-A.11-9` in [`LIVE-CHECKS.md`](../../LIVE-CHECKS.md).

## Where the entries come from

A daytimer's entries are **not** in `LoxAPP3.json`. They arrive as a binary
identifier-4 table on the push connection, which
`aioloxone.protocol.tables.decode_daytimer_table` (A.3) decodes into
`DaytimerTableEntry(uuid, default_value, timers)` reusing the contract's
`DaytimerEntry(mode, from_minutes, to_minutes, need_activate, value)` [D].
`DaytimerSchedule` is what a consumer works with:

| Member | Meaning | Evidence |
|---|---|---|
| `DaytimerSchedule.from_table_entry(record, needs_activation=…)` / `.from_event(event, …)` | build from A.3's table record or the contract's push event | [D] |
| `default_value` | the table's default value — "used only for analog" [D], the value outside every window | [D] |
| `needs_activation` | from the `needsActivation` state: while set, an entry does not switch by itself and needs `pulse` | [D] |
| `entries_for(day, extra_modes=…)` | the entries whose mode is that date's weekday id, or one of the caller's `extra_modes` (the project's own holiday/vacation ids) | [D, I] + LC-A.11-8 |
| `active_entry(moment, extra_modes=…)` | the first entry covering that moment | [D, I] |
| `value_at(moment, …)` | the covering entry's value, else the default | [D] |
| `is_on_at(moment, …)` | a digital daytimer is on while an entry exists — "digital daytimers outputs are 'On' as long as an entry exists" | [D] |

The module reads no clock: every query takes a `date` or `datetime` from the
caller, so the model stays sans-I/O (AGENTS.md rule 4).

## The two inferred rules

**Which mode id belongs to which calendar day** —
`daytimer_mode_for_date(day)` returns `DAYTIMER_WEEKDAY_MODE_BASE +
day.weekday()`, i.e. Monday 3 … Sunday 9, because the `modeslist` section
says the priority list ends with "all weekdays from 3-9" and its example
names ids 0 (`Feiertag`) and 1 (`Urlaub`) as project-defined special days
[D hint, I]. Only a consumer that knows the project's calendar can say
"today is a holiday", which is why those ids are an argument
(`extra_modes`) and not a guess. Unverified: LC-A.11-8, which also settles
the type strings of the daytimer sub-controls (`IRCDaytimer` and
`PoolDaytimer` so far rest on research note R4 §3.3 rather than a file we
have).

**A window whose `to` precedes its `from`** — `entry_covers_minute` reads it
as wrapping past midnight, the only reading that can express 22:00-06:00
[I]; equal bounds cover nothing (an empty window, not an all-day one). The
document never states this: LC-A.11-9. Times are minutes since local
midnight [D], so `DAYTIMER_MINUTES_PER_DAY` (1440) bounds a day.

## Entry values per family

| Class | Entry value means | Evidence | Helper |
|---|---|---|---|
| `Daytimer` | 0/1 for a digital block, the analog value otherwise (`details.text.on`/`off` or `details.format`) | [D] | `Daytimer.typed_details`, `Daytimer.schedule` |
| `IRCDaytimer` | a **temperature id** of the v1 room controller: 0 Economy, 1 Comfort heating, 2 Comfort cooling, 3 Empty house, 4 Heat protection, 5 Increased heat, 6 Party, 7 Manual | [D Intelligent Room Controller `temperatures`] | `IRCDaytimer.temperature_id_at` |
| `IRCV2Daytimer` | a temperature id **or** a packed custom temperature that also says whether heating or cooling is allowed | [D IRCv2 Daytimer "Manual Temperature Range in Schedule"] | `irc_v2_entry_temperature`, `IRCV2Daytimer.entry_temperature` (packing lives in [`climate.md`](climate.md)) |
| `PoolDaytimer` | the cycle to run while the entry is active (Backwash, Filter, …) | [D Pool Daytimer] | `PoolDaytimer.cycle_id` |

## Commands

| Builder | Command | Evidence |
|---|---|---|
| `pulse_command()` / `Daytimer.command_pulse()` | `pulse` — applies the new value of an entry that needs activation | [D] |
| `default_value_command(v)` / `…command_default_value` | `default/{value}` — the analog default (the document's own example is `default/8`) | [D] |
| `start_override_command(v, secs)` / `…command_start_override` | `startOverride/{value}/{howLongInSecs}` | [D] |
| `stop_override_command()` / `…command_stop_override` | `stopOverride` | [D] |

Schedule writes (`set/{numberOfEntries}/{mode};{from};{to};{needActivate};{value}…`,
`modeslist`, and the cooling variants `setc`/`modeslistc` of
`IRCDaytimer`) stay out of scope for A.11; they arrive with the schedule
editor. The library models them rather than exposing them: the integration
publishes these commands after 1.0.

## Reading the mode list

`parse_daytimer_mode_list` decodes the proprietary `modeList` **state** text
(the document's literal example is
`0:mode=0;name="Feiertag",1:mode=1;name="Urlaub"`) into
`DaytimerMode(slot, mode, name)` [D]. A record boundary is only recognised
in front of the next `<digits>:` because a name may contain a comma, and
anything unparseable is skipped — a platform must never crash on a state it
cannot read [O fork PC-16]. The names are project text: redact them before
they reach a log.
