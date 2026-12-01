# Offline install-bundle provisioning (6.1)

[Русский](install-bundle-provisioning.ru.md) · [Native/seed contract](architecture/native-seed.md)

This is maintainer tooling, not an additional end-user installation step. It
prepares and verifies source-pinned app data for Windows/Linux packaging. It
does not create an authority, import a private key, contact a signer/router,
publish a package/channel or supply hardware acceptance. Public CI artifacts
remain unsigned diagnostic previews with no authority or signed seed.

## Inputs and trust

Use Python 3.12 with the hash-pinned `desktop/requirements.lock` dependencies.
The provisioning tool itself works offline on Windows/Linux; constructing the
real Entware candidate remains the separate Linux seed-builder job.

Required inputs, obtained and authenticated independently:

- The matching application's data root (`_internal` in a portable build):
  `install-bundle.json`, its complete `public-runtime` and `seed-bootstrap` files.
  Bootstrap file hashes are bound to the same source commit in the app manifest.
- The candidate `seed.tar.gz` from the pinned builder, containing a standard
  separately signed RouterKit runtime capsule. The tool verifies its signature,
  runtime authority fingerprint, expiry/sequence, exact source/Xray/control and
  full file tree using the existing owners.
- The exact original Entware installer archive identified by the closure lock.
  No network fallback occurs. Every seed entry is reconstructed from this pinned
  installer, exact local IPKs, reviewed app bootstrap/source and runtime capsule.
  Compression header differences are allowed; extracted entries match exactly,
  while the original archive bytes are covered by the detached signature.
- An independent `routerkit.seed-authority.v1` JSON public-pin document:
  `source_commit` (40 hex), `lock_sha256` and `runtime_fingerprint` (64 hex),
  and `keys` mapping bounded key ids to 32-byte Ed25519 public keys in hex.
  No private key field or self-enrollment exists. Copying a public-pin document
  from the chosen bundle does not authenticate it.
- A `routerkit.native-contract.v1` exact firmware/role mapping and a reviewed
  acceptance array. Empty `[]` is valid for preparation/verification and never
  permits installation. Nonempty rows must already be exact hardware evidence
  for named operations. The tool cannot measure hardware or promote synthetic
  evidence. Their approval belongs to the independent external signer/reviewer.

Authenticate the executable/application source and public pins before using
them. File hashes demonstrate consistency with those inputs, not their origin.
This workflow does not provision production release signing or transport trust.

## Prepare, external signature, assemble, verify

Run from the repository, using a private workspace outside it. Output parents
must already be private (POSIX owner-only; Windows owner/SYSTEM DACL). Each output
must be a new directory. The example names denote local public inputs and private
work products, not router credentials. On Windows the same Python commands accept
normal Windows paths.

```sh
python desktop/packaging/provision.py prepare \
  --application-root app-data --authority independent-public-pins.json \
  --seed candidate/seed.tar.gz --installer cache/original-installer.tar.gz \
  --native-contract reviewed-native-contract.json --acceptance reviewed-acceptance.json \
  --key-id reviewed-key-id --output private-work/signing-request
```

Preparation validates the complete inputs before writing. It emits `seed.json`,
`seed.tar.gz`, `installer.tar.gz`, `request.json` and **`signing-input.bin`**.
The last file is exactly the existing seed-purpose domain followed by canonical
metadata bytes. The request binds the independent authority hash, source and
every payload hash. Changing any of them requires a new request and signature.
Verification keeps the independent authority pinned through all subsequent
bundle reads. The builder checks copied authority and exact verified metadata/
archive again before emitting its manifest; candidate re-reads cannot select a
new signer.

An external signer reviews the request, then signs the exact `signing-input.bin`
bytes with ordinary Ed25519. It returns only a raw 64-byte detached signature.
Signing a digest, bare metadata, text/Base64 or another purpose is rejected.
Private key custody and signer invocation remain outside this tool; never put
private keys, VPN sources or router credentials in CLI arguments or logs.

```sh
python desktop/packaging/provision.py assemble \
  --application-root app-data --authority independent-public-pins.json \
  --request private-work/signing-request --signature external-signature.sig \
  --output private-work/verified-app-data

python desktop/packaging/provision.py verify \
  --application-root app-data --authority independent-public-pins.json \
  --bundle private-work/verified-app-data --installer cache/original-installer.tar.gz
```

Assembly rechecks the signature, independent pins and entire payload, then
publishes the private app-data directory atomically. It copies only fixed verified
public files; extra files, links/reparse points and altered manifests fail closed.
Handled failure leaves no published partial output. Existing output is never
overwritten: use `verify` to inspect it or choose a new output. Files are fsynced;
POSIX directories are synced. Filesystem/power-loss failures remain outside a
promise of automatic recovery. CLI output contains fixed results/counts/public
source commit, never raw input, private paths or tracebacks.

Publication uses native exclusive same-volume rename/move, including if an empty
output appears concurrently. If the platform/filesystem cannot provide it, the
tool returns `PROVISION_ATOMIC_PUBLISH_UNAVAILABLE`; there is no replacing-rename
fallback. Windows junction/reparse input roots are rejected as well as child links.

The assembled root contains the app manifest, public runtime, bootstrap source
and `provisioning/seed-authority.json` plus the three fixed bundle files. It
contains no private signing key. Verification reports `install_eligible: false`
unless **every** required operation has exact accepted hardware evidence. A
valid signature alone cannot authorize native writes.

## Packaging boundary

The build-only options below are for independently provisioned release inputs:

```sh
python desktop/packaging/build.py --output app-dist \
  --provisioned-data private-work/verified-app-data \
  --authority independent-public-pins.json --installer cache/original-installer.tar.gz
```

All three inputs are required together. The builder compares them with its own
exact source/app data and rejects empty/incomplete acceptance **before copying
authority bytes or running PyInstaller**. There is no skip gate or synthetic
build switch. The hardware-accepted binary branch is not exercised or released
by source/CI work without real acceptance. Production authorities remain absent.

Default builds include only public bootstrap hashes/source. They receive no keys
or seed; artifact audit rejects an authority directory in an unprovisioned
preview. GUI trust still comes only from its application root, never a folder the
end user selects. OS signing, release publication and hardware canary remain
separate work. No automatic OS root CA change is introduced.

## Synthetic proof

```sh
python -m unittest tests.installer.test_bundle_tooling -v
```

With `PYTHONPATH` set to `desktop:scripts` (Linux) or `desktop;scripts` (Windows),
this runs real CLI subprocess preparation/assembly/verification. Tests alone
create ephemeral keys in private temporary state; private signing keys stay in
memory and no test authority enters a published executable. The hardware array
stays empty. A test-only eligibility boundary lets the same tool-produced bundle
drive native/seed/Qt end-to-end tests; the public verifier rejects installation.
Windows/Linux CI also tests corruption, wrong purpose/key/source/lock, bootstrap
and loader changes, extra files, private output/cleanup and packaging rejection.
This proves source contracts, not USB/NDM/Entware boot/Xray traffic on hardware.
