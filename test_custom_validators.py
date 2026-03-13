"""Unit tests for custom validator registration functionality."""

import pytest
from schema import (
    Schema,
    SchemaError,
    register_validator,
    unregister_validator,
    get_validator,
    has_validator,
    clear_validators,
    Optional,
)


def setup_function():
    """Clear all registered validators before each test."""
    clear_validators()


def teardown_function():
    """Clear all registered validators after each test."""
    clear_validators()


def test_register_simple_validator():
    """Test registering a simple validator function."""
    def validate_positive(data):
        if data <= 0:
            raise ValueError("Value must be positive")
        return data

    register_validator("positive", validate_positive)
    
    assert has_validator("positive")
    assert get_validator("positive") == validate_positive


def test_unregister_validator():
    """Test unregistering a validator."""
    def validate_positive(data):
        return data

    register_validator("positive", validate_positive)
    assert has_validator("positive")
    
    unregister_validator("positive")
    assert not has_validator("positive")


def test_schema_with_registered_validator():
    """Test using a registered validator in a Schema."""
    def validate_email(data):
        if "@" not in data:
            raise ValueError("Invalid email format")
        return data

    register_validator("email_validator", validate_email)
    
    schema = Schema({"email": "email_validator"})
    
    result = schema.validate({"email": "test@example.com"})
    assert result == {"email": "test@example.com"}
    
    with pytest.raises(SchemaError):
        schema.validate({"email": "invalid-email"})


def test_schema_with_unknown_validator():
    """Test that unknown validator name is treated as a literal string match."""
    schema = Schema({"email": "unknown_validator"})
    
    result = schema.validate({"email": "unknown_validator"})
    assert result == {"email": "unknown_validator"}
    
    with pytest.raises(SchemaError):
        schema.validate({"email": "test@example.com"})


def test_multiple_validators():
    """Test registering and using multiple validators."""
    def validate_positive(data):
        if data <= 0:
            raise ValueError("Must be positive")
        return data
    
    def validate_even(data):
        if data % 2 != 0:
            raise ValueError("Must be even")
        return data

    register_validator("positive", validate_positive)
    register_validator("even", validate_even)
    
    schema = Schema({
        "id": "positive",
        "count": "even",
    })
    
    result = schema.validate({"id": 1, "count": 2})
    assert result == {"id": 1, "count": 2}
    
    with pytest.raises(SchemaError):
        schema.validate({"id": -1, "count": 2})
    
    with pytest.raises(SchemaError):
        schema.validate({"id": 1, "count": 3})


def test_validator_with_schema_error():
    """Test that SchemaError from validator is properly propagated."""
    def validate_custom(data):
        raise SchemaError("Custom validation failed")
    
    register_validator("custom", validate_custom)
    
    schema = Schema({"field": "custom"})
    
    with pytest.raises(SchemaError) as exc_info:
        schema.validate({"field": "value"})
    
    assert "Custom validation failed" in str(exc_info.value)


def test_validator_returning_none():
    """Test that validator returning None uses original data."""
    def validate_non_empty(data):
        if not data:
            raise ValueError("Value cannot be empty")
        return None
    
    register_validator("non_empty", validate_non_empty)
    
    schema = Schema({"field": "non_empty"})
    
    result = schema.validate({"field": "value"})
    assert result == {"field": "value"}


def test_validator_transforming_data():
    """Test that validator can transform data."""
    def validate_uppercase(data):
        return data.upper()
    
    register_validator("uppercase", validate_uppercase)
    
    schema = Schema({"name": "uppercase"})
    
    result = schema.validate({"name": "test"})
    assert result == {"name": "TEST"}


def test_schema_class_register_method():
    """Test using Schema.register_validator class method."""
    def validate_length(data):
        if len(data) < 3:
            raise ValueError("Too short")
        return data
    
    Schema.register_validator("min_length", validate_length)
    
    assert has_validator("min_length")
    
    schema = Schema({"field": "min_length"})
    
    result = schema.validate({"field": "abc"})
    assert result == {"field": "abc"}
    
    with pytest.raises(SchemaError):
        schema.validate({"field": "ab"})


def test_schema_class_unregister_method():
    """Test using Schema.unregister_validator class method."""
    def validate_dummy(data):
        return data
    
    Schema.register_validator("dummy", validate_dummy)
    assert has_validator("dummy")
    
    Schema.unregister_validator("dummy")
    assert not has_validator("dummy")


def test_validator_with_custom_error_message():
    """Test validator with custom error message in schema."""
    def validate_positive(data):
        if data <= 0:
            raise ValueError("Not positive")
        return data
    
    register_validator("positive", validate_positive)
    
    schema = Schema({"value": "positive"}, error="Custom error message")
    
    with pytest.raises(SchemaError) as exc_info:
        schema.validate({"value": -1})
    
    assert "Custom error message" in str(exc_info.value)


def test_validator_in_nested_schema():
    """Test using registered validator in nested schema."""
    def validate_email(data):
        if "@" not in data:
            raise ValueError("Invalid email")
        return data
    
    register_validator("email", validate_email)
    
    schema = Schema({
        "user": {
            "email": "email",
            "name": str,
        }
    })
    
    result = schema.validate({
        "user": {
            "email": "test@example.com",
            "name": "Test User",
        }
    })
    
    assert result == {
        "user": {
            "email": "test@example.com",
            "name": "Test User",
        }
    }
    
    with pytest.raises(SchemaError):
        schema.validate({
            "user": {
                "email": "invalid",
                "name": "Test User",
            }
        })


def test_validator_in_list_schema():
    """Test using registered validator in list schema."""
    def validate_positive(data):
        if data <= 0:
            raise ValueError("Not positive")
        return data
    
    register_validator("positive", validate_positive)
    
    schema = Schema([{"value": "positive"}])
    
    result = schema.validate([
        {"value": 1},
        {"value": 2},
    ])
    
    assert result == [
        {"value": 1},
        {"value": 2},
    ]
    
    with pytest.raises(SchemaError):
        schema.validate([
            {"value": 1},
            {"value": -1},
        ])


def test_clear_validators():
    """Test clearing all registered validators."""
    def validate_a(data):
        return data
    
    def validate_b(data):
        return data
    
    register_validator("a", validate_a)
    register_validator("b", validate_b)
    
    assert has_validator("a")
    assert has_validator("b")
    
    clear_validators()
    
    assert not has_validator("a")
    assert not has_validator("b")


def test_validator_with_optional_key():
    """Test using registered validator with optional key."""
    def validate_email(data):
        if "@" not in data:
            raise ValueError("Invalid email")
        return data
    
    register_validator("email", validate_email)
    
    schema = Schema({
        "name": str,
        Optional("email"): "email",
    })
    
    result1 = schema.validate({"name": "Test"})
    assert result1 == {"name": "Test"}
    
    result2 = schema.validate({"name": "Test", "email": "test@example.com"})
    assert result2 == {"name": "Test", "email": "test@example.com"}
    
    with pytest.raises(SchemaError):
        schema.validate({"name": "Test", "email": "invalid"})


def test_validator_replacing_existing():
    """Test that registering with same name replaces existing validator."""
    def validate_v1(data):
        return "v1"
    
    def validate_v2(data):
        return "v2"
    
    register_validator("test", validate_v1)
    assert get_validator("test") == validate_v1
    
    register_validator("test", validate_v2)
    assert get_validator("test") == validate_v2


def test_unregister_nonexistent():
    """Test that unregistering non-existent validator doesn't raise error."""
    unregister_validator("nonexistent")
