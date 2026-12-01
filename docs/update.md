# Maintenance and updates

[Русский](update.ru.md) · [Architecture and limits](architecture/overview.md) · [Recovery](restore.md)

There is no unified `routerkit update` command or panel in this revision. Repository code, Xray binary, installed configs, autostart and the copied subscription worker have separate lifecycles and rollback boundaries. Do not describe a Git pull or successful bootstrap as a completed whole-system update.

See [JSON-only migration](json-profiles.md) before moving an existing vnext installation or copied worker to this revision. Export preserves installed slots/ports; recurring refresh needs a real JSON source. There is no URI/text/Base64 compatibility mode.

## Read before changing an existing installation

Establish the accepted model/build, literal target `/opt`, management/recovery path, current code/artifact, configured slot/port set, direct overrides, native policy/client scope, autostart and subscription state once. Keep the relevant saved router configuration and private runtime checkpoint. Reuse that evidence unless state changes.

A maintenance request does not authorize unrelated firmware, DNS, Wi-Fi, Default policy or client assignment changes. Use a reviewed release/commit and its manifest. Choosing a newer upstream Xray artifact belongs to reviewed implementation/compatibility work, not a target-side “latest” download.

## Repository code

On a clean checkout, inspect its branch, commit and local changes:

```sh
git status --short --branch
git rev-parse HEAD
```

Fetch/review the intended release or branch through the normal repository workflow, preserving all local/ignored/private materials. For an already reviewed `main` update on an appropriate clean main checkout:

```sh
git pull --ff-only origin main
```

Do not use reset/clean to discard unknown changes, and never move a private source/config/archive into the public tree. A checkout refresh does not install configs, replace Xray, enable autostart or refresh the installed worker bundle. Targets need the accepted code transferred through their authorized transport.

## Subscription source and copied worker

To refresh server parameters from the retained HTTPS source, on the target:

```sh
python3 scripts/routerkit.py subscription run
python3 scripts/routerkit.py subscription status
```

To update the copied worker after deploying a reviewed compatible checkout:

```sh
python3 scripts/routerkit.py subscription enable --yes
```

This performs a real immediate refresh/verification before copying the self-contained bundle and enabling its fixed schedule. It is not a check-only command or a whole RouterKit release transaction. Preserve the protected source and exact bindings. Reconfigure explicitly only when the source or selected node identities really change; never infer nodes by order. See [subscription](subscription-refresh.md).

## Config regeneration

Use protected source/reuse input and preserve the intended local slots/ports. Inspect a strict plan before applying:

```sh
python3 scripts/routerkit.py setup --source-file /protected/path/source.secret
python3 scripts/routerkit.py install --generated generated
```

On the target, after accepting that plan:

```sh
python3 scripts/routerkit.py install --generated generated --apply --enable-autostart
```

The installer retains existing extra fragments, reconciles persistent direct overrides in staging, tests the full candidate, publishes configs/init and verifies a fresh runtime. Native objects/assignments are not changed. If the desired endpoint set changed, native planning/verification is a separate explicit stage, not an assumed side effect. Subscription source bindings must still match the intended profiles.

After failure, inspect the named stage and checkpoint. Completed install plus failed healthcheck is a changed installation needing recovery/diagnosis; it is not a proven automatic rollback. Do not enable autostart on failed traffic checks.

## Xray binary

`bootstrap` plans the repository pin. `bootstrap --apply` installs/replaces that pin with architecture/opkg/HTTPS/hash/version/extraction gates and binary backup/rollback. It does not select the newest upstream release, stop/restart an existing service, validate existing configs against the new runtime, or perform end-to-end acceptance. An old process can keep using an old executable after a path replacement.

Do not replace the binary path beneath an unverified running process. Plan and prove a reviewed stop/epoch exit before replacement, preserving the binary/config recovery tuple and management. For an existing service, plan an explicit maintenance window and the binary/config/runtime recovery sequence before any replacement; use the detailed [bootstrap contract](architecture/bootstrap-execution-model.md) and [artifact pin](xray-artifact-pin.md). Do not use standalone binary success as update completion. The future combined update design is in the [roadmap](roadmap.md), not an available command.

## Acceptance and rollback

On the target, after the intended runtime work:

```sh
python3 scripts/routerkit.py healthcheck
python3 scripts/routerkit.py autostart --verify
python3 scripts/routerkit.py subscription status
```

Also verify selected-client native assignment, policy-reachable DNS/domain HTTPS and ordinary networking. Reboot proof requires an authorized real reboot and the complete recovery chain. Version output, curl/IP success or green offline tests alone cannot establish those gates.

Keep the private checkpoint until the operator accepts the final state. Use [recovery](restore.md) for the correct layer; do not restore a whole startup configuration from a different model. A new hardware/firmware support claim requires its own model/build/operation evidence.
