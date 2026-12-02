"""Pure registered-client identity shared by target owners and desktop readers."""
import hashlib
import re
import shlex

from routerkit_devices import normalize_trusted_device_mac, DeviceDiscoveryError


class NativeIdentityError(ValueError):
    pass


def registered(raw):
    result = {}
    for row in raw.splitlines():
        if not re.match(r'^known\s+host(?:\s|$)', row.strip()):
            continue
        try:
            words = shlex.split(row)
            if len(words) != 4 or words[:2] != ['known', 'host']:
                raise ValueError
            mac = normalize_trusted_device_mac(words[3])
            label = words[2]
            if not label or len(label) > 128 or any(ord(c) < 32 for c in label) or mac in result:
                raise ValueError
        except (ValueError, DeviceDiscoveryError):
            raise NativeIdentityError('REGISTERED_INVENTORY_UNPROVEN') from None
        result[mac] = label
        if len(result) > 256:
            raise NativeIdentityError('REGISTERED_INVENTORY_UNPROVEN')
    return result


def reference(mac):
    return hashlib.sha256(('routerkit-device:' + mac).encode()).hexdigest()[:24]
