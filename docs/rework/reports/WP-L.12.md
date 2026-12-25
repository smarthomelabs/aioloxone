# WP L.12 — Public error reasons

Base `4bd565f` on `wp/L.12-error-reasons`.

## Step 1

- `aioloxone.ErrorReason` defines 56 fixed strings. The inventory includes direct
  exception arguments, reasons supplied through feature and lock arguments,
  the close policy used by `FakeClient`, and secured-command outcomes that
  become exception reasons.
- The runtime families `remote-status-<status>` and `truncated-table:<table>`
  are documented on the enum. The fixed `url-*` reasons each have a member.
- The package export is included in the existing contract snapshot test's
  additive delta. The exception class snapshot still covers the same classes.
- The probe and firmware-floor reasons retain their original string values.
  The package import raised `ImportError` on the base and succeeded after the
  export was added.

### Checks

Commands used `uv run --frozen` and offline mode. Pytest used
`-p no:cacheprovider`.

| Check | Output |
|---|---|
| Strict mypy | `Success: no issues found in 204 source files` |
| Ruff check | `All checks passed!` |
| Ruff format check | `205 files already formatted` |
| Error, protocol, control and structure tests | `2496 passed in 11.86s` |
| Contract tests, including the package export snapshot test | `77 passed in 0.88s` |
| Transport and testing suites | `302 failed, 398 passed, 223 errors in 42.49s`. Failed cases and setup errors trace to sandbox-denied loopback socket operations. |
| Full pytest run | `330 failed, 4331 passed, 252 errors in 948.06s (0:15:48)` |
| Coverage gate | Exit 1 using the full run's coverage. For example, `transport/session.py` measured `35.41 %` after the loopback tests failed. |

The full run had 571 failures or setup errors from socket permissions in the
CLI, discovery, testing and transport suites. Seven R.3 tests could not
apply a nested sandbox, and three packaging tests could not resolve
`hatchling` in the offline cache. The full run collected the previous
package export assertion before the additive delta was updated. The
contract suite rerun above passed with the updated assertion.

The integrator runs the provenance and prek hooks against its configured
reference checkout. The default provenance hook reads reference and history
paths excluded by this work package.

STEP 1 READY: errors: export fixed error reasons

The integration can branch on public names for probe and firmware refusals
and other fixed reasons instead of copying library strings. `StrEnum` values
preserve the existing string comparisons for callers.

The integrator confirmed commit `bf8b540` with `4913 passed`, a passing
coverage gate, and clean mypy and Ruff checks.

## Step 2

- Added checks for the package import, string compatibility, unique values,
  and direct literals passed to exception constructors and reason-forwarding
  helpers. The source guard checks keyword reasons, positional lock reasons,
  and feature arguments that serve as default reasons.
- Listed all 56 members and their exact values in the Errors section of the
  API contract. Added an Unreleased entry for consumers.

Non-vacuous: reverting the probe failure to a bare reason string fails
`tests/test_errors.py::test_error_raise_sites_use_enum_for_fixed_reasons`.

Non-vacuous: removing the package export fails
`tests/test_errors.py::test_error_reason_is_public_and_string_compatible`
at collection with an import error.

### Checks

| Check | Output |
|---|---|
| Strict mypy | `Success: no issues found in 204 source files` |
| Ruff check | `All checks passed!` |
| Ruff format check | `205 files already formatted` |
| Error and contract tests | `160 passed in 1.12s` |
| API table against enum | `Verified the API table against all 56 members.` |
| Full pytest run | `329 failed, 4335 passed, 252 errors in 867.97s (0:14:27)` |
| Coverage gate | Exit 1 using the full run's coverage. `transport/session.py` again measured `35.41 %` after the loopback tests failed. |

The local rerun reproduced the same 581 environment failures and setup
errors from sockets, nested sandboxing, and the offline build dependency.
The package export assertion that failed in the first run passed.

STEP 2 (committed e7d7b04) READY-DONE: errors: test and document public error reasons

The API contract lists the member names and exact strings consumers can use.
The tests pin the public import and string compatibility, check for aliases,
and catch fixed reasons passed as literals at error construction sites.

The integrator confirmed green hooks and 160 passing error, contract, and
documentation tests on `e7d7b04`. The integrator's full-suite and coverage
results above are from step 1.

WP L.12 STATUS: DONE | head e7d7b04 | Full suite and coverage passed at step 1, and hooks and 160 focused tests passed at step 2.
