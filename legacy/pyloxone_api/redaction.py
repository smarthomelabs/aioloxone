"""
The fork's one rule for NFC credential states (PS-27).

A ``NfcCodeTouch`` reader streams *how* someone authenticated: the
``lastcode`` / ``lasttag`` states carry the typed code and the held tag,
and the ``events`` text can echo the code as well (the Structure File
documents only the reader's config states, and Loxone lets an installer
name an action after a code). These modules share this rule instead of
each carrying a copy:

* the CLI (``__main__``) replaces the values with :data:`REDACTION` in
  every output format;
* the Home Assistant coordinator strips the state uuids from the public
  ``loxone_event`` bus event and from its state-message debug log, so
  keypad codes reach neither the event bus, nor the recorder, nor the
  log files (rework proposal §9.1).

Only the *values* are sensitive - the state names and uuids are not, so
the consumers that need the raw message (entity dispatcher signals) keep
it whole; the integration's own entities never expose these states
anyway (PS-27, ``sensor.py``).
"""

#: What a redacted credential value is replaced with. The state *name*
#: still shows, so the line proves the state exists without revealing it.
REDACTION = "[redacted]"

#: Control types whose listed states below carry credentials.
REDACTED_CONTROL_TYPES = frozenset({"NfcCodeTouch"})

#: State names (the keys of a control's ``states`` dict) whose *values*
#: are credentials. ``lastcode`` / ``lasttag`` are the PS-27 pair. The
#: Structure File (v16 and v17) documents only the config states of the
#: reader, not these runtime ones, so it cannot say whether the ``events``
#: text echoes the entered code - and Loxone lets an installer name an
#: action after a code, so it can. Redact it too.
REDACTED_STATE_KEYS = frozenset({"lastcode", "lasttag", "events"})


def _strings(value) -> list[str]:
    if isinstance(value, str):
        values = [value]
    elif isinstance(value, list):
        values = [item for item in value if isinstance(item, str)]
    else:
        values = []
    return [item for item in values if item]


def _controls(structure: dict) -> dict:
    """All controls, including the autopilot section, which is outside ``controls``."""
    controls = dict(structure.get("autopilot") or {})
    controls.update(structure.get("controls") or {})
    return controls


def redact_states(data, redact: frozenset[str]):
    """A copy of a state message with credential values replaced (PS-27).

    ``redact`` holds the state uuids collected by
    :func:`redacted_state_uuids`. Command replies pass through: their
    path carries command names, not state values, and auth replies never
    reach the CLI at all (the connection filters them).
    """
    if not isinstance(data, dict) or not redact:
        return data
    return {uuid: (REDACTION if uuid in redact else value) for uuid, value in data.items()}


def redacted_state_uuids(structure: dict) -> frozenset[str]:
    """State uuids whose *value* is a credential and must never be printed.

    Resolved by control type and state name from the structure file
    (:data:`REDACTED_CONTROL_TYPES`, :data:`REDACTED_STATE_KEYS`). The
    names themselves are never sensitive - only the values are replaced,
    by every format (PS-27).
    """
    found: set[str] = set()

    def walk(control: object) -> None:
        if not isinstance(control, dict):
            return
        if control.get("type") in REDACTED_CONTROL_TYPES:
            for key, value in (control.get("states") or {}).items():
                if str(key).lower() in REDACTED_STATE_KEYS:
                    found.update(_strings(value))
        for sub in (control.get("subControls") or {}).values():
            walk(sub)

    for control in _controls(structure).values():
        walk(control)
    return frozenset(found)
