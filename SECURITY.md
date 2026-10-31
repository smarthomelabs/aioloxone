# Security policy

## Supported versions

Pre-1.0: only the latest release receives security fixes. From 1.0 the
latest minor line is supported, and security fixes are backported at the
maintainers' discretion.

## Reporting a vulnerability

Use GitHub's **private vulnerability reporting** on this repository
(Security → Report a vulnerability). Do not open a public issue for a
security problem.

Expect an acknowledgement within 7 days and a fix or coordinated disclosure
plan within 90 days.

## Scope

In scope:

- credential handling in the auth and token code paths (password hashing,
  `getkey2`/`getjwt`/`refreshjwt` exchanges, token persistence),
- token storage: which callbacks and persistence hooks see raw tokens,
- transport security: TLS handling and downgrade to plain `ws://` /
  `http://`, including the cloud-redirect path,
- redaction: secrets (passwords, tokens, hashes, NFC codes) leaking into
  logs, `repr()`, subscriber callbacks or captured frames,
- parsing of untrusted network input (framing, binary tables, structure
  file) leading to memory-safety or denial-of-service issues.

Out of scope:

- Home Assistant storage, UI or event-bus behaviour — that is the
  `ha-loxone-miniserver` repository,
- physical access to the Miniserver or the LAN,
- Loxone firmware bugs, unless they turn a library default into an
  insecure configuration.

Never include real Miniserver credentials, tokens, hashes or NFC codes in a
report — redact them or describe the shape only.
