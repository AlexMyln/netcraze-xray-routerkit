"""Secret-free wire receipt helpers; no runtime, source or routing implementation."""
import hashlib
import json


def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':')) + '\n').encode()


def request_digest(action, params, storage):
    value = {'action': action, 'params': params, 'storage': storage}
    data = encode(value)
    return hashlib.sha256(data).hexdigest()
