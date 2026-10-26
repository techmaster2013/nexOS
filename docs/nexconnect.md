# nexConnect (planned)

nexConnect will connect nexOS to other nex devices, first nexPhone OS
(prototype hardware: PiPhone). **Nothing is implemented yet**: nexOS ships no
nexConnect service, UI or open port. This document records the intended
architecture so the first implementation is small, real and secure.

## Goals, in order

1. Discover a nexPhone on the same network and pair it **with explicit user
   confirmation on both devices**.
2. Send files both ways.
3. Phone notifications on the desktop; shared clipboard.
4. Later: media control, "find my phone", running nexStore apps across
   devices, myVenura-backed sync (only once myVenura exists).

## Recommended approach: speak the KDE Connect protocol

Writing a new pairing and encryption protocol is the riskiest part of this
project. The KDE Connect protocol already solves it and is open, documented
and widely deployed:

- Devices announce themselves over UDP broadcast/mDNS on the local network
  (ports 1714–1764) with an identity packet (device id, name, type,
  capabilities).
- All traffic after discovery uses TLS with a per-device self-signed
  certificate. Pairing is a user-confirmed request; both devices show a
  verification key derived from the two certificates, and the peer's
  certificate is pinned from then on. Unpaired devices can only request
  pairing.
- Features are plugins exchanging typed JSON packets (`kdeconnect.share`,
  `kdeconnect.notification`, `kdeconnect.clipboard`, …), so nexConnect can
  add `nex.*` packet types without forking the core.

On nexOS the desktop side can start as **GSConnect** (Debian package
`gnome-shell-extension-gsconnect`, a GNOME Shell implementation of the same
protocol), presented as nexConnect, then be replaced by a dedicated nexConnect
service if nex-specific features outgrow it. nexPhone OS implements the
protocol natively. A side benefit: nexOS also works with existing Android
KDE Connect clients.

## Security rules

- Never treat a device as trusted because it is on the same network or knows
  a device name; trust only a pinned certificate accepted by the user.
- Show the verification key during pairing and require acceptance on both
  sides; time out unanswered requests.
- No listening ports until the user turns nexConnect on; document the ports
  so a firewall can be configured.
- File transfers land in a user-visible folder (default `~/Downloads`) and
  are never executed automatically.
- Unpairing deletes the pinned certificate on both sides.

## Integration points already in nexOS

- nexStore's app ids and `.nexpkg` metadata can identify apps across devices.
- nexOS Welcome is where a future "Connect your nexPhone" step would go, and
  only once pairing works end to end.

## Not decided

- Whether nexOS ships GSConnect enabled by default (it runs a background
  service; measure memory on the 8 GB MacBook Air first).
- myVenura's role. Local pairing must keep working without an account.
