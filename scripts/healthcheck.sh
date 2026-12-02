#!/bin/sh
set -eu
PATH="/opt/sbin:/opt/bin:/usr/sbin:/usr/bin:/sbin:/bin${PATH:+:$PATH}"
export PATH
exec python3 "$(dirname "$0")/routerkit_healthcheck.py"
