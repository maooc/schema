"""Constants and utility functions for schema validation."""

import inspect
from typing import Any, Callable, Sized

# Priority constants for schema types
COMPARABLE, CALLABLE, VALIDATOR, TYPE, DICT, ITERABLE = range(6)


def _callable_str(callable_: Callable[..., Any]) -> str:
    """Get a string representation of a callable."""
    if hasattr(callable_, "__name__"):
        return callable_.__name__
    return str(callable_)


def _plural_s(sized: Sized) -> str:
    """Return 's' if the sized object has more than one element."""
    return "s" if len(sized) > 1 else ""


def _invoke_with_optional_kwargs(f: Callable[..., Any], **kwargs: Any) -> Any:
    """Invoke a function with optional kwargs if it accepts them."""
    s = inspect.signature(f)
    if len(s.parameters) == 0:
        return f()
    return f(**kwargs)


def _priority(s: Any) -> int:
    """Return priority for a given object."""
    if type(s) in (list, tuple, set, frozenset):
        return ITERABLE
    if isinstance(s, dict):
        return DICT
    issubclass_ = False
    try:
        issubclass_ = issubclass(type(s), type)
    except TypeError:
        pass
    if issubclass_:
        return TYPE
    # Import here to avoid circular imports
    from ._schema_types import Literal

    if isinstance(s, Literal):
        return COMPARABLE
    if hasattr(s, "validate"):
        return VALIDATOR
    if callable(s):
        return CALLABLE
    else:
        return COMPARABLE
