# Offline runtime release preparation

`tools/release/envelope.py` is a POSIX maintenance tool. It is excluded from
runtime packages and portable GUI payloads. It prepares source evidence, not a
release, channel, trust authority or hardware acceptance. It has no signer,
private-key input, network operation or target execution.

Use an independently reviewed source clone and public update-trust file. Keep
inputs as owner-only regular files (0600), outputs under an existing private
0700 directory. Symlinks, hardlinks and permissive inputs fail closed. Each
output is a new directory, atomically published without overwriting an existing
output. The complete candidate and copied output inventory must match exactly,
including private directory/file modes; extra files, directories and links are
rejected. Copied signatures, trust and application data are rebound to the
validated independent inputs before publication. Only tool-owned temporary paths
are canonicalized; user-provided aliases remain forbidden. Argument errors return
a fixed code without echoing raw values or paths. Destination and temporary
parents under `/opt`, including aliases, are rejected before creation; the
approved temporary parent also bounds nested client-verifier temporaries. A failed command returns nonzero; no output means no completed result.
After an interrupted command, inspect before retrying with a new output path.

All three commands require these independent expectations:

```sh
python3 tools/release/envelope.py prepare \
  --source SOURCE --source-commit COMMIT --trust PUBLIC_TRUST \
  --version VERSION --sequence SEQUENCE --expires UNIX_EXPIRY \
  --package-url EXACT_GITHUB_RELEASE_URL --output NEW_REQUEST
```

`SOURCE` must be at exactly `COMMIT` with no tracked drift before and after
reading. Untracked operator files are excluded. Raw committed Git blobs with
replacement objects disabled are authoritative, including clean CRLF checkouts.
The existing package builder determines archive order, modes and metadata;
the existing client validates signatures, unpacking, frozen control bytes,
worker entrypoint, Xray manifest and panel dependency closure.

Review `release.json`, `routerkit.tar`, `request.json` and `application/`.
`signing-input.bin` is **exactly release.json bytes**, as required by the existing
runtime client. The external Ed25519 signer returns a 64-byte detached signature.
Seed signing uses a different purpose and signing input; never interchange them.
The request binds the independent update trust, but supplies no authority itself.

Run `assemble` with the same independent expectations plus `--candidate
NEW_REQUEST --signature EXTERNAL_SIGNATURE --output NEW_BUNDLE`. Run `verify`
with those expectations plus `--candidate NEW_BUNDLE`. Assembly and verification
reconstruct exact metadata/archive/application bytes from Git and check the real
client signature and archive validators. Expiry and the independent sequence
floor apply each time. No candidate code is imported or executed.

The assembled root contains `trust.json`, `release.json`, `release.sig` and
`routerkit.tar`, directly usable as the capsule input of the existing seed
builder. `application/` contains the exact committed runtime, Entware lock,
bootstrap scripts and dependency-lock digest for the existing
[seed provisioning workflow](install-bundle-provisioning.md). Supply independent
seed authority pins there, including this runtime key fingerprint and source.
That workflow reconstructs and verifies the full seed/installer/IPK closure;
this tool does not duplicate it or fetch dependencies. Its application manifest
has empty hardware acceptance and no production provisioning authority. Offline
verification with empty acceptance never authorizes native operations or a
production desktop build. Keep unsigned and signed candidates private until a
separately authorized release process reviews and publishes them.
