#!/opt/bin/sh
# Fixed offline prerequisite job. No feeds, credentials, SSH or native commands.
set -eu
unset LD_PRELOAD LD_LIBRARY_PATH LD_BIND_NOW
PATH=/opt/bin:/opt/sbin:/usr/sbin:/usr/bin:/sbin:/bin
export PATH
umask 077
bb=/opt/bin/busybox
[ "$($bb id -u)" = 0 ] || exit 1
[ "$($bb uname -s)" = Linux ] || exit 1
case "$($bb uname -m)" in aarch64|arm64) ;; *) exit 1 ;; esac
# One /opt EXT4 device; require a real USB sysfs ancestry and exact fresh UUID.
device=$($bb awk '$2=="/opt" && $3=="ext4" {print $1}' /proc/mounts)
case "$device" in /dev/sd[a-z][1-9]) ;; *) exit 1 ;; esac
[ "$($bb awk '$2=="/opt" {n++} END {print n+0}' /proc/mounts)" = 1 ] || exit 1
sys=$($bb readlink -f "/sys/class/block/${device##*/}")
case "$sys" in */usb[0-9]*/*) ;; *) exit 1 ;; esac
expected=$($bb cat /opt/etc/routerkit-seed/volume)
case "$expected" in ''|*[!a-fA-F0-9-]*) exit 1 ;; esac
[ "$($bb blkid -s UUID -o value "$device")" = "$expected" ] || exit 1
$bb mkdir -p /opt/var/lib/routerkit-seed /opt/var/lock /opt/tmp /opt/lib/opkg
$bb chmod 700 /opt/var/lib/routerkit-seed
# mkdir is the claim. A prior running/failed claim is never replayed on boot.
$bb mkdir /opt/var/lib/routerkit-seed/claim || exit 1
printf 'running\n' > /opt/var/lib/routerkit-seed/state
$bb sync
cd /opt/lib/routerkit-seed/packages
$bb sha256sum -c /opt/etc/routerkit-seed/packages.sha256 >/dev/null 2>&1 || exit 1
# All local closure packages in one resolver invocation; no src lines exist.
/opt/bin/opkg -f /opt/etc/routerkit-seed/opkg.conf install /opt/lib/routerkit-seed/packages/*.ipk > /opt/var/lib/routerkit-seed/opkg.log 2>&1
exec /opt/bin/python3 -I -B /opt/etc/routerkit-seed/finish.py
