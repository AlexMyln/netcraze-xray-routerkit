"""Shared writer exclusion. No CLI/environment lock bypass is supported."""
from functools import wraps
import routerkit_control as control

def writer(root_argument):
    def decorate(function):
        @wraps(function)
        def call(*args, **kwargs):
            import inspect
            bound = inspect.signature(function).bind(*args, **kwargs)
            root = bound.arguments[root_argument]
            with control.mutation(root):
                return function(*args, **kwargs)
        return call
    return decorate
