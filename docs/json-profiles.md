# JSON profiles and migration

[Русский](json-profiles.ru.md) · [Architecture](architecture/overview.md) · [Maintenance](update.md)

RouterKit accepts JSON immediately, without an input-mode switch. VLESS URIs,
text subscriptions, Base64 (including Base64 JSON), JSON strings containing
links and the legacy wizard are rejected. HTTPS sources still pass the bounded
TLS/destination/SSRF/redirect resolver. A URL returning old VLESS text fails
before config application or subscription enrollment. No automatic conversion
or fallback is attempted.

## Import contract

Accepted documents are a VLESS outbound object, an Xray config containing
`outbounds`, or an array of those documents (a JSON subscription). Each VLESS
outbound needs a nonempty `tag`. A config with exactly one VLESS outbound may
supply `remarks` as its stable identity; otherwise the exact outbound tag is the
identity. Identities and semantic duplicate nodes must be unique throughout the
source. Duplicate JSON keys, missing identities, unsupported entries and
ambiguous identities reject the entire source; entries are never filtered out.
Structural keys read by the importer require their canonical spelling. Known
dependencies are rejected regardless of key case, and case-equivalent keys in
structural objects are ambiguous in either order. HTTP header names remain
opaque data; their spelling and values are preserved.

Both JSON settings forms are accepted simultaneously:

- Legacy `settings.vnext`: exactly one server and one user.
- Flat `settings`: `address`, `port`, `id`, `encryption` and optional user settings.

The supported scope is VLESS with a UUID identifier, TCP/`raw` or XHTTP, and
`none`, TLS or Reality security. Vision flow requires TCP/`raw` with TLS/Reality.
Supported settings and complete transport/security objects are copied as JSON;
they are not rebuilt from a URI model. This includes TLS/Reality options, XHTTP
`extra`/`xmux`/independent download settings, and local socket/mux options without
external dependencies. Reality `publicKey` and the new `password` spelling are
accepted separately; both together are ambiguous. Generation changes only the
outbound tag to the local `vless-<profile>` name. `raw` is preserved in the config.
Xray's full candidate `run -test` remains mandatory before an install/refresh:
structural import acceptance is not proof that every option works on hardware.

The importer rejects dependencies it cannot reproduce safely:

| Input | Boundary |
|---|---|
| Nonempty source inbounds/routing | Rejected; export the independent outbounds. RouterKit creates loopback SOCKS and its own routing rules. |
| Nonempty source DNS, API, policy, reverse, observatory, balancers, other config sections | Rejected; no dependency graph is imported. Upstream hostname resolution uses the accepted target environment. |
| Other outbound protocols, proxy chains/dialerProxy, reverse, sendThrough, routing marks/interfaces/tproxy | Rejected, including nested XHTTP download settings. |
| Certificate/key files, TLS key logging, other known file dependencies | Rejected; source-specific target files are not provisioned. |
| Unknown top-level outbound or stream fields; mixed settings forms; conflicting transport/security objects | Rejected. |
| Exact `direct/freedom` and `block/blackhole` RouterKit builtins | Regenerated; customized or renamed builtin outbounds are rejected. |
| Logging | Only absent/empty logging or `loglevel: warning/none` is accepted as inert source metadata. No source log paths are applied. |

RouterKit retains control over 1–3 slots, local names/ports, loopback-only
listeners, direct overrides and native bindings. Import does not assign clients,
apply source default routing, or change native policies. Saved direct overrides
and extra installed fragments still go through the existing full staged-install
validation and recovery boundary.

## Protected selection and generation

Use hidden input, an owner-only file, or the name of a dedicated `ROUTERKIT_*`
variable. Source labels, credentials and URLs are not printed by listing,
selection, errors or repr. Inspect your protected source locally when determining
initial selection indexes. Explicit initial indexes resolve to complete private
JSON outbounds; they are not recurring bindings.

```sh
python3 scripts/routerkit.py setup --source-file /protected/path/source.secret
python3 scripts/routerkit.py profile-source --source-file /protected/path/source.secret --list
```

The private generator input uses `schema: routerkit.profiles.v2`. Each profile
has `name`, `port` and either an inline `outbound`, or one protected JSON source
(`subscription_file`, `subscription_url_env`, `subscription_url`) with
`select: {"tag": "<exact JSON identity>"}`. The [synthetic example](../examples/profiles.example.json)
uses dedicated environment names. File inputs must be owner-only regular files;
URL/environment values never belong in argv. Fuzzy selectors and a default
source-order selection are unsupported. `setup --reuse-profiles` accepts this
new schema, not old URI-based profile wrappers.

## Existing installations: one JSON transition

This procedure exports existing vnext or flat JSON directly into the new tract;
there is no preliminary compatibility-mode switch. It is a config migration
primitive for a future updater, not a whole-system updater or boot recovery.

1. Preserve the accepted private binary/config/init checkpoint, saved native
   configuration and management path. Record existing slots/ports/direct
   overrides. If the old copied subscription worker is scheduled, disable its
   schedule with the old accepted code before the maintenance transition.
2. Export the installed JSON without active writes, on the target or from a
   protected offline copy of its two RouterKit fragments:

   ```sh
   python3 scripts/routerkit.py migrate-profiles --config-dir /opt/etc/xray/configs --output /protected/path/profiles.json
   python3 scripts/routerkit.py setup --reuse-profiles /protected/path/profiles.json
   ```

   Export requires the exact installed RouterKit profile set and builtins; custom inbound settings are rejected for explicit review. It preserves names,
   slot order, local ports and original supported JSON settings, even if the
   outbounds were reordered. Non-loopback or ambiguous installed state fails
   closed. Output is owner-only and never overwrites an existing export.
3. Review the strict plan. Follow the separate [binary/config maintenance
   procedure](update.md) for the new repository pin: prove old-process exit,
   prepare the pinned binary and validate the full candidate before applying,
   then check runtime/HTTPS before autostart. Export does not replace the binary,
   apply configs, rewrite native bindings or broaden hardware support. Installer
   preservation of persistent direct overrides still applies; a hand-edited
   routing rule is not automatically a persistent override.
4. For recurring refresh obtain a **real JSON HTTPS source**, then explicitly
   configure exact identity bindings and refresh the copied bundle:

   ```sh
   python3 scripts/routerkit.py subscription configure --yes
   python3 scripts/routerkit.py subscription enable --yes
   ```

   Enrollment compares complete supported JSON (normalizing vnext/flat, UUID/DNS
   case, TCP/raw and Reality publicKey/password aliases only for comparison,
   with the existing bounded server-port-drift allowance). Reality alias
   comparison also applies to supported XHTTP download streams. An
   explicitly protected generated selection is required for other intentional
   changes. Refresh uses retained exact identities, never order or fuzzy names.
   Missing/duplicate identities fail before apply. A static exported JSON file
   cannot become a recurring subscription. Checkout refresh alone does not
   replace a copied worker. Failed JSON enrollment leaves the active config and
   previous source/bindings intact; keep the old schedule disabled until the
   compatible JSON worker is enabled successfully.

The new pin/import path has offline/synthetic and host-platform config-test
coverage. It has no new Linux-router, firmware, reboot or real-client acceptance.
Historical hardware evidence remains dated evidence for its original revision.
