# Security Policy

This project is a toolkit for router-side Xray configuration. It can handle highly sensitive data.

## Never Publish

Do not publish or commit:

- subscription URLs;
- real VLESS links;
- UUIDs from real subscription links;
- Reality `pbk`, `sid`, `spx`;
- local `profiles.json` files that contain URLs;
- real router `startup-config` files;
- `/opt/etc/xray` configs from a production router;
- Entware/Xray backup archives.

If a secret scan reports a real value, stop the release. Rotate the exposed credential/link before making the repository public.

## Recommended Practice

- Use environment variables or local ignored `profiles.json`.
- Use private transfer for backups and generated configs.
- Bind SOCKS listeners to `127.0.0.1` only.
- Do not expose Entware SSH/dropbear to WAN.
- Change the default Entware root password after installation.
- Review `git status --short` before every commit.
- Keep release assets secret-free; do not attach router backups or generated config archives.

## Public publication checks

Before push, run `python3 scripts/check_public_data.py` on the exact committed
head and inspect candidate/untracked files separately. The guard covers
reachable Git history, index and tracked working content; ignored private
artifacts must never be added or attached to a PR/CI artifact. Use GitHub
noreply addresses for both author and committer. Raw Xray/helper logs, device
inventories, private acceptance reports and access-bearing paths/URLs belong
outside the public repository even when a tool prints them successfully.

See [public data hygiene](docs/public-data-hygiene.md) and its
[Russian guide](docs/public-data-hygiene.ru.md). A guard PASS does not establish
that an untracked attachment or a new support claim is safe to publish.

## Reporting

Open a private security report or contact the maintainer before posting suspected secret exposure publicly.

## Entware panel

The panel is HTTPS-only on one explicit home address, with a separate hidden-input
password, bounded sessions/CSRF/Host/Origin checks and no CORS, command console or
raw configuration API. Client certificate trust is provisioned out of band; do not
bypass browser warnings or publish the private key. Home setup makes no cloud,
WAN, firewall or forwarding change. Native remote HTTPS is an explicit capability
handoff, not an automatic UI fallback. Sessions, requests, native checkpoints and
job receipts are private target state, outside public release assets. See the
[panel contract](docs/architecture/panel.md) for limits and recovery boundaries.

## Desktop first-install preview

The native Qt app has no public test, insecure, target/lock bypass or raw router command switch. Native auth/version diagnostics are the only real-router operations. Native writes require an independently proven exact firmware/capability/seed contract, absent in this preview. Passwords/sources stay out of argv/logs/telemetry and local receipts; protected target source bindings retain existing owners. No global CA or release authority is silently installed. Package contents exclude tests, keys, private receipts and generated configs; see [desktop trust/recovery](docs/architecture/desktop-installer.md).

Native/seed source modules require purpose-separated Ed25519, explicit out-of-band application trust and exact source/closure pins before confirmation/delivery. A chosen bundle cannot supply authority keys. The GUI stage adapter retries reads only, reauthenticates against exact identity and queries durable write outcomes; unknown outcomes prohibit replay. Uploaded bytes are re-read before OPKG activation. The narrow first-run TLS service is distinct from Home/panel adoption and has a bounded enrollment lifetime, protected spool and no raw command/path API. Completion requires fresh accepted-generation proof and a completed panel receipt. Source/QEMU proof never authorizes a native write; see [native seed boundaries](docs/architecture/native-seed.md).

[Provisioning tooling](docs/install-bundle-provisioning.md) performs offline prepare/external-signature/assemble/verify with independently supplied public pins. It never imports or creates a private signing key. It reconstructs seed entries from the pinned original installer/IPKs and app-bound bootstrap/source. Outputs are private and published atomically without overwrite. Empty or incomplete hardware acceptance blocks authority embedding in a binary; default preview audit rejects any authority directory. Synthetic test signers and work products must never enter CI artifacts or Git.
