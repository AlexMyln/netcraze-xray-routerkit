# Planned next stages

[Русский](roadmap.ru.md) · [Current architecture](architecture/overview.md)

This is a plan, not a list of available commands. Documentation maintenance does not implement the items below or authorize router access.

1. **Complete current correctness work.** The subscription worker, shared high-FD verification, honest healthcheck and staged config installation fixes are merged. Their offline/CI evidence is distinct from hardware acceptance.
2. **Synchronize documentation.** Keep RU/EN instructions, current architecture, maintenance/recovery boundaries and the agent contract aligned with code.
3. **Pinned Xray and JSON-only input implemented in source.** The pin is v26.11.9, verified on 2026-12-01. Both vnext/flat, preserved supported JSON transports, exact identities and [installed JSON migration](json-profiles.md) have offline/synthetic coverage. New router acceptance/release remains separate.
4. **Package updater implemented in source.** Authenticated Ed25519 package metadata, full candidate validation, shared writer lock, frozen recovery ABI and one-tuple rollback are implemented. See [transaction contract](architecture/update-transaction.md). Production authority/channel publication and hardware power-loss/reboot acceptance remain separate gates.
5. **Light Entware panel implemented in source.** [VPN and Updates](panel.md) share the deterministic CLI backend, protected HTTPS/auth and detached jobs. Native selected-device planning/read-back/save, explicit JSON/source selection, direct exceptions and package recovery are implemented with synthetic tests/browser QA. Certificate trust and unproven native remote HTTPS setup remain explicit handoffs; hardware acceptance is separate.
6. **Build a NetcrazeOS compatibility matrix.** Confirm the preliminary historical lower bound 5.1.5; inventory later releases and active tracks on supported hardware at that stage. Test install/update/subscription/native Proxy-Policy/reboot/rollback. Publish only tested model/build/operation combinations.
6.1. **Windows/Linux graphical first installation — source/synthetic preview.** [Native Qt wizard](desktop-installer.md), private durable stage receipts, target worker delegation, synthetic end-to-end tests and portable build workflows are implemented. Exact native media/component/upload/OPKG contracts, authenticated Entware seed/dependency provisioning, release authority and hardware acceptance remain gates. Real-router writes are unavailable; production first-install acceptance remains open.
7. **Release and maintain.** Publish the verified package, acceptance evidence and updated guides; add periodic release checks for Xray and NetcrazeOS with reviewed compatibility changes. No recurring job is created by this document.

The source panel/backend do not publish a trusted production package or provide blanket NetcrazeOS support. See [maintenance](update.md).
