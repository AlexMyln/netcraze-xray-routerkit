"""Shared writer exclusion. No CLI/environment lock bypass is supported."""
from functools import wraps
import contextlib
import threading

_SOURCE = threading.local()

@contextlib.contextmanager
def source_transaction():
    """Internal same-thread source recovery permission; no process/env bypass."""
    previous = getattr(_SOURCE, "recovering", False)
    _SOURCE.recovering = True
    try:
        yield
    finally:
        _SOURCE.recovering = previous

def require_source_consistent(root):
    if (root / "var/lib/routerkit/panel/source-pending.json").exists() and not getattr(_SOURCE, "recovering", False):
        raise control.ControlError("SOURCE_RECOVERY_REQUIRED")

import routerkit_control as control

def writer(root_argument):
    def decorate(function):
        @wraps(function)
        def call(*args, **kwargs):
            import inspect
            bound = inspect.signature(function).bind(*args, **kwargs)
            root = bound.arguments[root_argument]
            require_source_consistent(root)
            with control.mutation(root):
                require_source_consistent(root)
                return function(*args, **kwargs)
        return call
    return decorate
