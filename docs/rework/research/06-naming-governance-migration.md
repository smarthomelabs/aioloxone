# Research 06: Name, identity, legal, governance and migration

Stream 6 of 6 for the full rework of the Loxone integration for Home Assistant.
Researched 2026-10-28. Everything here is read-only research: nothing was posted,
registered or published, and no device was contacted. Availability checks are
snapshots from that date and need repeating right before any name is claimed.

---

## 0. Summary

- **Recommended name: Loxwire.** HA domain `loxwire`, repository `loxwire/loxwire`
  (in a new GitHub organisation `loxwire`), library `aioloxone` on PyPI, display
  name "Loxwire (Loxone Miniserver)". Every registry checked was free for it on
  2026-10-28.
- **Use a new domain, not `loxone`.** Three integrations already use the `loxone`
  domain: JoDehli upstream, this fork, and the smartmacherei fork. The Marketplace
  (HACS built into Home Assistant from 2026.11) will not install a second
  repository with a domain that is already installed. Users move over through a
  "take over existing Loxone configuration" step in the new integration's config
  flow, which keeps entity ids, history, statistics, areas and customisations.
- **Licence: keep Apache-2.0.** It is upstream's licence, so it cannot be changed
  for code we reuse. It also matches Home Assistant core. Add a `NOTICE` file
  that credits JoDehli/PyLoxone, and use the DCO for contributions, not a CLA.
- **Trademark:** use "Loxone" only to say what the project works with ("for
  Loxone Miniservers"). Never use Loxone's logo as the integration's icon, and
  state that the project is not affiliated with Loxone.

---

## 1. Facts this report builds on

| Item | Finding |
|---|---|
| Fork licence | `LICENSE` is the Apache License 2.0, unmodified. The appendix placeholder `Copyright {yyyy} {name of copyright owner}` was never filled in. There is no `NOTICE` file, and no `.py` file has copyright headers. |
| Upstream licence | JoDehli/PyLoxone is Apache-2.0 (GitHub API), as is JoDehli/pyloxone-api. Upstream has 316 stars and 89 forks and was last pushed 2026-10-24. |
| Authorship | Git history has about 38 distinct authors. The largest are JoDehli/Joachim Dehli (about 560 commits under several spellings) and Alexander Geeraerts (223), followed by gigatexel (35) and roughly 30 small contributors. |
| Attribution bug | The fork's `README.md` credits **"Jörg Dehli"**. Every commit, and the PyPI metadata, say **Joachim Dehli**. This must be fixed before any announcement. |
| Current manifest | `domain: loxone`, `name: PyLoxone`, `version: 1.1.0`, config entry `VERSION = 5` (upstream is 4, a one-way door already documented in `docs/fork-vs-upstream.md`). |
| Entity unique_id | This is the Loxone control `uuidAction` (see `__init__.py` around line 281), which makes it portable to a new domain without remapping. |
| Third-party code | Comments credit openHAB/Pawel Pieczul for token authentication, but the code comments only show protocol knowledge documented by openHAB, not copied code. If any code was translated from the openHAB binding (EPL-2.0), that must be checked (see section 4). |
| Competing fork | `smartmacherei/Loxone-Integration` (Apache-2.0, created 2026-07, v1.7.x, also domain `loxone`, "fork of PyLoxone") is promoted on the HA forum and on smartmacherei.at. |
| Catalog status | Neither JoDehli/PyLoxone nor the fork is in the HACS default catalog (`hacs/default/integration`). Both are installed as custom repositories. No catalog entry and no HA core integration uses a domain containing "lox". |
| HA brands | `brands/custom_integrations/loxone` exists (upstream's icon). Since HA 2026.3 a custom integration ships its own `brand/` folder, and local images override the CDN. |
| HACS becomes Marketplace | HA **2026.11** (November 2026) ships HACS built in as the "Marketplace". Catalog submission still goes through `hacs/default`. Install-time checks that cannot be skipped include **"Another installed repository has the same domain"**. |

---

## 2. Candidate names

### 2.1 Method

For each candidate (repo/PyPI form, then domain with underscores), on 2026-10-28:

- **PyPI**: `https://pypi.org/pypi/<name>/json` (404 means free).
- **npm**: `https://registry.npmjs.org/<name>` (404 means free).
- **GitHub org/user**: `https://github.com/<name>` (404 means free).
- **GitHub repos**: `gh search repos "<name> in:name"`.
- **HA core domain**: the full tree of `homeassistant/components` on `home-assistant/core@dev` (1,563 domains).
- **HACS/Marketplace domain**: `data-v2.hacs.xyz/integration/data.json`, 4,291 integrations with their domains.
- **Web domains**: `dig NS` on `.dev`, `.io` and `.be`. "none" means the domain is probably unregistered; a WHOIS check is still needed.
- **Trademark**: a quick web search only. A proper EUIPO TMview/WIPO search is still needed for the finalists.

None of the candidates clashes with an HA core domain or a HACS catalog domain, so those two columns are omitted from the table.

### 2.2 Candidates

| # | Name (style) | HA domain | PyPI | npm | GH org | GH repos named so | .dev / .io / .be | Notes / rationale |
|---|---|---|---|---|---|---|---|---|
| 1 | **Loxwire** (coined) | `loxwire` | free | free | free | 0 | free / free / free | "Lox" plus wire: the Miniserver's wired world (Tree, Link) carried into HA. It is short, easy to say in NL/DE/EN and unique in every registry. Similar marks: Signify's US mark LUXWIRE (lighting), a different sign and class, so low risk. |
| 2 | **Loxone Local** (descriptive) | `loxone_local` | free | free | free | 1 (unrelated LLM repo) | free | Follows the "LocalTuya", "Midea AC LAN" and "Bambu Lab" custom-integration pattern and is found instantly when searching. Its weakness is that it leads with Loxone's word mark, so it most easily suggests an official product. |
| 3 | **Hausdraht** (German, "house wire") | `hausdraht` | free | free | free | 0 | free | Nods to Loxone's Austrian roots and to wiring a house. It is distinctive, but hard to spell for non-German speakers. |
| 4 | **Loxweave** (coined, metaphor) | `loxweave` | free | free | free | 0 | free | Weaves Loxone controls into HA entities. Softer and more brandable than Loxwire. |
| 5 | **Schakel** (Flemish, "link" / "switch") | `schakel` | free | free | **taken** | ~50 (generic word) | free / taken / taken | Reflects the owner's Flemish heritage, and the double meaning (a chain link, and *schakelaar* = switch) suits the project. It is not unique on GitHub, and English speakers cannot place it. |
| 6 | Loxstream (coined) | `loxstream` | free | free | free | 0 | free | Fits the push/websocket model. Users may confuse it with audio streaming (Audioserver). |
| 7 | Loxsync (coined) | `loxsync` | free | free | free | 0 (1 "loxsyncher") | free | "Sync" suggests cloud or backup sync, which the project does not do. |
| 8 | Loxgate (coined) | `loxgate` | free | free | free | 0 | free | Clashes with Loxone's own "Gate" control type, a real source of confusion. |
| 9 | Loxmesh (coined) | `loxmesh` | free | free | free | 0 | free | "Mesh" suggests Loxone Air or Matter/Thread, which is misleading. |
| 10 | LoxBridge (descriptive) | `loxbridge` | free | free | free | 4 (domolux, Silver-Sky, …) | free | Already used informally by several Loxone projects. Avoid. |
| 11 | Loxone Native (descriptive) | `loxone_native` | free | free | free | 0 | – | Implies an official or first-party product. Avoid. |
| 12 | Loxone Connect (descriptive) | `loxconnect` | free | free | free | 0 | – | Sounds like a Loxone product line (and homebridge-loxone-connect exists). Avoid. |
| 13 | Loxkit (coined) | `loxkit` | free | free | free | 1 (martinwilli/loxkit) | free | Collides with an existing repository. |
| 14 | Loxcore (coined) | `loxcore` | free | free | free | 2 (LoXCore, LoxCore) | – | Collides with existing repositories. |
| 15 | LoxLink | `loxlink` | free | free | free | sarnau/LoxLink (57★) | – | **Reject**: "Link" is a Loxone bus or product, and sarnau's well-known project already uses the name. |
| 16 | Loxhub | `loxhub` | free | free | free | 1 | loxhub.io registered (Austrian registrar) | **Reject**: someone else holds it. |
| 17 | Miniserver | `miniserver` | **taken** | **taken** | taken | many | – | **Reject**: it is Loxone's product name. |
| 18 | Brug (Flemish, "bridge") | `brug` | free | free | taken (brug-be) | 50 | taken ×3 | **Reject**: the name is fully occupied. |
| 19 | Draad (Dutch, "wire") | `draad` | free | **taken** | taken | 20 | taken / free / taken | Weaker Dutch alternative to Hausdraht. |
| 20 | Lintel / Trellis (architecture) | `lintel` / `trellis` | **taken** | **taken** | taken | many | taken | **Reject**: too generic and already taken. |

**Library name.** `aioloxone` is free on PyPI, on GitHub (0 repos), and as `.dev/.io/.be`. It follows the Home Assistant library convention (`aiohue`, `aioshelly`) and says exactly what it is: an asyncio client for Loxone. That is nominative use of the mark (see section 3). `pyloxone-api` belongs to JoDehli (v0.2.4), and `loxone-api` and `loxwebsocket` belong to third parties, so none of those three are available. If the owner wants one brand for everything, `loxwire` itself is free on PyPI. Keeping the library descriptive is still better if the code might go to HA core one day.

### 2.3 Top 5, ranked

1. **Loxwire**: domain `loxwire`, repo `loxwire/loxwire`, library `aioloxone`,
   display name **"Loxwire (Loxone Miniserver)"**. It is free everywhere, short,
   and has no linguistic baggage. The "Lox" prefix is long-standing community
   usage (LoxBerry, LoxWiki, LoxLink, loxforum) that Loxone has tolerated for over
   a decade. It is still a prefix of their mark, so run a TMview search for "LOX*"
   marks in classes 9 and 42 before committing.
2. **Loxone Local**: domain `loxone_local`, best if discoverability matters most.
   Pair it with a strong "unofficial" disclaimer.
3. **Hausdraht**: domain `hausdraht`, the most distinctive name and the least
   trademark-adjacent. Its weakness is pronunciation and spelling.
4. **Loxweave**: domain `loxweave`, a softer alternative to Loxwire with the same
   free registries.
5. **Schakel**: domain `schakel`, the most personal option (Flemish), but the
   least unique on GitHub. Use it only together with a qualifier, for example
   repo `schakel-ha`.

**Search note that applies to all of them.** HA's "Add integration" dialog
matches on the manifest `name`. A name without "Loxone" would make the
integration invisible to anyone searching "Loxone". The manifest `name`
must therefore always contain "Loxone" in a descriptive position, for
example "Loxwire (Loxone Miniserver)", and the README title should read
"Loxwire: Home Assistant integration for Loxone Miniservers".

---

## 3. Trademark

**Loxone's rights.** Loxone Electronics GmbH (Kollerschlag, AT) holds EU word
marks for "Loxone" and several composite marks (for example EUTM 014815708
"Loxone Smart Home. Leben mit Autopilot.", "LOXONE Campus", "Loxone Exo"), plus
national filings such as Canada 1791905. "Autopilot" is part of their slogan and
should be avoided as a name.

**No public licence for third-party software.** Loxone publishes brand rules
only for the "Works with Loxone" (WWLX) certification badge: use only artwork
supplied by Loxone, unmodified, subordinate to your own brand, and only for the
certified product. The Loxone Campus brand manual directs questions to
marketing. Neither document grants open-source projects any right to use the
logo, so **the logo is off limits without written permission**.

**The legal basis for using the word.** Article 14(1)(c) of the EU Trade Mark
Regulation 2017/1001 lets a third party use a mark "for the purpose of
identifying or referring to goods or services as those of the proprietor …
in particular where … necessary to indicate the intended purpose of a product",
provided the use is "in accordance with honest practices". CJEU case law (BMW v
Deenik C-63/97, Gillette C-228/03, Audi v GQ C-334/22) reads this to mean the use
must not suggest a commercial connection or endorsement and must not take unfair
advantage of the mark. In US terms this is nominative fair use. In practice:

- **Do:** "Loxwire, Home Assistant integration for Loxone Miniservers"; write
  "Loxone®" or "Loxone™" on first mention in the README and docs; add a footer
  "Loxone and Miniserver are trademarks of Loxone Electronics GmbH. This project
  is not affiliated with, endorsed by or supported by Loxone."
- **Don't:** name the project "Loxone X"; use Loxone's green logo, typeface or
  colour scheme in the icon, social preview or docs theme; use "official",
  "certified" or the WWLX badge; buy domains containing "loxone".
- **Precedents:** ioBroker.loxone, node-red-contrib-loxone, homebridge-loxone-*,
  Smarteon/loxone-java ("Loxone™ communication protocol") and the old PyLoxone
  all use the word nominatively. Loxone's own `lxcommunicator` reference client
  is MIT-licensed. No takedown of any of these projects could be found.

**Home Assistant brand images.**

- Since HA 2026.3 a custom integration ships `custom_components/<domain>/brand/icon.png` (plus optional `logo.png`, `dark_*` and `@2x` variants). Local images take priority over the CDN, and the `brands` repo's `custom_integrations` folder is now legacy.
- The Marketplace serves catalog icons from the integration's own repository and keeps a **blocklist** with the example reason "Uses the logo of another company". A Loxone-logo icon could therefore be hidden from the catalog.
- Custom integrations must not use Home Assistant branding either.
- Requirements: a square PNG, 256×256 (512×512 for `@2x`), trimmed, transparent, losslessly compressed.

**Recommendation:** commission or draw an original icon (for example a stylised
wire or knot), with its own colour, and keep it clear of Loxone's green square.
If a Loxone logo is ever wanted, write to Loxone marketing and get permission in
writing. A friendly note to Loxone announcing the project (it is not a request)
is optional goodwill.

---

## 4. Licensing

**What Apache-2.0 §4 requires when the new project reuses fork or upstream code:**

1. Ship a copy of the Apache-2.0 licence.
2. Modified files must carry "prominent notices stating that You changed the
   files". A short header or a `CHANGES`/NOTICE statement is enough, for example
   "Portions derived from JoDehli/PyLoxone (Apache-2.0); modified by the Loxwire
   authors".
3. Keep all copyright, patent, trademark and attribution notices from the source.
   There are none in the `.py` files today, but git history is the attribution
   record, so **import the history** instead of copying a snapshot.
4. If the source has a `NOTICE` file, its contents must be carried. Upstream has
   none, but the new project should **create** one:

   ```
   Loxwire
   Copyright 2026 The Loxwire Authors

   This product includes software derived from PyLoxone
   (https://github.com/JoDehli/PyLoxone), Copyright 2019-2026 Joachim Dehli
   and contributors, licensed under the Apache License, Version 2.0.
   ```

**Relicensing.** Apache-2.0 lets you put your *own* modifications under different
terms (§4, last paragraph), but the upstream-derived parts stay Apache-2.0.
Under §5 ("inbound = outbound") the ~38 contributors' code is Apache-2.0 too.
Moving the reused code to MIT, GPL or anything else would need every
contributor's consent, which is not realistic. Apache-2.0 is a good licence
anyway: it carries an explicit patent grant, Home Assistant core uses it, and it
is compatible with GPLv3 downstream.

**Clean-room rewrite.** None is needed for licensing, because Apache-2.0 allows
reuse. Rewrite only for engineering reasons. Two narrow checks are still worth
doing:

- Confirm that nothing was **translated from the openHAB Loxone binding**
  (EPL-2.0, which is file-level copyleft). Protocol knowledge is fine; translated
  code would put that file under EPL-2.0 obligations. Search the history of the
  token/crypto code paths before the rework starts.
- Anything copied from Loxone's PDF documentation (structure file, command
  tables) should be facts and short excerpts, not long verbatim text. Prefer
  linking to the docs.

**Contributor terms: DCO, not CLA.** A CLA puts off casual contributors and only
pays off if the owner wants to relicense or dual-license later, which Apache-2.0
already makes unnecessary. The Developer Certificate of Origin (`Signed-off-by:`
trailer, enforced by the DCO GitHub App) is light, and it states the one thing
that matters with AI-generated code: the contributor has the right to submit it.

**Licence recommendation:** Apache-2.0 for both the library (`aioloxone`) and the
integration, with SPDX headers (`# SPDX-License-Identifier: Apache-2.0`) in new
files, a `NOTICE` as above, and REUSE-compliant metadata if desired.

---

## 5. Governance and community

### 5.1 Repository layout

- **A GitHub organisation (`loxwire`), not a personal account.** Repositories
  survive maintainer changes, Dave and future maintainers can get scoped rights
  (triage, a team for the Audioserver area), and the org page carries the brand.
  The owner stays the sole org owner. Add a second owner only once trust is
  established, and enable 2FA enforcement.
- **Not a GitHub fork.** Create fresh repositories and push the fork's history
  into them (`git push --mirror` of the selected branches). That keeps blame and
  attribution while leaving the fork network: GitHub de-prioritises forks in
  search, and some catalog tooling treats forks with suspicion. GitHub Support
  can also detach the existing fork if renaming in place is preferred, but a new
  repository is cleaner because the old one must keep serving existing users
  (section 6).
- **Two repositories, `aioloxone` and `loxwire`.** HA core requires the protocol
  library to be published separately on PyPI, so a separate repo keeps that path
  open. It also gives the library its own semver and changelog, and lets
  non-HA consumers (CLI, MCP server, Node-RED bridges) use it. The integration
  pins `aioloxone==x.y.z` in `manifest.json` `requirements`. If a single
  maintainer finds two repos too heavy at first, a monorepo with
  `packages/aioloxone` and `custom_components/loxwire` works with HACS, since
  HACS only cares about `custom_components/` at the root. Split it before
  1.0.
- **Optional third repo** for the docs site (or a `docs/` folder in the
  integration repo).

### 5.2 Files and process

| Item | Recommendation |
|---|---|
| `CODEOWNERS` | `* @alxzndr`. Once Dave has landed reviewed PRs, add `/custom_components/loxwire/media_player.py @dave` and the Audioserver modules in `aioloxone`. Branch protection on `main`: one approving review from a code owner, required CI (pytest against real HA, hassfest, HACS action, ruff, mypy), and linear history. |
| `CONTRIBUTING.md` | Setup, the test policy (real `hass` fixture, no mocks of HA internals, as in the project memory), the live-check checklist, commit style, DCO. |
| AI-assisted contributions | Allowed and expected, with conditions. (1) **Disclose** with an `Assisted-by:` or `Co-Authored-By:` trailer; the fork already does this. (2) A **human is accountable**: the submitter has read every line, can explain it in review, and signs the DCO. (3) **No autonomous agents** opening issues or PRs or commenting without a human sending each one. (4) Protocol or hardware changes need **evidence from a real device**: redacted websocket captures or structure-file excerpts committed as test fixtures, plus the live-check entry. This is where Dave's Audioserver hardware is valuable, because no maintainer can verify Audioserver behaviour otherwise. (5) PRs stay small and on one topic; generated churn (mass reformatting, speculative refactors) is closed. (6) The repo carries a `CLAUDE.md` / `AGENTS.md` describing the architecture, test commands and rules, so contributors' agents work the project's way. |
| `SECURITY.md` | Enable GitHub private vulnerability reporting. Scope: credential handling, token storage, TLS/`ws://` downgrade, diagnostics redaction. Acknowledge within 7 days, aim to fix within 90. Never ask for Miniserver credentials in issues. |
| Issue forms | Bug (HA version, integration version, Miniserver generation and firmware, install source, **diagnostics download attached**, debug log), new control type (control type name, redacted structure-file JSON for that control), Audioserver/Intercom (hardware revision). `config.yml` sends questions to Discussions. |
| Discussions | Q&A, Ideas, Show-and-tell, Announcements (locked). A pinned **Roadmap** discussion, mirrored by a GitHub Project board. |
| Releases | Conventional commits with release-please, or a manual changelog; SemVer. **A full GitHub release, not just a tag** (the Marketplace requires it). PyPI publishing through **trusted publishing (OIDC)**, with no tokens. Pre-releases as `-beta.N`, which HACS/Marketplace users can opt into. Keep a release-notes template with a "Breaking / Migration" section. |
| Docs site | MkDocs Material on GitHub Pages at `loxwire.github.io` or a custom `loxwire.dev`, which was free on 2026-10-28. Sections: install, migration from PyLoxone, control-type matrix, services/events, troubleshooting, protocol notes, contributing. |
| Funding | GitHub Sponsors on the org, plus `FUNDING.yml`. Keep the "support the original author" link to JoDehli's Buy Me a Coffee; it costs nothing and earns goodwill. |
| Code of conduct | Contributor Covenant 2.1. |

---

## 6. Migrating existing users

### 6.1 The domain decision

**Option A: keep `loxone`.**

- Advantages: zero-touch migration. Users swap the repository; entities,
  devices and automations stay, because the domain and unique_ids are unchanged.
- Disadvantages:
  - Three projects already claim `loxone`. The Marketplace refuses to install a
    repository whose domain another installed repository already holds, so users
    must uninstall first.
  - Bug reports, logs (`custom_components.loxone`) and brand images become
    ambiguous.
  - The config-entry version arms race continues (fork v5, upstream v4, smartmacherei ?).
  - The project gets no identity of its own.
  - It squats the name a future HA core integration for Loxone would naturally use.

**Option B: new domain (`loxwire`) with an explicit takeover.** This is
recommended. It makes a clean break, lets old and new be installed side by
side during the switch (so rollback works), and gives the project its own
identity. The cost is a one-time migration the project has to build and test
properly.

### 6.2 What a domain change touches

| Thing | Keyed by | Survives the takeover? |
|---|---|---|
| Entity registry entry (name, icon, area, disabled state, aliases, labels, options) | `(entity domain, platform = integration domain, unique_id)` | **Yes**, if moved with `EntityRegistry.async_update_entity_platform(entity_id, "loxwire", new_config_entry_id=…, new_unique_id=…)`. That core helper exists for exactly this case and requires the entity **not to be loaded** (the old entry must be unloaded or disabled first). |
| entity_id, and therefore recorder history, long-term statistics, energy dashboard, Lovelace, `entity_id` triggers and conditions | entity_id | **Yes**, because entity_ids are preserved |
| Device registry entry (area, name_by_user, labels, device_id) | identifiers `{(domain, id)}` plus config entry | **Yes**, with `DeviceRegistry.async_update_device(device_id, new_config_entry_id=…, new_identifiers=…)`. Core dev (Oct 2026) now models one config entry per device and deprecates the `add_/remove_config_entry_id` pair. Check this against the minimum HA version the project supports. |
| Device triggers, conditions and actions in automations | `device_id` **and** `domain: loxone` in the trigger config | **No.** The device_id survives but the `domain:` key changes. Detect these and report them in a repair issue. |
| Service calls `loxone.*` in automations and scripts | service domain | **No.** Detect and report them, and optionally register temporary aliases (6.4). |
| Events `loxone_event` and similar | event type | **No**, unless a compatibility option fires both event types for one release cycle. |
| Config entry (host, credentials, options) | domain | Copied into a new entry. The old entry is disabled, not deleted, until the user confirms. |
| `logger:` YAML for `custom_components.loxone` | module path | No, so document it. |
| Repairs issued under `loxone` | domain | Stay with the old entry and disappear when it is removed. |

**Precedents.**

- **HACS to Marketplace, HA core 2026.11.** `homeassistant/components/marketplace/migration.py`
  adopts the legacy `hacs` entities with `async_update_entity_platform`, rewrites
  device identifiers, deletes old repair issues, and removes leftovers. The
  config entry itself is handed over by the loader through
  `BLOCKED_CUSTOM_INTEGRATIONS[...].replaced_by`. That loader hook is
  **core-only** and not available to custom-to-custom renames, but the
  registry part is a model to copy.
- **TrueNAS (`truenas` to `truenas_ce`, custom).** Its config flow offers "Take over
  existing configuration", which:
  - disables the old entry,
  - re-attaches entity ids and history,
  - writes a safety snapshot to `.storage` and keeps a reverse map on the entry,
  - offers a "Roll back migration" button for as long as the old integration is
    still installed.
- **Home Environment Manager (`air_quality_advisor` to `environment_manager`).**
  Idempotent migration, legacy service aliases, dual frontend URLs, and tests
  on HA 2026.10.

### 6.3 Recommended plan, step by step

**Phase 0: preparation, in the new project before its first release.**

1. Fix the README attribution (Joachim Dehli). Freeze unique_id semantics: keep
   `uuidAction`, or define a deterministic mapping such as
   `"{serial}:{uuidAction}"` and pass it as `new_unique_id` during takeover.
2. Implement `takeover.py` in the new integration:
   - **Find:** `hass.config_entries.async_entries("loxone")` returns old entries
     even if the old code is gone, because entries live in `.storage`. Read
     credentials from `data` (fork v5), or from `options` (upstream v4 and
     earlier), and handle both shapes.
   - **Flow:** a `user` step that lists the old entries, an `import`/discovery
     step (see step 4), and a confirmation step that warns about device
     triggers and services.
   - **Pre-flight:** check that the old entry is not loaded (otherwise set
     `disabled_by=USER` and wait for the unload). Check for unique_id conflicts
     with `async_get_entity_id(domain, "loxwire", uid)`. Write a JSON snapshot of
     every entity and device record the takeover will touch to
     `.storage/loxwire.takeover.<old_entry_id>`.
   - **Create** the new entry with `data["migrated_from"] = old_entry_id`. In
     `async_setup_entry`, **before** forwarding platforms, adopt the entities and
     devices (the Marketplace pattern) and leave the old entry disabled.
   - **Scan** automations and scripts (`automation`/`script` config and
     `.storage` for UI-made ones) for `loxone.` services, `domain: loxone` device
     triggers and conditions, and `loxone_event`. Raise one fixable **repair
     issue** that lists each item with a link.
   - **Finish:** a repair issue "Old Loxone entry can be removed" whose fix
     flow deletes the disabled old entry after the user confirms. Moved
     registry records are no longer linked to it, so they survive.
3. Tests, using the real `hass` fixture:
   - Fixtures of real `.storage` files from upstream v4, fork v5 and a
     multi-Miniserver setup.
   - Assert that entity_id, area, name, disabled state, statistics metadata and
     device_id are unchanged.
   - Check idempotency: a restart halfway through, then running the takeover
     twice.
   - Check rollback.
   - Run against the minimum and latest HA versions.
4. **Bridge release of the old fork** (alxzndr/PyLoxone 1.2.0, the last
   feature-frozen release):
   - It raises a non-fixable repair issue: "This integration continues as
     Loxwire. Install it from the Marketplace, then follow the link."
   - If `loxwire` is installed, it calls
     `hass.config_entries.flow.async_init("loxwire", context={"source": "import"}, data={"entry_id": …})`,
     so a "Discovered: Loxwire" card appears. Nothing happens without the
     user's click.
   - It changes no data.

**Phase 1: soft launch (beta).**

5. Publish `aioloxone` 0.x on PyPI and Loxwire `0.9.0-beta.1` as a custom
   repository. Run the takeover on the owner's own house (after a
   full HA backup) and on Dave's Audioserver setup. Fix what breaks.

**Phase 2: general availability.**

6. Release Loxwire 1.0.0 and submit it to `hacs/default`. The checks need a repo
   description, topics, issues enabled, a README with images, the HACS action and
   hassfest passing, a `brand/icon.png`, and a full GitHub release.
7. Release the fork bridge 1.2.0 the same day, then announce (section 7).

**Phase 3: sunset.**

8. Fork 1.2.x gets critical security fixes only, for 6 months. After that,
   archive alxzndr/PyLoxone with a pointer README. Do not delete it: existing
   HACS custom-repository installs keep working read-only. Archiving also
   satisfies the Marketplace rule that the catalog has no archived repos, which
   is irrelevant here since the fork is not in it.

**User steps, as the migration doc should give them:**

1. Make a full backup.
2. Install Loxwire, then restart.
3. Accept the "Discovered: Loxwire, take over" card, or go to Add integration →
   Loxwire → "Take over existing Loxone configuration".
4. Review the repair issue that lists automations to update.
5. Watch for a few days, then use the repair "Remove old Loxone entry", and
   uninstall the old integration in the Marketplace.

### 6.4 Compatibility shims (one release cycle, opt-in)

- **Event alias.** Option "Also fire legacy `loxone_event`", off for new installs
  and on for taken-over ones. It produces a deprecation repair after 3 months.
- **Service aliases.** Register `loxone.<service>` forwarding to `loxwire.<service>`
  **only if** no `loxone` integration is loaded (check
  `hass.config_entries.async_loaded_entries("loxone")`, or whether the service
  already exists). Without that check the two would collide. Remove the aliases
  in the next minor release.
- Device triggers cannot be aliased cleanly. List them in the repair issue.

### 6.5 Rollback

- **While the old integration is still installed and its entry is only
  disabled:** the "Roll back takeover" button (a diagnostic button entity on the
  hub device, or a repair fix flow) does the following:
  1. Unloads and removes the Loxwire entry, but first moves every entity and
     device in the snapshot back with `async_update_entity_platform(…, "loxone", new_config_entry_id=old_id, new_unique_id=old_uid)`.
  2. Restores the device identifiers.
  3. Re-enables the old entry.

  Because entity_ids never changed, history continues on both sides.
- **After the old entry was removed:** restore the HA backup taken in step 1,
  which is the documented way back. Upstream users also have the existing v5
  one-way door; the migration doc should repeat that warning.
- The takeover never writes to the Miniserver, so there is nothing to roll back
  on the device side.

### 6.6 HACS and Marketplace notes

- With a new domain, old and new can be installed **side by side**. Only the
  same domain is blocked, so the takeover and rollback above are possible.
  Duplicate domains do exist in the catalog (for example `govee`, `traeger`,
  `scheduler`); the block applies at install time only.
- During the overlap, **do not run both entries connected** to the same
  Miniserver longer than necessary: it doubles websocket sessions (Gen 1 has
  tight connection limits) and creates duplicate commands. Disabling the old
  entry in the takeover handles this.
- Users coming from **smartmacherei** (also `loxone`) can use the same takeover.
  Their entry shape and unique_ids differ, so detect them by manifest and data
  keys and either support them explicitly (with fixtures) or refuse with a
  clear message.
- **Timing:** HA 2026.11 releases in early November and converts HACS installs
  to the Marketplace. Release after 2026.11.1, so that the install
  instructions and screenshots show "Settings → Marketplace" and not HACS.

---

## 7. Communication

**Order of operations:**

1. **JoDehli first, privately.** The fork collaborates with upstream (PR #526 and
   the review drafts from 2026-10-06). A private message or email to Joachim
   before anything public should do four things:
   - explain the rework and the new name;
   - offer co-maintainership or an advisory role;
   - ask whether he would link to it from upstream's README;
   - state that the new project credits PyLoxone in its NOTICE, README and docs,
     and keeps the "buy JoDehli a coffee" link.

   Do not post the drafted PR reviews as part of this.
2. **Dave**: invite him as an early tester and collaborator for the Audioserver
   area before launch.
3. **Fork README banner** at the bridge release:
   > **PyLoxone (this fork) continues as [Loxwire](https://github.com/loxwire/loxwire).**
   > Loxwire uses its own domain and takes over your existing setup, keeping
   > entity ids and history: see the [migration guide](…). This repository gets
   > security fixes until 2027-05 and will then be archived.
4. **HA Community forum:** a new thread in *Custom Integrations* ("Loxwire: a
   local-push Loxone Miniserver integration, successor to the PyLoxone fork").
   Include what's new, migration steps, the trademark disclaimer and links. Post
   a short pointer in any existing PyLoxone threads; don't hijack them.
5. **Loxone community:** LoxForum (German) and the LoxWiki "Home Assistant" page.
   Ask the wiki maintainers to add the project; don't edit it unilaterally.
6. Optionally, a courtesy note to Loxone (marketing/partner contact) with the
   disclaimer, as goodwill. Do not ask for endorsement.

**Positioning statement (draft):**

> **Loxwire** connects Loxone Miniservers to Home Assistant over the
> Miniserver's own encrypted websocket: no cloud, no polling, no virtual-input
> plumbing. Every supported Loxone control becomes a native Home Assistant
> entity that updates the moment the Miniserver pushes a change, grouped by the
> Miniserver's own rooms and devices. It grew out of PyLoxone, the community
> integration by Joachim Dehli, and is rebuilt around a standalone async library
> (`aioloxone`), tested against real Home Assistant and real Loxone hardware.
> Loxwire is an independent open-source project (Apache-2.0) and is not
> affiliated with Loxone Electronics GmbH.

Compared with the alternatives: Matter (built into Loxone) exposes a small subset
of controls; REST and virtual inputs are one-way and manual; Loxwire is
bidirectional, push-based and covers the full structure file.

---

## 8. Open items before committing to the name

- Run an EUIPO TMview / WIPO Global Brand Database search for "LOXWIRE" and for
  "LOX*" marks in classes 9, 38 and 42. This could not be done programmatically.
- Check WHOIS for `loxwire.dev` (DNS showed no NS on 2026-10-28) and register it,
  together with the GitHub org `loxwire` and the PyPI name `aioloxone`, on the
  same day. A PyPI name can be reserved with a 0.0.1 placeholder; GitHub orgs
  are free.
- Review the history of the token/crypto code for anything translated from the
  openHAB binding (EPL-2.0).
- Confirm the device-registry "one config entry per device" API against the
  minimum HA version the new project supports.

---

## Sources

- Fork repository: `LICENSE`, `README.md`, `custom_components/loxone/manifest.json`, `config_flow.py`, `docs/fork-vs-upstream.md`, git log (local, read-only)
- HACS catalog data: https://data-v2.hacs.xyz/integration/data.json ; default list https://github.com/hacs/default ; removed list `hacs/default/removed`
- HA core components tree, `homeassistant/loader.py` (`BLOCKED_CUSTOM_INTEGRATIONS`, `replaced_by`), `helpers/entity_registry.py` (`async_update_entity_platform`), `helpers/device_registry.py` (`async_update_device`, `new_config_entry_id`), `components/marketplace/migration.py`: https://github.com/home-assistant/core (dev, 2026-10-28)
- Brands README and Marketplace icon blocklist: https://github.com/home-assistant/brands
- [Custom integrations can now ship their own brand images (2026-02-24)](https://contributors.home-assistant.io/blog/2026/02/24/brands-proxy-api/)
- [HACS is now the Home Assistant Marketplace (frenck)](https://frenck.dev/hacs-is-now-the-home-assistant-marketplace/) ; [hacs/integration#5590](https://github.com/hacs/integration/issues/5590)
- [Marketplace docs](https://contributors.home-assistant.io/marketplace) ; [catalog guide](https://contributors.home-assistant.io/marketplace/guides/catalog/) ; [validation reference](https://contributors.home-assistant.io/marketplace/reference/validation/)
- [New entity lifecycle hooks (2026-10-12)](https://contributors.home-assistant.io/blog/2026/10/12/new-entity-lifecycle-hooks/)
- [TrueNAS domain migration doc](https://github.com/kayl-codes/homeassistant-truenas/blob/master/docs/migration.md) ; [Home Environment Manager domain migration](https://github.com/Chreece/HA-Home-Environment-Manager/issues/15)
- [Works with Loxone guidelines (PDF)](https://api.library.loxone.com/files/global/WWLX-Guidline-V1-3.pdf) ; [Loxone Campus brand manual](https://www.loxone-campus.com/en/brand-manual/) ; [EUTM 014815708](https://www.trademarkelite.com/europe/trademark/trademark-detail/014815708/Loxone-Smart-Home-Leben-mit-Autopilot-) ; [CIPO 1791905](http://www.ic.gc.ca/app/opic-cipo/trdmrks/srch/viewTrademark.html?Open=1&id=1791905-00&lang=eng)
- [EU referential use, Audi v GQ commentary (Fieldfisher)](https://www.fieldfisher.com/en/services/intellectual-property/intellectual-property-blog/running-rings-around-referential-use-of-trade-marks-the-cjeus-decision-in-audi-v-gq) ; [Bird & Bird on referential use](https://brandwrites.twobirds.com/post/102nqfm/how-grilles-and-giftcards-brought-some-clarity-to-referential-use-of-trade-mar)
- [smartmacherei Loxone fork forum thread](https://community.home-assistant.io/t/loxone-miniserver-integration-real-time-over-udp-all-your-loxone-devices-grouped-by-hardware-and-ha-loxone-with-a-label-fork-of-pyloxone-v1-7-1/1025120) ; [LoxWiki Home Assistant page](https://loxwiki.atlassian.net/wiki/spaces/LOX/pages/1536590990/Home+Assistant)
- AI contribution policies: [Assisted-by trailer overview](https://allthingsopen.org/articles/open-source-ai-contributions-assisted-by-git-trailer-standard) ; [AI policy landscape (arXiv 2609.07542)](https://arxiv.org/html/2609.07542)
- PyPI JSON API (`pyloxone-api`, `loxone-api`, `loxwebsocket` and every candidate), npm registry, GitHub search, DNS NS lookups: all queried 2026-10-28
