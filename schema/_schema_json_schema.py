"""JSON Schema generation logic."""

import re
from typing import Any, Dict, Union, cast

from ._schema_constants import (
    COMPARABLE,
    DICT,
    ITERABLE,
    TYPE,
    VALIDATOR,
    _invoke_with_optional_kwargs,
    _priority,
)
from ._schema_core import Optional, Hook
from ._schema_types import And, Literal, Or, Regex


class JsonSchemaGenerator:
    """Generator for JSON Schema output."""

    def __init__(
        self,
        schema: "Schema",
        schema_id: str,
        use_refs: bool = False,
        **kwargs: Any,
    ) -> None:
        self.schema = schema
        self.schema_id = schema_id
        self.use_refs = use_refs
        self.kwargs = kwargs
        self.seen: Dict[int, Dict[str, Any]] = {}
        self.definitions_by_name: Dict[str, Dict[str, Any]] = {}

    def generate(self) -> Dict[str, Any]:
        """Generate the JSON Schema."""
        return self._json_schema(self.schema, True)

    def _json_schema(
        self,
        schema: "Schema",
        is_main_schema: bool = True,
        title: Union[str, None] = None,
        description: Union[str, None] = None,
        allow_reference: bool = True,
    ) -> Dict[str, Any]:
        def _create_or_use_ref(return_dict: Dict[str, Any]) -> Dict[str, Any]:
            """If not already seen, return the provided part of the schema unchanged.
            If already seen, give an id to the already seen dict and return a reference to the previous part
            of the schema instead.
            """
            if not self.use_refs or is_main_schema:
                return return_schema

            hashed = hash(repr(sorted(return_dict.items())))
            if hashed not in self.seen:
                self.seen[hashed] = return_dict
                return return_dict
            else:
                id_str = "#" + str(hashed)
                self.seen[hashed]["$id"] = id_str
                return {"$ref": id_str}

        def _get_type_name(python_type: type) -> str:
            """Return the JSON schema name for a Python type"""
            if python_type == str:
                return "string"
            elif python_type == int:
                return "integer"
            elif python_type == float:
                return "number"
            elif python_type == bool:
                return "boolean"
            elif python_type == list:
                return "array"
            elif python_type == dict:
                return "object"
            return "string"

        def _to_json_type(value: Any) -> Any:
            """Attempt to convert a constant value (for "const" and "default") to a JSON serializable value"""
            if value is None or type(value) in (str, int, float, bool, list, dict):
                return value

            if type(value) in (tuple, set, frozenset):
                return list(value)

            if isinstance(value, Literal):
                return value.schema

            return str(value)

        def _to_schema(s: Any, ignore_extra_keys: bool) -> "Schema":
            from ._schema_core import Schema

            if not isinstance(s, Schema):
                return Schema(s, ignore_extra_keys=ignore_extra_keys)

            return s

        s: Any = schema.schema
        i: bool = schema.ignore_extra_keys
        flavor = _priority(s)

        return_schema: Dict[str, Any] = {}

        return_description: Union[str, None] = description or schema.description
        if return_description:
            return_schema["description"] = return_description
        if title:
            return_schema["title"] = title

        # Check if we have to create a common definition and use as reference
        if allow_reference and schema.as_reference:
            # Generate sub schema if not already done
            if schema.name not in self.definitions_by_name:
                self.definitions_by_name[
                    cast(str, schema.name)
                ] = {}  # Avoid infinite loop
                self.definitions_by_name[cast(str, schema.name)] = self._json_schema(
                    schema, is_main_schema=False, allow_reference=False
                )

            return_schema["$ref"] = "#/definitions/" + cast(str, schema.name)
        else:
            if schema.name and not title:
                return_schema["title"] = schema.name

            if flavor == TYPE:
                # Handle type
                return_schema["type"] = _get_type_name(s)
            elif flavor == ITERABLE:
                # Handle arrays or dict schema

                return_schema["type"] = "array"
                if len(s) == 1:
                    return_schema["items"] = self._json_schema(
                        _to_schema(s[0], i), is_main_schema=False
                    )
                elif len(s) > 1:
                    return_schema["items"] = self._json_schema(
                        _to_schema(Or(*s), i), is_main_schema=False
                    )
            elif isinstance(s, Or):
                # Handle Or values

                # Check if we can use an enum
                if all(
                    priority == COMPARABLE
                    for priority in [_priority(value) for value in s.args]
                ):
                    or_values = [
                        str(s) if isinstance(s, Literal) else s for s in s.args
                    ]
                    # All values are simple, can use enum or const
                    if len(or_values) == 1:
                        or_value = or_values[0]
                        if or_value is None:
                            return_schema["type"] = "null"
                        else:
                            return_schema["const"] = _to_json_type(or_value)
                        return return_schema
                    return_schema["enum"] = or_values
                else:
                    # No enum, let's go with recursive calls
                    any_of_values = []
                    for or_key in s.args:
                        new_value = self._json_schema(
                            _to_schema(or_key, i), is_main_schema=False
                        )
                        if new_value != {} and new_value not in any_of_values:
                            any_of_values.append(new_value)
                    if len(any_of_values) == 1:
                        # Only one representable condition remains, do not put under anyOf
                        return_schema.update(any_of_values[0])
                    else:
                        return_schema["anyOf"] = any_of_values
            elif isinstance(s, And):
                # Handle And values
                all_of_values = []
                for and_key in s.args:
                    new_value = self._json_schema(
                        _to_schema(and_key, i), is_main_schema=False
                    )
                    if new_value != {} and new_value not in all_of_values:
                        all_of_values.append(new_value)
                if len(all_of_values) == 1:
                    # Only one representable condition remains, do not put under allOf
                    return_schema.update(all_of_values[0])
                else:
                    return_schema["allOf"] = all_of_values
            elif flavor == COMPARABLE:
                if s is None:
                    return_schema["type"] = "null"
                else:
                    return_schema["const"] = _to_json_type(s)
            elif flavor == VALIDATOR and type(s) == Regex:
                return_schema["type"] = "string"
                # JSON schema uses ECMAScript regex syntax
                # Translating one to another is not easy, but this should work for simple cases
                return_schema["pattern"] = re.sub(
                    r"\(\?P<[a-z\d_]+>", "(", s.pattern_str
                ).replace("/", r"\/")
            else:
                if flavor != DICT:
                    # If not handled, do not check
                    return return_schema

                # Schema is a dict

                required_keys = []
                expanded_schema = {}
                additional_properties = i
                for key in s:
                    if isinstance(key, Hook):
                        continue

                    def _key_allows_additional_properties(key: Any) -> bool:
                        """Check if a key is broad enough to allow additional properties"""
                        if isinstance(key, Optional):
                            return _key_allows_additional_properties(key.schema)

                        return key == str or key == object

                    def _get_key_title(key: Any) -> Union[str, None]:
                        """Get the title associated to a key (as specified in a Literal object). Return None if not a Literal"""
                        if isinstance(key, Optional):
                            return _get_key_title(key.schema)

                        if isinstance(key, Literal):
                            return key.title

                        return None

                    def _get_key_description(key: Any) -> Union[str, None]:
                        """Get the description associated to a key (as specified in a Literal object). Return None if not a Literal"""
                        if isinstance(key, Optional):
                            return _get_key_description(key.schema)

                        if isinstance(key, Literal):
                            return key.description

                        return None

                    def _get_key_name(key: Any) -> Any:
                        """Get the name of a key (as specified in a Literal object). Return the key unchanged if not a Literal"""
                        if isinstance(key, Optional):
                            return _get_key_name(key.schema)

                        if isinstance(key, Literal):
                            return key.schema

                        return key

                    additional_properties = (
                        additional_properties
                        or _key_allows_additional_properties(key)
                    )
                    sub_schema = _to_schema(s[key], ignore_extra_keys=i)
                    key_name = _get_key_name(key)

                    if isinstance(key_name, str):
                        if not isinstance(key, Optional):
                            required_keys.append(key_name)
                        expanded_schema[key_name] = self._json_schema(
                            sub_schema,
                            is_main_schema=False,
                            title=_get_key_title(key),
                            description=_get_key_description(key),
                        )
                        if isinstance(key, Optional) and hasattr(key, "default"):
                            expanded_schema[key_name]["default"] = _to_json_type(
                                _invoke_with_optional_kwargs(key.default, **self.kwargs)
                                if callable(key.default)
                                else key.default
                            )
                    elif isinstance(key_name, Or):
                        # JSON schema does not support having a key named one name or another, so we just add both options
                        # This is less strict because we cannot enforce that one or the other is required

                        for or_key in key_name.args:
                            expanded_schema[_get_key_name(or_key)] = self._json_schema(
                                sub_schema,
                                is_main_schema=False,
                                description=_get_key_description(or_key),
                            )

                return_schema.update(
                    {
                        "type": "object",
                        "properties": expanded_schema,
                        "required": required_keys,
                        "additionalProperties": additional_properties,
                    }
                )

        if is_main_schema:
            return_schema.update(
                {
                    "$id": self.schema_id,
                    "$schema": "http://json-schema.org/draft-07/schema#",
                }
            )
            if self.schema.name:
                return_schema["title"] = self.schema.name

            if self.definitions_by_name:
                return_schema["definitions"] = {}
                for definition_name, definition in self.definitions_by_name.items():
                    return_schema["definitions"][definition_name] = definition

        return _create_or_use_ref(return_schema)
