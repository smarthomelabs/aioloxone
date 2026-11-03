# Transport, bootstrap, authentication and encryption

Every row carries its evidence tag. [D] = v17 PDFs, [O] = observed on the maintainer's
Gen 1 Miniserver (fw 17.2.8.28), [R] = Loxone Config 17.2.8.28, [X] = other
implementation, [I] = inferred.

## Transports and ports

| Item | Fact | Tag |
|---|---|---|
| Websocket path | `ws[s]://{host}:{port}/ws/rfc6455`, subprotocol `remotecontrol` | D |
| HTTP API | `GET /jdev/...` (JSON) or `/dev/...` (XML, deprecated); the reply echoes `dev/...` | D |
| Methods | GET only; `POST` answers `501 Not Implemented` | O |
| TLS | Gen 2 and Compact only. Gen 1 has none; its protection is application-layer AES | D |
| TLS hostname | certificates cover hostnames only: `{ip-with-dashes}.{snr}.dyndns.loxonecloud.com:{port}`, also usable locally while the CloudDNS certificate is in place. A custom certificate plus an IP connection fails verification | D |
| TLS discovery | `GET /jdev/cfg/apiKey` → `httpsStatus` (1 = TLS available, 2 = certificate expired) | D |
| Port 443 | may serve **plain HTTP** (Gen 1: `https://` fails with `WRONG_VERSION_NUMBER`). Never infer TLS from the port | O |
| `/api/*`, `/web/*` | need the web interface (HTML 404 otherwise); `/data/LoxAPP3.json` works without it | O |
| Concurrency | 31 websocket clients with live status ("event slots", `hasEventSlots` in `jdev/cfg/api`); HTTP 48 (Gen 1) / 256 (Gen 2). Full → code 901 or close code 4008 | D |
| Idle timeout | the Miniserver closes a socket silent for 5 min; `keepalive` → header identifier 6 | D |
| Auth deadline | authenticate within the first few seconds, else `420` and close; other commands before auth get `400` | D |
| Case | routes and command words case-insensitive; path arguments (usernames) case-sensitive | O |

aiohttp settings that follow from this (library contract): `heartbeat=None` with
`autoping=True` (the Loxone keepalive is the single liveness channel; a websocket-level
ping with a late pong has publicly been reported to kill healthy connections of this
protocol family with a 1011 and no usable diagnostics — external defect-tracker reports
read as history, not as captures [P — `docs/spec/transport.md` §6.2; the open hardware
question is **F#10** in `LIVE-CHECKS.md`]), `compress=0`, and one named `max_msg_size`
constant (default 5 MiB — `docs/spec/transport.md` §6.5; large structures exceed 4 MiB
defaults is [I]; openHAB hit 3 MB / 512 KB limits [X]).

## Discovery

| Mechanism | Fact | Tag |
|---|---|---|
| LoxLIVE broadcast | send `0x00` to UDP 255.255.255.255:7070, listen on 7071 for `LoxLIVE: … ip:port (Mac …)`; Config itself does not use it | O (older captures) / R — whether current firmware still answers this form is open live check **F#20** in `LIVE-CHECKS.md`; the reply parse sits behind one helper, `parse_discovery_response` |
| Config's method | ICMP + ARP sweep, then `GET /jdev/sys/searchdata` | R/O |
| MAC = serial | `msInfo.serialNr` is the MAC without colons; `jdev/cfg/api` `snr` has colons. OUI `50:4F:94` (Gen 2) | O |
| Gen 1 OUI `EE:E0:00` | | I |
| mDNS | no Loxone-specific service type | R |
| HA `dhcp` matcher `504F94*` | cheap and reliable; other Loxone devices share the OUI, so probe `/jdev/cfg/apiKey` | I |

## External access

| Path | Request → response | Tag |
|---|---|---|
| CloudDNS (deprecated 2026) | `dns.loxonecloud.com/?getip&snr={snr}&json=true` → `{Code, IP, PortOpen, LastUpdated, IPHTTPS, PortOpenHTTPS}`; codes 200/403/405/409/412/418/481/482/483 | D |
| Remote Connect ≥ 17.0 | `connect.loxonecloud.com/{snr}` → 307 Location; `/getip?snr=` → `{"url": …}`; errors 400/404/500/504 | D |
| Remote Connect < 17 | same host, old response; HTTPS/WSS only; no Gen 1; supported "at least until end of 2026" | D |
| Websocket via cloud | resolve first: the websocket does **not** follow redirects | D |

## Bootstrap order

1. `GET /jdev/cfg/apiKey` → `snr`, `version`, `key` (hex), `httpsStatus`, `local`,
   `isInTrust` [D][O]. Reachability probe and firmware source: `msInfo` has no firmware
   field on fw 17 [O].
2. Without TLS, fetch the public key: `jdev/sys/getcertificate` [D] or
   `jdev/sys/getPublicKey` (still live) [D][O]. The PEM is labelled `CERTIFICATE` but is a
   1024-bit RSA SubjectPublicKeyInfo on one line: strip the markers, rejoin, import as SPKI [O].
3. Open the websocket, generate AES-256 key + IV, RSA-PKCS1v1.5-encrypt `"{key}:{iv}"`, send
   `jdev/sys/keyexchange/{b64}` [D].
4. Authenticate: `authwithtoken/{hash}/{user}`, or `getkey2` + `getjwt` [D].
5. `jdev/sps/LoxAPPversion3` → compare with the cached `lastModified`; download
   `data/LoxAPP3.json` only on change [D].
6. `jdev/sps/enablebinstatusupdate` → initial value, text, daytimer and weather tables, then
   deltas [D]. Websocket-only: over HTTP it answers HTML 404 on fw 17 [O].
7. Keepalive every ≤ 60 s. Library default: 30 s keepalive, socket declared dead after 90 s
   without any frame [O — tuning constants per `docs/spec/transport.md` §6.2–6.4; the
   no-library-ping policy is §6.2].

## Authentication

| Step | Wire form | Notes | Tag |
|---|---|---|---|
| Challenge | `jdev/sys/getkey2/{user}` → `{key, salt, hashAlg}` | hex; **`hashAlg` varies per response** (a real user got SHA1, an unknown name SHA256); the salt is a nonce, never cache it | D/O |
| Password hash | `pwHash = UPPER(hashAlg("{password}:{userSalt}"))` | | D |
| Login hash | `hash = HMAC-{SHA1\|SHA256}(key=hexdecode(key), "{user}:{pwHash}")` → hex, case unchanged | | D |
| Token | `jdev/sys/getjwt/{hash}/{user}/{permission}/{clientUuid}/{info}` | must be sent encrypted (plain → 400). Returns `token`, `validUntil` (s since 2009 UTC), `tokenRights`, `unsecurePass`, `key` | D |
| Permissions | 2 = web (short), 4 = app (weeks); Admin 1, Config 8, Sys-WS 0x100, User-Mgmt 0x800, Trust-JWT 0x4000; 0 = Intercom Gen 2 token | | D |
| Token hash | `?tokenHash=true` (≥ 12.2.10.6); `?authHash=True` (≥ 12.2) | | D |
| Use | websocket `authwithtoken/{hash}/{user}`; HTTP `?autht={hash}&user={user}` | | D |
| Refresh | `jdev/sys/refreshjwt/{tokenHash}/{user}` (websocket) | legacy `gettoken`/`refreshtoken` deprecated | D |
| Check | `jdev/sys/checktoken/{tokenHash}/{user}` — use at start instead of a blind refresh | | D |
| Kill | `jdev/sys/killtoken/{tokenHash}/{user}` — send encrypted; only on entry removal, never on reload or after a failed refresh | | D / X |
| Refresh timing | `min(0.9 × remaining, 1 day)`; do not kill the token when a refresh fails for connection reasons | | X (lxcommunicator) |
| Observed lifetime | refresh about every 5 h with permission 2 | | O |

**Pitfall [O]:** `getvisusalt`/`getkey2` never reject an unknown or mis-cased user. The
failure appears later as a wrong-password 401, which would send a reauth flow after a
*username* problem. Discriminator: two calls in a row; if the salt changes and `hashAlg`
is SHA256, the user is unknown [O].

**Transient 401 during a Miniserver reboot** is retried with bounded escalation to reauth;
an unbounded wait once left an installation dead for 10.5 h [I — external incident history,
no `LC-` id of its own; policy `docs/spec/transport.md` §7].

## Encryption

| Item | Fact | Tag |
|---|---|---|
| Encrypted command | `jdev/sys/enc/{urlenc(b64(AES-CBC("salt/{salt}/{cmd}")))}`; `fenc` also encrypts the reply | D |
| Salt rotation | `nextSalt/{old}/{new}/{cmd}`; rotate at least once per hour, optionally after a bounded (tunable) command count, never on a closed socket; a reconnect starts a fresh salt | D + P — `docs/spec/auth.md` §5.2 |
| Cipher | AES-256-CBC, zero-byte padding, 16-byte IV; RSA-ECB-PKCS1 for the key exchange | D |
| Not for | icons, files, statistics | D |
| Need | optional over TLS since 11.2; HTTP-only Gen 1 still needs it for `getjwt` | D |
| Library choice | `cryptography` (ships with HA) for AES-CBC, RSA PKCS#1 v1.5, HMAC-SHA1/256; no pycryptodome | project rule |

## Secured commands

| Item | Fact | Tag |
|---|---|---|
| Flow | `getvisusalt/{user}` → `{key, salt, hashAlg}`; `visuHash = UPPER(hashAlg("{visuPw}:{salt}"))`; `hash = HMAC(key, visuHash)`; send `jdev/sps/ios/{hash}/{uuid}/{cmd}` | D |
| Result | `Code 200` = accepted, **`Code 500` = wrong password** | D |
| Check only (≥ 16.0) | `jdev/sps/checkuservisupwd/{hash}` validates without acting; use it in a config/options flow | D |
| Owner | the visualisation password belongs to a *user* (`visupass`); `isSecured` belongs to a *control* | R |
| Config binary | `jdev/sps/ios` does not appear in Config 17.2.8.28 (absence, not proof; still specified in v17) | R |
| Queue | secured commands queue their *parameters* and expire after 30 s, so a gate never opens late | P — `docs/spec/transport.md` §5.3 (`SECURED_COMMAND_TIMEOUT`) + D v16 p. 14 |
| Secured details | `jdev/sps/io/{uuid}/securedDetails`, requested encrypted: intercom `videoInfo` (`streamUrl`, `alertImage`, `user`, `pass`), `audioInfo` (SIP) | D |
| Credentials in commands | path-segment credentials are percent-encoded **UTF-8** first; the server may expect latin-1 for non-ASCII names — open question **F#8** in `LIVE-CHECKS.md`; `percent_encode_credential` and the password-hash input encoding are the two switch-points | I — `docs/spec/auth.md` §3.5; verification-debt row 12 |
