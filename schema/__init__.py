"""schema is a library for validating Python data structures, such as those
obtained from config-files, forms, external services or command-line
parsing, converted from JSON/YAML (or something else) to Python data-types."""

__version__ = "0.7.8"

# Import all public classes and exceptions
from ._schema_core import Schema, Optional, Hook, Forbidden, Const
from ._schema_exceptions import (
    SchemaError,
    SchemaWrongKeyError,
    SchemaMissingKeyError,
    SchemaForbiddenKeyError,
    SchemaUnexpectedTypeError,
    SchemaOnlyOneAllowedError,
)
from ._schema_types import (
    And,
    Or,
    Regex,
    Use,
    Literal,
)

__all__ = [
    "Schema",
    "And",
    "Or",
    "Regex",
    "Optional",
    "Use",
    "Forbidden",
    "Const",
    "Literal",
    "SchemaError",
    "SchemaWrongKeyError",
    "SchemaMissingKeyError",
    "SchemaForbiddenKeyError",
    "SchemaUnexpectedTypeError",
    "SchemaOnlyOneAllowedError",
]
