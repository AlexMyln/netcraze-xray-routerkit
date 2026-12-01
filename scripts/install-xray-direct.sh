#!/bin/sh
set -eu
PATH="/opt/sbin:/opt/bin:/usr/sbin:/usr/bin:/sbin:/bin${PATH:+:$PATH}"
export PATH
# routing-overrides.json is reconciled in the unpublished full candidate by
# routerkit_routing.reconcile_candidate_state, before any active file changes.
exec python3 "$(dirname "$0")/routerkit_install.py" "$@"
