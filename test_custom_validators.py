import unittest
from schema import Schema, SchemaError


class TestCustomValidators(unittest.TestCase):
    """Test custom validator registration functionality"""

    def setUp(self):
        """Set up test fixtures"""
        # Clean up any existing validators before each test
        Schema._custom_validators = {}

    def test_register_validator(self):
        """Test registering a custom validator"""
        # Define a simple validator
        def email_validator(data):
            if '@' not in data:
                raise SchemaError(f"{data!r} is not a valid email")
            return data

        # Register the validator
        Schema.register_validator('email', email_validator)

        # Verify it's registered
        self.assertIn('email', Schema._custom_validators)

    def test_use_custom_validator(self):
        """Test using a custom validator in a schema"""
        # Define and register a validator
        def positive_number(data):
            if not isinstance(data, (int, float)) or data <= 0:
                raise SchemaError(f"{data!r} is not a positive number")
            return data

        Schema.register_validator('positive', positive_number)

        # Test with valid data
        schema = Schema('positive')
        self.assertEqual(schema.validate(42), 42)

        # Test with invalid data
        with self.assertRaises(SchemaError):
            schema.validate(-10)

        with self.assertRaises(SchemaError):
            schema.validate('not a number')

    def test_use_custom_validator_in_dict(self):
        """Test using a custom validator in a dictionary schema"""
        # Define and register validators
        def email_validator(data):
            if '@' not in data:
                raise SchemaError(f"{data!r} is not a valid email")
            return data

        def positive_number(data):
            if not isinstance(data, (int, float)) or data <= 0:
                raise SchemaError(f"{data!r} is not a positive number")
            return data

        Schema.register_validator('email', email_validator)
        Schema.register_validator('positive', positive_number)

        # Test schema with custom validators
        schema = Schema({
            'email': 'email',
            'age': 'positive'
        })

        # Test with valid data
        valid_data = {'email': 'test@example.com', 'age': 25}
        self.assertEqual(schema.validate(valid_data), valid_data)

        # Test with invalid email
        invalid_email_data = {'email': 'testexample.com', 'age': 25}
        with self.assertRaises(SchemaError):
            schema.validate(invalid_email_data)

        # Test with invalid age
        invalid_age_data = {'email': 'test@example.com', 'age': -5}
        with self.assertRaises(SchemaError):
            schema.validate(invalid_age_data)

        # Test with missing email
        missing_email_data = {'age': 25}
        with self.assertRaises(SchemaError):
            schema.validate(missing_email_data)

    def test_unregister_validator(self):
        """Test unregistering a custom validator"""
        # Define and register a validator
        def test_validator(data):
            return data

        Schema.register_validator('test', test_validator)
        self.assertIn('test', Schema._custom_validators)

        # Unregister it
        Schema.unregister_validator('test')
        self.assertNotIn('test', Schema._custom_validators)

    def test_unregister_nonexistent_validator(self):
        """Test unregistering a nonexistent validator (should not raise)"""
        # This should not raise an exception
        Schema.unregister_validator('nonexistent')

    def test_nonexistent_validator(self):
        """Test using a nonexistent validator (should raise)"""
        schema = Schema('nonexistent')
        with self.assertRaises(SchemaError):
            # This should fall through to the comparison validation
            # since 'nonexistent' is not a registered validator
            # and it's a string, it will compare directly
            schema.validate('not nonexistent')


if __name__ == '__main__':
    unittest.main()
