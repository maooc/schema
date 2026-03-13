"""Tests for custom validator registration feature."""

import re
from typing import Any

import pytest

from schema import Schema, SchemaError


class TestCustomValidatorRegistration:
    """Test cases for Schema.register_validator functionality."""

    def setup_method(self):
        """Clear registered validators before each test."""
        # Store original validators
        self._original_validators = Schema.get_registered_validators()
        # Clear all validators
        for name in list(self._original_validators.keys()):
            Schema.unregister_validator(name)

    def teardown_method(self):
        """Restore original validators after each test."""
        # Clear current validators
        for name in list(Schema.get_registered_validators().keys()):
            Schema.unregister_validator(name)
        # Restore original validators
        for name, validator in self._original_validators.items():
            Schema.register_validator(name, validator)

    def test_register_simple_validator(self):
        """Test registering a simple validator function."""
        def email_validator(value: Any) -> str:
            if not isinstance(value, str):
                raise SchemaError(f"Expected string, got {type(value).__name__}")
            if "@" not in value:
                raise SchemaError(f"Invalid email: {value}")
            return value.lower()

        Schema.register_validator("email_validator", email_validator)

        # Test valid email
        schema = Schema({"email": "email_validator"})
        result = schema.validate({"email": "Test@Example.com"})
        assert result == {"email": "test@example.com"}

        # Test invalid email (missing @)
        with pytest.raises(SchemaError) as exc_info:
            schema.validate({"email": "invalid-email"})
        assert "Invalid email" in str(exc_info.value)

    def test_register_validator_with_type_check(self):
        """Test registering a validator that checks types."""
        def positive_int_validator(value: Any) -> int:
            if not isinstance(value, int):
                raise SchemaError(f"Expected int, got {type(value).__name__}")
            if value <= 0:
                raise SchemaError(f"Expected positive integer, got {value}")
            return value

        Schema.register_validator("positive_int", positive_int_validator)

        schema = Schema({"count": "positive_int"})

        # Valid positive integer
        assert schema.validate({"count": 5}) == {"count": 5}

        # Zero should fail
        with pytest.raises(SchemaError):
            schema.validate({"count": 0})

        # Negative should fail
        with pytest.raises(SchemaError):
            schema.validate({"count": -1})

        # Non-integer should fail
        with pytest.raises(SchemaError):
            schema.validate({"count": "5"})

    def test_register_validator_with_transformation(self):
        """Test registering a validator that transforms data."""
        def trim_string_validator(value: Any) -> str:
            if not isinstance(value, str):
                raise SchemaError(f"Expected string, got {type(value).__name__}")
            return value.strip()

        Schema.register_validator("trimmed", trim_string_validator)

        schema = Schema({"name": "trimmed"})
        result = schema.validate({"name": "  John Doe  "})
        assert result == {"name": "John Doe"}

    def test_multiple_custom_validators(self):
        """Test using multiple custom validators in one schema."""
        def email_validator(value: Any) -> str:
            if not isinstance(value, str) or "@" not in value:
                raise SchemaError(f"Invalid email: {value}")
            return value.lower()

        def phone_validator(value: Any) -> str:
            if not isinstance(value, str):
                raise SchemaError(f"Expected string, got {type(value).__name__}")
            # Simple phone validation: must contain at least 10 digits
            digits = re.sub(r"\D", "", value)
            if len(digits) < 10:
                raise SchemaError(f"Invalid phone number: {value}")
            return digits

        Schema.register_validator("email_validator", email_validator)
        Schema.register_validator("phone_validator", phone_validator)

        schema = Schema({
            "email": "email_validator",
            "phone": "phone_validator",
        })

        result = schema.validate({
            "email": "User@Example.com",
            "phone": "(555) 123-4567",
        })
        assert result == {
            "email": "user@example.com",
            "phone": "5551234567",
        }

    def test_unregister_validator(self):
        """Test unregistering a validator."""
        def dummy_validator(value: Any) -> Any:
            return value

        Schema.register_validator("dummy", dummy_validator)
        assert "dummy" in Schema.get_registered_validators()

        # Test that registered validator works
        schema = Schema({"field": "dummy"})
        result = schema.validate({"field": "value"})
        assert result == {"field": "value"}

        Schema.unregister_validator("dummy")
        assert "dummy" not in Schema.get_registered_validators()

        # After unregistering, the validator name is treated as a literal string
        schema2 = Schema({"field": "dummy"})
        with pytest.raises(SchemaError) as exc_info:
            schema2.validate({"field": "value"})
        # Now "dummy" is treated as a literal string to compare against
        assert "does not match" in str(exc_info.value)

    def test_get_registered_validators(self):
        """Test getting registered validators."""
        def validator1(value: Any) -> Any:
            return value

        def validator2(value: Any) -> Any:
            return value

        Schema.register_validator("validator1", validator1)
        Schema.register_validator("validator2", validator2)

        validators = Schema.get_registered_validators()
        assert "validator1" in validators
        assert "validator2" in validators
        assert validators["validator1"] is validator1
        assert validators["validator2"] is validator2

        # Returned dict should be a copy
        validators.clear()
        assert "validator1" in Schema.get_registered_validators()

    def test_register_non_callable_raises_error(self):
        """Test that registering a non-callable raises TypeError."""
        with pytest.raises(TypeError) as exc_info:
            Schema.register_validator("not_callable", "string_value")
        assert "callable" in str(exc_info.value).lower()

    def test_custom_validator_with_nested_schema(self):
        """Test custom validators in nested schemas."""
        def url_validator(value: Any) -> str:
            if not isinstance(value, str):
                raise SchemaError(f"Expected string, got {type(value).__name__}")
            if not value.startswith(("http://", "https://")):
                raise SchemaError(f"Invalid URL: {value}")
            return value

        Schema.register_validator("url", url_validator)

        schema = Schema({
            "website": "url",
            "social": {
                "twitter": "url",
            },
        })

        result = schema.validate({
            "website": "https://example.com",
            "social": {
                "twitter": "https://twitter.com/user",
            },
        })
        assert result["website"] == "https://example.com"
        assert result["social"]["twitter"] == "https://twitter.com/user"

    def test_custom_validator_in_list(self):
        """Test custom validators with list schemas."""
        def non_empty_string_validator(value: Any) -> str:
            if not isinstance(value, str):
                raise SchemaError(f"Expected string, got {type(value).__name__}")
            if not value.strip():
                raise SchemaError("String cannot be empty")
            return value

        Schema.register_validator("non_empty", non_empty_string_validator)

        schema = Schema(["non_empty"])

        # Valid list
        result = schema.validate(["hello", "world"])
        assert result == ["hello", "world"]

        # Empty string should fail
        with pytest.raises(SchemaError):
            schema.validate(["hello", "", "world"])

    def test_custom_validator_with_error_message(self):
        """Test custom validator with custom error message in schema."""
        def strict_positive_validator(value: Any) -> int:
            if not isinstance(value, int) or value <= 0:
                raise SchemaError(f"Value must be positive integer")
            return value

        Schema.register_validator("strict_positive", strict_positive_validator)

        schema = Schema(
            {"count": "strict_positive"},
            error="Validation failed for count"
        )

        with pytest.raises(SchemaError) as exc_info:
            schema.validate({"count": -5})
        # The custom error message should be included
        assert "Validation failed" in str(exc_info.value)

    def test_validator_returning_transformed_value(self):
        """Test that validator can return transformed values."""
        def uppercase_validator(value: Any) -> str:
            if not isinstance(value, str):
                raise SchemaError(f"Expected string")
            return value.upper()

        Schema.register_validator("uppercase", uppercase_validator)

        schema = Schema({"code": "uppercase"})
        result = schema.validate({"code": "abc123"})
        assert result == {"code": "ABC123"}

    def test_unknown_validator_raises_error(self):
        """Test that using an unknown validator name as root schema falls back to literal comparison."""
        # When an unregistered string is used as root schema, it's treated as a literal value
        schema = Schema("nonexistent_validator")

        # Matching the literal value should work
        result = schema.validate("nonexistent_validator")
        assert result == "nonexistent_validator"

        # Non-matching value should raise SchemaError
        with pytest.raises(SchemaError) as exc_info:
            schema.validate("some_value")
        assert "does not match" in str(exc_info.value)

    def test_validator_name_same_as_key_name(self):
        """Test that validator name same as field name doesn't affect key matching.
        
        This tests the fix for the issue where registering a validator with the same
        name as a field would incorrectly trigger validation during key matching.
        """
        def email_validator(value: Any) -> str:
            if not isinstance(value, str):
                raise SchemaError(f"Expected string, got {type(value).__name__}")
            if "@" not in value:
                raise SchemaError(f"Invalid email: {value}")
            return value.lower()

        # Register a validator with the same name as a common field name
        Schema.register_validator("email", email_validator)

        # Use "email" as the key name, and "email" (the validator) as the value schema
        # The key "email" should be matched as a literal string, not as a validator
        schema = Schema({"email": "email"})

        # This should work: key "email" matches field name "email", 
        # and value is validated using the "email" validator
        result = schema.validate({"email": "Test@Example.com"})
        assert result == {"email": "test@example.com"}

        # Invalid email should still fail
        with pytest.raises(SchemaError) as exc_info:
            schema.validate({"email": "invalid-email"})
        assert "Invalid email" in str(exc_info.value)

        # Test with different key name but same validator
        schema2 = Schema({"user_email": "email"})
        result2 = schema2.validate({"user_email": "User@Example.com"})
        assert result2 == {"user_email": "user@example.com"}


class TestCustomValidatorEdgeCases:
    """Edge case tests for custom validators."""

    def setup_method(self):
        """Clear registered validators before each test."""
        self._original_validators = Schema.get_registered_validators()
        for name in list(self._original_validators.keys()):
            Schema.unregister_validator(name)

    def teardown_method(self):
        """Restore original validators after each test."""
        for name in list(Schema.get_registered_validators().keys()):
            Schema.unregister_validator(name)
        for name, validator in self._original_validators.items():
            Schema.register_validator(name, validator)

    def test_validator_raising_schemaerror(self):
        """Test validator that raises SchemaError directly."""
        def failing_validator(value: Any) -> Any:
            raise SchemaError("Custom error message")

        Schema.register_validator("failing", failing_validator)

        schema = Schema({"field": "failing"})
        with pytest.raises(SchemaError) as exc_info:
            schema.validate({"field": "value"})
        assert "Custom error message" in str(exc_info.value)

    def test_validator_with_none_value(self):
        """Test validator that handles None values."""
        def nullable_string_validator(value: Any) -> Any:
            if value is None:
                return None
            if not isinstance(value, str):
                raise SchemaError(f"Expected string or None")
            return value

        Schema.register_validator("nullable_string", nullable_string_validator)

        schema = Schema({"name": "nullable_string"})

        assert schema.validate({"name": None}) == {"name": None}
        assert schema.validate({"name": "test"}) == {"name": "test"}

        with pytest.raises(SchemaError):
            schema.validate({"name": 123})

    def test_validator_name_collision(self):
        """Test that registering with same name overwrites previous validator."""
        def validator1(value: Any) -> str:
            return "v1"

        def validator2(value: Any) -> str:
            return "v2"

        Schema.register_validator("test_validator", validator1)
        Schema.register_validator("test_validator", validator2)

        schema = Schema({"field": "test_validator"})
        result = schema.validate({"field": "any_value"})
        assert result == {"field": "v2"}

    def test_validator_with_complex_return_type(self):
        """Test validator returning complex types."""
        def parse_list_validator(value: Any) -> list:
            if isinstance(value, list):
                return value
            if isinstance(value, str):
                return [item.strip() for item in value.split(",")]
            raise SchemaError(f"Cannot convert to list: {value}")

        Schema.register_validator("comma_list", parse_list_validator)

        schema = Schema({"tags": "comma_list"})

        result = schema.validate({"tags": "python, schema, validation"})
        assert result == {"tags": ["python", "schema", "validation"]}

        result = schema.validate({"tags": ["a", "b", "c"]})
        assert result == {"tags": ["a", "b", "c"]}
