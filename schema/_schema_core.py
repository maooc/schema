"""Core Schema class with validation logic."""

from typing import TYPE_CHECKING, Any, Callable, Dict, NoReturn, Set, Union

if TYPE_CHECKING:
    from contextlib import ExitStack
else:
    try:
        from contextlib import ExitStack
    except ImportError:
        from contextlib2 import ExitStack

from schema._schema_exceptions import (
    SchemaError,
    SchemaForbiddenKeyError,
    SchemaMissingKeyError,
    SchemaUnexpectedTypeError,
    SchemaWrongKeyError,
)
from schema._schema_utils import (
    CALLABLE,
    COMPARABLE,
    DICT,
    ITERABLE,
    TYPE,
    VALIDATOR,
    _callable_str,
    _invoke_with_optional_kwargs,
    _plural_s,
    _priority,
)
from schema._schema_validators import Literal
from schema._schema_registry import get_validator, has_validator

if TYPE_CHECKING:
    from schema._schema_validators import Or


class Schema:
    """
    Entry point of the library, use this class to instantiate validation
    schema for the data that will be validated.
    """

    _custom_validators: Dict[str, "Schema"] = {}

    def __init__(
        self,
        schema: Any,
        error: Union[str, None] = None,
        ignore_extra_keys: bool = False,
        name: Union[str, None] = None,
        description: Union[str, None] = None,
        as_reference: bool = False,
        _use_registered_validators: bool = True,
    ) -> None:
        self._schema: Any = schema
        self._error: Union[str, None] = error
        self._ignore_extra_keys: bool = ignore_extra_keys
        self._name: Union[str, None] = name
        self._description: Union[str, None] = description
        self.as_reference: bool = as_reference
        self._use_registered_validators: bool = _use_registered_validators

        if as_reference and name is None:
            raise ValueError("Schema used as reference should have a name")

    def __repr__(self) -> str:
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

    @staticmethod
    def _dict_key_priority(s: Any) -> float:
        """Return priority for a given key object."""
        if isinstance(s, Hook):
            return _priority(s._schema) - 0.5
        if isinstance(s, Optional):
            return _priority(s._schema) + 0.5
        return _priority(s)

    @staticmethod
    def _is_optional_type(s: Any) -> bool:
        """Return True if the given key is optional (does not have to be found)"""
        return any(isinstance(s, optional_type) for optional_type in [Optional, Hook])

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

    def validate(self, data: Any, **kwargs: Dict[str, Any]) -> Any:
        """Validate data against the schema.
        
        This method acts as a dispatcher to type-specific validation methods.
        """
        Schema = self.__class__
        s: Any = self._schema
        e: Union[str, None] = self._error
        i: bool = self._ignore_extra_keys

        if isinstance(s, Literal):
            s = s.schema

        flavor = _priority(s)

        if flavor == ITERABLE:
            return self._validate_iterable(data, s, e, i, **kwargs)
        elif flavor == DICT:
            return self._validate_dict(data, s, e, i, **kwargs)
        elif flavor == TYPE:
            return self._validate_type(data, s, e)
        elif flavor == VALIDATOR:
            return self._validate_validator(data, s, e, **kwargs)
        elif flavor == CALLABLE:
            return self._validate_callable(data, s, e)
        else:
            if self._use_registered_validators and isinstance(s, str) and has_validator(s):
                return self._validate_registered_validator(data, s, e, **kwargs)
            return self._validate_comparable(data, s, e)

    def _validate_iterable(
        self, data: Any, s: Any, e: Union[str, None], i: bool, **kwargs: Any
    ) -> Any:
        """Validate iterable data (list, tuple, set, frozenset)."""
        Schema = self.__class__
        from schema._schema_validators import Or
        
        data = Schema(type(s), error=e).validate(data, **kwargs)
        o: Or = Or(*s, error=e, schema=Schema, ignore_extra_keys=i)
        return type(data)(o.validate(d, **kwargs) for d in data)

    def _validate_dict(
        self, data: Any, s: Any, e: Union[str, None], i: bool, **kwargs: Any
    ) -> Dict:
        """Validate dictionary data."""
        Schema = self.__class__
        
        exitstack = ExitStack()
        data = Schema(dict, error=e).validate(data, **kwargs)
        new: Dict = type(data)()
        coverage: Set = set()
        sorted_skeys = sorted(s, key=self._dict_key_priority)
        
        for skey in sorted_skeys:
            if hasattr(skey, "reset"):
                exitstack.callback(skey.reset)

        with exitstack:
            data_items = sorted(
                data.items(), key=lambda value: isinstance(value[1], dict)
            )
            for key, value in data_items:
                for skey in sorted_skeys:
                    svalue = s[skey]
                    try:
                        nkey = Schema(skey, error=e, _use_registered_validators=False).validate(key, **kwargs)
                    except SchemaError:
                        pass
                    else:
                        if isinstance(skey, Hook):
                            try:
                                nvalue = Schema(svalue, error=e).validate(
                                    value, **kwargs
                                )
                            except SchemaError:
                                continue
                            skey.handler(nkey, data, e)
                        else:
                            try:
                                nvalue = Schema(
                                    svalue, error=e, ignore_extra_keys=i
                                ).validate(value, **kwargs)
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

    def _validate_type(
        self, data: Any, s: type, e: Union[str, None]
    ) -> Any:
        """Validate data against a type."""
        if isinstance(data, s) and not (isinstance(data, bool) and s == int):
            return data
        else:
            message = "%r should be instance of %r" % (data, s.__name__)
            message = self._prepend_schema_name(message)
            raise SchemaUnexpectedTypeError(message, e.format(data) if e else None)

    def _validate_validator(
        self, data: Any, s: Any, e: Union[str, None], **kwargs: Any
    ) -> Any:
        """Validate data using a validator object with validate method."""
        try:
            return s.validate(data, **kwargs)
        except SchemaError as x:
            raise SchemaError(
                [None] + x.autos, [e.format(data) if e else None] + x.errors
            )
        except BaseException as x:
            message = "%r.validate(%r) raised %r" % (s, data, x)
            message = self._prepend_schema_name(message)
            raise SchemaError(message, e.format(data) if e else None)

    def _validate_callable(
        self, data: Any, s: Any, e: Union[str, None]
    ) -> Any:
        """Validate data using a callable."""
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

    def _validate_registered_validator(
        self, data: Any, validator_name: str, e: Union[str, None], **kwargs: Any
    ) -> Any:
        """Validate data using a registered custom validator."""
        validator = get_validator(validator_name)
        if validator is None:
            message = f"Unknown validator: {validator_name!r}"
            message = self._prepend_schema_name(message)
            raise SchemaError(message, e.format(data) if e else None)
        
        try:
            result = validator(data)
            return result if result is not None else data
        except SchemaError as x:
            raise SchemaError(
                [None] + x.autos, [e.format(data) if e else None] + x.errors
            )
        except BaseException as x:
            message = f"Validator {validator_name!r}({data!r}) raised {x!r}"
            message = self._prepend_schema_name(message)
            raise SchemaError(message, e.format(data) if e else None)

    def _validate_comparable(
        self, data: Any, s: Any, e: Union[str, None]
    ) -> Any:
        """Validate data by direct comparison."""
        if s == data:
            return data
        else:
            message = "%r does not match %r" % (s, data)
            message = self._prepend_schema_name(message)
            raise SchemaError(message, e.format(data) if e else None)

    @classmethod
    def register_validator(cls, name: str, validator: Any) -> None:
        """Register a custom validator that can be referenced by name.

        :param name: The name to reference this validator by in schemas
        :param validator: A callable that takes data and returns validated data
        """
        from schema._schema_registry import register_validator
        register_validator(name, validator)

    @classmethod
    def unregister_validator(cls, name: str) -> None:
        """Remove a custom validator from the registry.

        :param name: The name of the validator to remove
        """
        from schema._schema_registry import unregister_validator
        unregister_validator(name)


class Const(Schema):
    def validate(self, data: Any, **kwargs: Any) -> Any:
        super(Const, self).validate(data, **kwargs)
        return data


class Optional(Schema):
    """Marker for an optional part of the validation Schema."""

    _MARKER = object()

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        default: Any = kwargs.pop("default", self._MARKER)
        kwargs["_use_registered_validators"] = False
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
        kwargs["_use_registered_validators"] = False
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
