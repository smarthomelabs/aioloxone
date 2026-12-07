# Daytimer controls — behaviour spec

Families: `Daytimer`, `IRCDaytimer`, `IRCV2Daytimer`, `PoolDaytimer`.
Shared rules: [README](README.md). Anchors: v17 §Daytimer 2319-2376,
§IRC Daytimer v2 2377-2421, §IRC Daytimer 2422-2434, §Pool Daytimer
2435-2439.

## Where the entries live

A daytimer's schedule is **not** in the structure file: the entries
arrive as the binary identifier-4 table on the push connection, decoded
by the protocol layer into `{uuid, default_value, timers}` of
`{mode, from_minutes, to_minutes, need_activate, value}` [D §"Daytimer
table" layout, owned by the protocol spec]. The controls layer turns that
record (or the contract's `DaytimerEvent`) into a schedule view; the
module reads no clock — every query takes a caller-supplied date or
datetime [S].

| Query | Rule | Source |
|---|---|---|
| `default_value` | the table's default value — "used only for analog", the value outside every window | [D §Daytimer 2344-2346] |
| `needs_activation` | from the `needsActivation` state: while set, an entry does not switch by itself and needs `pulse` | [D §Daytimer 2360-2361, 2351-2352] |
| `entries_for(day, extra_modes)` | entries whose `mode` is that date's weekday id (below) or one of the caller's extra modes | [D + I LC-A.11-8] |
| `active_entry(moment, extra_modes)` | the first entry covering that moment | [D] |
| `value_at(moment)` | the covering entry's value, else the default | [D] |
| `is_on_at(moment)` | a **digital** daytimer is on while *any* entry covers the moment — "digital daytimers outputs are 'On' as long as an entry exists" | [D §Daytimer 2369-2371] |

## Mode ids and window bounds — the inferred rules

**Weekday ids.** The mode list ends with "all weekdays from 3-9" and its
example names ids 0 (`Feiertag`, holiday) and 1 (`Urlaub`, vacation) as
project-defined special days [D hint, §Daytimer 2372-2376 + the
documented `modeList` example 2335-2337]; the reading `mode = 3 +
weekday()` (Monday 3 … Sunday 9) is one constant [I — **LC-A.11-8**: a
one-entry Tuesday schedule settles it, and the same check names the
sub-control type strings]. Special-day ids can only come from the caller
(an `extra_modes` argument) — no library code can know a project's
holidays [D + S].

**Window bounds.** Times are minutes since local midnight [D
§Daytimer 2371]. The minutes domain (closed, 0–1440 inclusive), the
`1440` → `24:00` rendering and reverse, and the reported-not-wrapped
out-of-domain handling (`minutes-out-of-range`) are the shared
minutes-since-midnight helper of the protocol layer — the rule is
**protocol.md §9.4** and this spec does not restate or re-decide it
[P — cross-lane pointer, WP-F.10]. What is this layer's own and is
**not in the document**: `from` is **inclusive**, `to` **exclusive**
— a window covers `[from, to)`, so consecutive windows tile without
overlap or gap [I — **LC-F.10-5**: one app-created window read from
the identifier-4 table settles which minute edges are covered;
`ctl-dt-002`].

**Midnight wrap.** A window whose `to` precedes its `from` covers past
midnight (the only reading that can express 22:00-06:00); **equal bounds
cover nothing** (an empty window, not an all-day one). The document
never states the inverted case [I — **LC-A.11-9**: read one app-created
night window from the identifier-4 table; if the app stored two entries
instead, the wrap branch is dropped; `ctl-dt-003`].

## Entry values per family

| Class | Registered name | Entry value means | Source |
|---|---|---|---|
| `Daytimer` | `Daytimer` | 0/1 digital, else the analog value; display text from `details.text.on/off` (digital) or `details.format` (analog) | [D §Daytimer 2324-2333] |
| `IRCDaytimer` | `IRCDaytimer` | a v1 temperature id: 0 Economy, 1 Comfort heating, 2 Comfort cooling, 3 Empty house, 4 Heat protection, 5 Increased heat, 6 Party, 7 Manual | [D §IRC v1 temperatures 3339-3348] |
| `IRCV2Daytimer` | `IRCV2Daytimer` | a temperature id **or** a packed custom temperature (0x10 flag; heat/cool permission bits; int16 ×10) — unpacking lives with the climate family, packing is one helper | [D §IRC Daytimer v2 2383-2421] |
| `PoolDaytimer` | `PoolDaytimer` | the pool cycle to run while the entry is active | [D §Pool Daytimer 2435-2439] |

Only the strings `Daytimer` and `IRCV2Daytimer` have been seen in real
files [D registry entry; O field fixtures]; `IRCDaytimer` and
`PoolDaytimer` rest on the research note's Config census — two registered
names may be wrong and would then silently never match [I — same check as
LC-A.11-8; the type strings of those classes are the flip points].

## Commands

| Builder | Action segment | Source |
|---|---|---|
| `command_pulse()` | `pulse` — apply the new value of an entry needing activation | [D §Daytimer 2351-2352] |
| `command_default_value(v)` | `default/{value}` (the document's example is `default/8`) | [D §Daytimer 2353-2356] |
| `command_start_override(v, secs)` | `startOverride/{value}/{howLongInSecs}` | [D §Daytimer 2357-2360] |
| `command_stop_override()` | `stopOverride` | [D §Daytimer 2361-2362] |

Schedule writes (`set/{n}/{mode};{from};{to};{needActivate};{value}…`,
`modeslist`, and the cooling variants `setc` / `modeslistc` on
`IRCDaytimer`) are documented but out of modelled scope — the schedule
editor is post-1.0 work; the model is kept so those builders are additive
later [D §Daytimer 2363-2372, §IRC Daytimer 2428-2434; S, WP-R §5.6].

**Range classes (README §Arguments out of range):** `{value}` in
`default/…` and `startOverride/…` is the daytimer's own value — the
document shows `default/8` but states **no domain** for it (the scale is
per unit: minutes, level percents, mode ids), so the builder formats the
number by the shared rule and clamps nothing [D §Daytimer 2353-2360 +
absence]; `{howLongInSecs}` is a **whole number of seconds** with a floor
of 0 — a negative value clamps to 0, and a fraction, `nan`, an infinity or
a boolean refuses with `argument_out_of_range`, because 0 is a real
duration here and a rounded span is a duration nobody asked for (README
§Arguments out of range, the duration rule). `pulse` and `stopOverride`
take no argument [S].

## The `modeList` state text

`parse_daytimer_mode_list` decodes the proprietary `modeList` state —
literal document example `0:mode=0;name="Feiertag",1:mode=1;name="Urlaub"`
— into records `{slot, mode, name}` [D §Daytimer 2334-2337]. A record
boundary is recognised only in front of the next `<digits>:` because a
name may contain a comma; anything unparseable is skipped — a consumer
must never crash on a state text [D + S]; names are project text →
redaction material [S].

## Improvements (WP-R §5)

* **§5.1 truthiness sweep — daytimer:** a digital **entry value is
  always 0** ("will always be '0' in digital daytimers" — on-ness comes
  from the entry existing, so treating value 0 as off inverts the
  schedule) [D §Daytimer 2369-2371]; `default_value` 0 is legitimate for
  an analog block; `from_minutes` 0 (midnight) and `mode` 0 (holiday)
  are facts, not missing; `need_activate` is per entry; `override` state
  0 means no override timer, and the schedule module must not read a
  clock to decide that; `to_minutes` 0 is valid only in the wrap reading
  of LC-A.11-9 [D + S].
* **§5.3 pins:** the weekday base constant, the IRC temperature-id table
  and the two registered-name uncertainties are capability data with a
  test; when LC-A.11-8 settles the strings, the fix is one class variable
  per class.
* **Frozen public names:** `Daytimer`, `IRCDaytimer`, `IRCV2Daytimer`,
  `PoolDaytimer`, `DaytimerSchedule`, `DaytimerMode`,
  `daytimer_mode_for_date`, `entry_covers_minute`,
  `parse_daytimer_mode_list`, `irc_v2_entry_temperature`, constants
  `DAYTIMER_WEEKDAY_MODE_BASE`, `DAYTIMER_MINUTES_PER_DAY`.
* **Open flips:** LC-A.11-8 (weekday base + type strings), LC-A.11-9
  (wrap), LC-F.10-5 (which minute edges a window covers — `from`
  inclusive / `to` exclusive), LC-A.3-2 (the table layout itself —
  protocol layer), protocol.md §9.4 (the minutes domain, owned there).
