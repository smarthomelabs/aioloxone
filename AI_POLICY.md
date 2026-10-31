# AI policy

This project is developed with AI coding assistants and accepts contributions
made with them. These rules follow the Open Home Foundation's AI policy for
Home Assistant (<https://contributors.home-assistant.io/start/ai-policy>), so
that code written here can later be offered to Home Assistant core without
rework, and add the project's own rules.

## The Open Home Foundation rules, as they apply here

1. **A human is accountable for every contribution.** The person who opens a
   pull request has read and understood every line, can explain it in review
   in their own words, and signs the Developer Certificate of Origin
   themselves (`git commit -s`).
2. **No autonomous agents towards people.** An AI agent never opens, comments
   on or closes issues or pull requests, never answers maintainers or users,
   and never publishes anything. A human sends every such interaction.
3. **Disclose AI help.** The pull-request description says which assistant
   helped and with what. Quoted AI output in an issue or review is marked as
   such.
4. **Quality over volume.** Pull requests are small and single-topic.
   Generated churn (mass reformatting, speculative refactors, drive-by
   rewrites) is closed without review.

## This project's additions

5. **No AI attribution trailers in commits.** Commit messages carry neither
   `Co-Authored-By:` nor `Assisted-by:` lines; the only trailer is the human's
   `Signed-off-by:`. The guards and the `protected-files` hook refuse commits
   that add such trailers. Disclosure happens once, in the pull-request
   description (rule 3).
6. **Evidence for hardware behaviour.** A claim about how a Miniserver behaves
   needs a source: the Loxone documentation, a recorded and redacted capture,
   or a live check run by a human. Inferred behaviour sits behind a named
   helper with a `LIVE-CHECKS.md` entry.
7. **No contact with production systems.** Agents never connect to the
   owner's or anyone's live Miniserver or Home Assistant. Tests use the fake
   Miniserver and recorded frames.
8. **Secrets stay out.** Tokens, hashes, visualisation passwords, NFC codes
   and tags, real serials, addresses and house names never appear in code,
   fixtures, logs, commit text or pull requests.

Rules for agents themselves are in `AGENTS.md`; rules for people are in
`CONTRIBUTING.md`.
