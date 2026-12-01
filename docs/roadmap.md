# Planned next stages

[Русский](roadmap.ru.md) · [Current architecture](architecture/overview.md)

This is a plan, not a list of available commands. Documentation maintenance does not implement the items below or authorize router access.

1. **Complete current correctness work.** The subscription worker, shared high-FD verification, honest healthcheck and staged config installation fixes are merged. Their offline/CI evidence is distinct from hardware acceptance.
2. **Synchronize documentation.** Keep RU/EN instructions, current architecture, maintenance/recovery boundaries and the agent contract aligned with code.
3. **Update the pinned Xray and move to JSON-only input.** Select and verify the stable artifact at implementation time. Support both legacy `vnext` and flat VLESS settings in the same release; remove the old form only in a later release. Preserve supported transport/security settings and explicitly reject unsupported dependencies instead of dropping them. Existing installed JSON must have a planned migration; recurring refresh needs a real JSON source.
4. **Implement one RouterKit + Xray update mechanism.** Verify the package/provenance, validate staged configs with the new binary, checkpoint the complete accepted state, apply, check runtime and traffic, and roll back on failure. Preserve local slots/ports, native policies/client assignments and direct rules. Design interruption/boot recovery and a shared mutation lock before claiming an atomic update.
5. **Add a light Entware panel.** Use the same deterministic backend as CLI. The intended everyday flow is “Update available → Update → Done”, without SSH, Git or manual file copying. Native firmware UI integration is not assumed. Authentication, request protection and secret-safe status are design requirements.
6. **Build a NetcrazeOS compatibility matrix.** Confirm the preliminary historical lower bound 5.1.5; inventory later releases and active tracks on supported hardware at that stage. Test install/update/subscription/native Proxy-Policy/reboot/rollback. Publish only tested model/build/operation combinations.
7. **Release and maintain.** Publish the verified package, acceptance evidence and updated guides; add periodic release checks for Xray and NetcrazeOS with reviewed compatibility changes. No recurring job is created by this document.

Currently there is no general `routerkit update` command, JSON-only migration, Entware panel or blanket support declaration for all later NetcrazeOS versions. See [current maintenance procedures](update.md).
