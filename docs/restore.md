# Recovery

[Русский](restore.ru.md) · [Architecture/rollback boundaries](architecture/overview.md)

Preserve the last verified management/network path and the private checkpoint. A failed command is not proof that nothing changed. Identify the failed stage and its reported recovery result before another write. Do not publish checkpoints, subscription journals, config files or raw helper output.

For an adopted package transaction, run `routerkit update rollback --yes` for the retained tuple. If active code is damaged or a journal remains, invoke `/opt/bin/python3 -I -B /opt/lib/routerkit/control-v1/routerkit_control.py boot` on the accepted target to restore coherent state before normal guarded startup. This boot recovery does not itself start Xray. Preserve journal/checkpoint on exit 3; do not mix the layer-specific recovery below with a pending package journal. See [ordering and limits](architecture/update-transaction.md).

## Choose the correct layer

| Layer | Checkpoint / recovery | Boundary |
|---|---|---|
| Native router state | Accepted saved/startup-config or RouterKit native transaction rollback intent | Proxy/policies/assignments, not Entware/Xray files |
| Xray binary bootstrap | Verified hash-addressed backup under `/opt/var/lib/routerkit/backups/` | Binary only; package additions may remain |
| Config installation | `/opt/backups/xray-routerkit-install-*` | Old full config directory, init copies and original modes in `manifest.json` |
| Subscription refresh | `/opt/var/lib/routerkit/subscription/pending.json` | One previous outbound generation, not full installation |
| General Entware backup | Private `final-netcraze-xray-*` directory/archive under `/opt/backups/` | Selected captured files; do not assume it includes the subscription source, worker, journal or binary |

These checkpoints are not interchangeable. Never restore a whole startup-config from another hardware model. A running-config snapshot does not establish what a reboot restores. Prefer the supported native transport for router state; browser restoration is an explicit human/last-resort choice, not automatic agent fallback.

## Catchable install failure and exit 3

The installer validates staging before publication. A caught publication/start failure attempts to restore old configs and init modes, then the previously verified runtime. A reported proven rollback still needs ordinary service acceptance; an unavailable former upstream cannot be repaired by local file restoration.

Exit `3` / `UNPROVEN` means cleanup or recovery could not be proved. This includes a failed start without a usable PID receipt. A successful `stop` return alone is insufficient. Preserve the printed checkpoint, process/epoch evidence and working management. Prove which exact Xray process remains and whether reserved listeners survived before replacing files or starting another process.

A following healthcheck failure does not trigger the installer's rollback: configs may already be published and running, while autostart remains disabled. Do not enable it to conceal the failure.

## Subscription recovery

Disable scheduled refresh through the recognized worker if operator intervention is needed. Disable removes only its cron entry; it preserves the current config and protected source.

```sh
/opt/bin/python3 /opt/lib/routerkit/subscription/routerkit-subscription.py disable --yes
```

A subsequent worker `run` first recovers a pending journal, then resolves the source and attempts refresh. It is a mutating/network command, not a status query:

```sh
/opt/bin/python3 /opt/lib/routerkit/subscription/routerkit-subscription.py status
/opt/bin/python3 /opt/lib/routerkit/subscription/routerkit-subscription.py run
```

Recovery refuses unknown outbound drift. Do not delete/edit the journal or source to force a refresh; the files may contain secrets and the only previous generation. See [subscription details](subscription-refresh.md). A deleted/renamed source node needs explicit rebinding, not fallback by source order.

## Manual config recovery after interruption

There is no automatic boot recovery for a whole config install. A checkpoint may contain `configs` (the previous directory), `candidate` (unpublished input), or `rejected-configs` (failed new state), depending on interruption timing. Consult `manifest.json` and the actual paths; do not assume every directory is the old working state.

Use only a trusted checkpoint from this installation and an accepted binary/launcher. For an existing-service restore:

1. Establish the exact previous configs, binary and launcher versions and the protected direct-routing state. The config checkpoint does not snapshot all persistent routing/subscription/native state.
2. Stop through the reviewed launcher when safe; prove the exact process epoch stopped and reserved listeners are absent. If the receipt/ownership is unclear, stop the recovery attempt and preserve evidence.
3. Copy the **contents** of the reviewed full config directory into a new private staging directory on `/opt`. Include extra user fragments; do not create a nested `configs/configs` or `xray/xray` tree.
4. Validate that complete candidate with the accepted binary before changing active paths. Keep stdout/stderr in a private file; do not paste it into a public issue.
5. Preserve the current active directory as a separate private recovery checkpoint. Publish the validated full directory using same-filesystem renames; if publication fails, restore the previous path before any start. Do not merge unknown fragments into it.
6. Keep boot execution disabled while restoring the reviewed init files/modes according to the accepted recovery plan. Start manually, require process/loopback ownership and HTTPS health, then explicitly enable autostart if requested. If any stage fails, retain both directories and report the exact observed state; do not claim an automatic whole-system rollback.
7. Verify native client routing and ordinary networking. Re-enable subscription only when its retained source/bindings and direct state agree with the recovered profiles.

A preparation-only example follows. Replace `REVIEWED` with the selected trusted checkpoint; it deliberately does not stop, publish, start, or enable anything:

```sh
set -eu
umask 077
CHECKPOINT=/opt/backups/xray-routerkit-install-REVIEWED
RESTORE_DIR="$(mktemp -d /opt/backups/routerkit-restore-stage.XXXXXX)"
test -d "$CHECKPOINT/configs"
test ! -L "$CHECKPOINT/configs"
cp -a "$CHECKPOINT/configs/." "$RESTORE_DIR/"
for f in 03_inbounds.json 04_outbounds.json 05_routing.json; do
    test -f "$RESTORE_DIR/$f"
    test ! -L "$RESTORE_DIR/$f"
done
chmod 600 "$RESTORE_DIR/"*.json
/opt/sbin/xray run -test -confdir "$RESTORE_DIR" > "$RESTORE_DIR/validation.log" 2>&1
```

A failed test leaves active configs untouched. Existing managed direct rules in this full checkpoint must remain aligned with protected routing state. Do not pass such a full snapshot blindly as freshly generated input to the installer: its routing reconcile expects a generated base document, and it preserves active extra fragments rather than restoring arbitrary extra files from that input.

For a general archive, privately inspect origin, paths, file types and permissions before extracting selected content into staging; reject traversal, links and unexpected executable files. Never extract an unreviewed archive directly over `/opt`.
