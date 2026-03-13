"""schema is a library for validating Python data structures, such as those
obtained from config-files, forms, external services or command-line
parsing, converted from JSON/YAML (or something else) to Python data-types."""

from schema._schema_exceptions import (
    SchemaError,
    SchemaWrongKeyError,
    SchemaMissingKeyError,
    SchemaForbiddenKeyError,
    SchemaUnexpectedTypeError,
    SchemaOnlyOneAllowedError,
)
from schema._schema_utils import (
    COMPARABLE,
    CALLABLE,
    VALIDATOR,
    TYPE,
    DICT,
    ITERABLE,
)
from schema._schema_validators import (
    And,
    Or,
    Regex,
    Use,
    Literal,
)
from schema._schema_core import Schema, Const, Optional, Hook, Forbidden
from schema._schema_registry import (
    register_validator,
    unregister_validator,
    get_validator,
    has_validator,
    clear_validators,
)
from schema._schema_json import generate_json_schema


__version__ = "0.7.8"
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
    "Hook",
    "register_validator",
    "unregister_validator",
    "get_validator",
    "has_validator",
    "clear_validators",
]


Schema.json_schema = generate_json_schema
