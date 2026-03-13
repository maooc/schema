"""Core Schema class with validation logic."""

from typing import (
    Any,
    Callable,
    Dict,
    List,
    NoReturn,
    Set,
    TypeVar,
    Union,
)

# Use TYPE_CHECKING to determine the correct type hint but avoid runtime import errors
try:
    from contextlib import ExitStack  # Python 3.3 and later
except ImportError:
    from contextlib2 import ExitStack  # Python 2.x/3.0-3.2 fallback

from ._schema_constants import (
    CALLABLE,
    COMPARABLE,
    DICT,
    ITERABLE,
    TYPE,
    VALIDATOR,
    _invoke_with_optional_kwargs,
    _plural_s,
    _priority,
)
from ._schema_exceptions import (
    SchemaError,
    SchemaForbiddenKeyError,
    SchemaMissingKeyError,
    SchemaUnexpectedTypeError,
    SchemaWrongKeyError,
)

# Type variable to represent a Schema-like type
TSchema = TypeVar("TSchema", bound="Schema")


class Schema(object):
    """
    Entry point of the library, use this class to instantiate validation
    schema for the data that will be validated.
    """

    # Registry for custom validators
    _custom_validators: Dict[str, Callable[[Any], Any]] = {}

    def __init__(
        self,
        schema: Any,
        error: Union[str, None] = None,
        ignore_extra_keys: bool = False,
        name: Union[str, None] = None,
        description: Union[str, None] = None,
        as_reference: bool = False,
    ) -> None:
        self._schema: Any = schema
        self._error: Union[str, None] = error
        self._ignore_extra_keys: bool = ignore_extra_keys
        self._name: Union[str, None] = name
        self._description: Union[str, None] = description
        self.as_reference: bool = as_reference

        if as_reference and name is None:
            raise ValueError("Schema used as reference should have a name")

    def __repr__(self):
        return "%s(%r)" % (self.__class__.__name__, self._schema)

    @property
    def schema(self) -> Any:
        return self._schema

    @property
    def description(self) -> Union[str, None]:
        return self._description

    @property
    def name(self) -> Union[str, None]:
        return self._name

    @property
    def ignore_extra_keys(self) -> bool:
        return self._ignore_extra_keys

    @classmethod
    def _dict_key_priority(cls, s) -> float:
        """Return priority for a given key object."""
        if isinstance(s, Hook):
            return _priority(s._schema) - 0.5
        if isinstance(s, Optional):
            return _priority(s._schema) + 0.5
        return _priority(s)

    @classmethod
    def _is_optional_type(cls, s: Any) -> bool:
        """Return True if the given key is optional (does not have to be found)"""
        return any(isinstance(s, optional_type) for optional_type in [Optional, Hook])

    @classmethod
    def register_validator(cls, name: str, validator: Callable[[Any], Any]) -> None:
        """Register a custom validator by name.

        :param name: The name to register the validator under
        :param validator: A callable that takes data and returns validated data or raises SchemaError
        """
        if not callable(validator):
            raise TypeError(f"Validator must be callable, got {type(validator)}")
        cls._custom_validators[name] = validator

    @classmethod
    def unregister_validator(cls, name: str) -> None:
        """Unregister a custom validator by name.

        :param name: The name of the validator to unregister
        """
        cls._custom_validators.pop(name, None)

    @classmethod
    def get_registered_validators(cls) -> Dict[str, Callable[[Any], Any]]:
        """Get a copy of all registered custom validators.

        :return: A dictionary mapping validator names to their callables
        """
        return cls._custom_validators.copy()

    def is_valid(self, data: Any, **kwargs: Dict[str, Any]) -> bool:
        """Return whether the given data has passed all the validations
        that were specified in the given schema.
        """
        try:
            self.validate(data, **kwargs)
        except SchemaError:
            return False
        else:
            return True

    def _prepend_schema_name(self, message: str) -> str:
        """
        If a custom schema name has been defined, prepends it to the error
        message that gets raised when a schema error occurs.
        """
        if self._name:
            message = "{0!r} {1!s}".format(self._name, message)
        return message

    def _validate_iterable(self, data: Any, s: Any, e: Union[str, None], i: bool, **kwargs: Any) -> Any:
        """Validate iterable types (list, tuple, set, frozenset)."""
        # Import here to avoid circular imports
        from ._schema_types import Or

        SchemaClass = self.__class__
        data = SchemaClass(type(s), error=e).validate(data, **kwargs)
        o: Or = Or(*s, error=e, schema=SchemaClass, ignore_extra_keys=i)
        return type(data)(o.validate(d, **kwargs) for d in data)

    def _validate_dict(self, data: Any, s: Any, e: Union[str, None], i: bool, **kwargs: Any) -> Any:
        """Validate dictionary types."""

        SchemaClass = self.__class__
        exitstack = ExitStack()
        data = SchemaClass(dict, error=e).validate(data, **kwargs)
        new: Dict = type(data)()  # new - is a dict of the validated values
        coverage: Set = set()  # matched schema keys
        # for each key and value find a schema entry matching them, if any
        sorted_skeys = sorted(s, key=self._dict_key_priority)
        for skey in sorted_skeys:
            if hasattr(skey, "reset"):
                exitstack.callback(skey.reset)

        # Create kwargs for key validation with custom validators disabled
        key_kwargs = kwargs.copy()
        key_kwargs["_disable_custom_validators"] = True

        # Create clean kwargs for value validation (without internal params)
        clean_kwargs = {k: v for k, v in kwargs.items() if not k.startswith("_")}

        with exitstack:
            # Evaluate dictionaries last
            data_items = sorted(
                data.items(), key=lambda value: isinstance(value[1], dict)
            )
            for key, value in data_items:
                for skey in sorted_skeys:
                    svalue = s[skey]
                    try:
                        # Use base Schema class for key validation to avoid issues with
                        # custom Schema subclasses that may not accept internal kwargs
                        nkey = Schema(skey, error=e).validate(key, **key_kwargs)
                    except SchemaError:
                        pass
                    else:
                        if isinstance(skey, Hook):
                            # As the content of the value makes little sense for
                            # keys with a hook, we reverse its meaning:
                            # we will only call the handler if the value does match
                            # In the case of the forbidden key hook,
                            # we will raise the SchemaErrorForbiddenKey exception
                            # on match, allowing for excluding a key only if its
                            # value has a certain type, and allowing Forbidden to
                            # work well in combination with Optional.
                            try:
                                nvalue = SchemaClass(svalue, error=e).validate(
                                    value, **clean_kwargs
                                )
                            except SchemaError:
                                continue
                            skey.handler(nkey, data, e)
                        else:
                            try:
                                nvalue = SchemaClass(
                                    svalue, error=e, ignore_extra_keys=i
                                ).validate(value, **clean_kwargs)
                            except SchemaError as x:
                                k = "Key '%s' error:" % nkey
                                message = self._prepend_schema_name(k)
                                raise SchemaError(
                                    [message] + x.autos,
                                    [e.format(data) if e else None] + x.errors,
                                )
                            else:
                                new[nkey] = nvalue
                                coverage.add(skey)
                                break
        required = set(k for k in s if not self._is_optional_type(k))
        if not required.issubset(coverage):
            missing_keys = required - coverage
            s_missing_keys = ", ".join(
                repr(k) for k in sorted(missing_keys, key=repr)
            )
            message = "Missing key%s: %s" % (
                _plural_s(missing_keys),
                s_missing_keys,
            )
            message = self._prepend_schema_name(message)
            raise SchemaMissingKeyError(message, e.format(data) if e else None)
        if not self._ignore_extra_keys and (len(new) != len(data)):
            wrong_keys = set(data.keys()) - set(new.keys())
            s_wrong_keys = ", ".join(repr(k) for k in sorted(wrong_keys, key=repr))
            message = "Wrong key%s %s in %r" % (
                _plural_s(wrong_keys),
                s_wrong_keys,
                data,
            )
            message = self._prepend_schema_name(message)
            raise SchemaWrongKeyError(message, e.format(data) if e else None)

        # Apply default-having optionals that haven't been used:
        defaults = (
            set(k for k in s if isinstance(k, Optional) and hasattr(k, "default"))
            - coverage
        )
        for default in defaults:
            new[default.key] = (
                _invoke_with_optional_kwargs(default.default, **kwargs)
                if callable(default.default)
                else default.default
            )

        return new

    def _validate_type(self, data: Any, s: Any, e: Union[str, None], **kwargs: Any) -> Any:
        """Validate type constraints."""
        if isinstance(data, s) and not (isinstance(data, bool) and s == int):
            return data
        else:
            message = "%r should be instance of %r" % (data, s.__name__)
            message = self._prepend_schema_name(message)
            raise SchemaUnexpectedTypeError(message, e.format(data) if e else None)

    def _validate_validator(self, data: Any, s: Any, e: Union[str, None], **kwargs: Any) -> Any:
        """Validate using a validator object (has validate method)."""
        # Remove internal kwargs before calling external validator's validate method
        clean_kwargs = {k: v for k, v in kwargs.items() if not k.startswith("_")}
        try:
            return s.validate(data, **clean_kwargs)
        except SchemaError as x:
            raise SchemaError(
                [None] + x.autos, [e.format(data) if e else None] + x.errors
            )
        except BaseException as x:
            message = "%r.validate(%r) raised %r" % (s, data, x)
            message = self._prepend_schema_name(message)
            raise SchemaError(message, e.format(data) if e else None)

    def _validate_callable(self, data: Any, s: Any, e: Union[str, None], **kwargs: Any) -> Any:
        """Validate using a callable function."""
        from ._schema_constants import _callable_str

        f = _callable_str(s)
        try:
            if s(data):
                return data
        except SchemaError as x:
            raise SchemaError(
                [None] + x.autos, [e.format(data) if e else None] + x.errors
            )
        except BaseException as x:
            message = "%s(%r) raised %r" % (f, data, x)
            message = self._prepend_schema_name(message)
            raise SchemaError(message, e.format(data) if e else None)
        message = "%s(%r) should evaluate to True" % (f, data)
        message = self._prepend_schema_name(message)
        raise SchemaError(message, e.format(data) if e else None)

    def _validate_comparable(self, data: Any, s: Any, e: Union[str, None], **kwargs: Any) -> Any:
        """Validate by direct comparison."""
        if s == data:
            return data
        else:
            message = "%r does not match %r" % (s, data)
            message = self._prepend_schema_name(message)
            raise SchemaError(message, e.format(data) if e else None)

    def _validate_custom(self, data: Any, validator_name: str, e: Union[str, None], **kwargs: Any) -> Any:
        """Validate using a registered custom validator."""
        if validator_name not in self._custom_validators:
            raise SchemaError(
                f"Unknown custom validator: {validator_name!r}",
                e.format(data) if e else None
            )
        validator = self._custom_validators[validator_name]
        try:
            return validator(data)
        except SchemaError as x:
            raise SchemaError(
                [None] + x.autos, [e.format(data) if e else None] + x.errors
            )
        except BaseException as x:
            from ._schema_constants import _callable_str

            f = _callable_str(validator)
            message = "%s(%r) raised %r" % (f, data, x)
            message = self._prepend_schema_name(message)
            raise SchemaError(message, e.format(data) if e else None)

    def validate(self, data: Any, **kwargs: Any) -> Any:
        """Validate data against the schema.

        This method dispatches to specific validation methods based on the
        schema type (flavor).
        """
        Schema = self.__class__
        s: Any = self._schema
        e: Union[str, None] = self._error
        i: bool = self._ignore_extra_keys

        # Import here to avoid circular imports
        from ._schema_types import Literal

        if isinstance(s, Literal):
            s = s.schema

        # Check if s is a string that refers to a custom validator
        # Skip if _disable_custom_validators is set (used for dict key validation)
        if isinstance(s, str) and s in self._custom_validators and not kwargs.get("_disable_custom_validators"):
            return self._validate_custom(data, s, e, **kwargs)

        # Remove internal kwargs before dispatching to avoid passing them to nested schemas
        # that might not accept them (e.g., user-defined Schema subclasses)
        clean_kwargs = {k: v for k, v in kwargs.items() if not k.startswith("_")}

        flavor = _priority(s)
        if flavor == ITERABLE:
            return self._validate_iterable(data, s, e, i, **clean_kwargs)
        if flavor == DICT:
            return self._validate_dict(data, s, e, i, **clean_kwargs)
        if flavor == TYPE:
            return self._validate_type(data, s, e, **clean_kwargs)
        if flavor == VALIDATOR:
            return self._validate_validator(data, s, e, **clean_kwargs)
        if flavor == CALLABLE:
            return self._validate_callable(data, s, e, **clean_kwargs)
        # COMPARABLE and other cases
        return self._validate_comparable(data, s, e, **clean_kwargs)

    def json_schema(
        self, schema_id: str, use_refs: bool = False, **kwargs: Any
    ) -> Dict[str, Any]:
        """Generate a draft-07 JSON schema dict representing the Schema.
        This method must be called with a schema_id.

        :param schema_id: The value of the $id on the main schema
        :param use_refs: Enable reusing object references in the resulting JSON schema.
                         Schemas with references are harder to read by humans, but are a lot smaller when there
                         is a lot of reuse
        """
        from ._schema_json_schema import JsonSchemaGenerator

        generator = JsonSchemaGenerator(self, schema_id, use_refs, **kwargs)
        return generator.generate()


class Optional(Schema):
    """Marker for an optional part of the validation Schema."""

    _MARKER = object()

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        default: Any = kwargs.pop("default", self._MARKER)
        super(Optional, self).__init__(*args, **kwargs)
        if default is not self._MARKER:
            if _priority(self._schema) != COMPARABLE:
                raise TypeError(
                    "Optional keys with defaults must have simple, "
                    "predictable values, like literal strings or ints. "
                    f'"{self._schema!r}" is too complex.'
                )
            self.default = default
            self.key = str(self._schema)

    def __hash__(self) -> int:
        return hash(self._schema)

    def __eq__(self, other: Any) -> bool:
        return (
            self.__class__ is other.__class__
            and getattr(self, "default", self._MARKER)
            == getattr(other, "default", self._MARKER)
            and self._schema == other._schema
        )

    def reset(self) -> None:
        if hasattr(self._schema, "reset"):
            self._schema.reset()


class Hook(Schema):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self.handler: Callable[..., Any] = kwargs.pop("handler", lambda *args: None)
        super(Hook, self).__init__(*args, **kwargs)
        self.key = self._schema


class Forbidden(Hook):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs["handler"] = self._default_function
        super(Forbidden, self).__init__(*args, **kwargs)

    @staticmethod
    def _default_function(nkey: Any, data: Any, error: Any) -> NoReturn:
        raise SchemaForbiddenKeyError(
            f"Forbidden key encountered: {nkey!r} in {data!r}", error
        )


class Const(Schema):
    def validate(self, data: Any, **kwargs: Any) -> Any:
        super(Const, self).validate(data, **kwargs)
        return data
