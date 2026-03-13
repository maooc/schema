"""Custom validator registry for schema validation."""

from typing import Any, Callable, Dict, Optional


class ValidatorRegistry:
    """Registry for custom validators that can be referenced by name in schemas."""

    _instance: Optional["ValidatorRegistry"] = None
    _validators: Dict[str, Callable[[Any], Any]]

    def __new__(cls) -> "ValidatorRegistry":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._validators = {}
        return cls._instance

    def register(self, name: str, validator: Callable[[Any], Any]) -> None:
        """Register a validator with a given name.

        :param name: The name to reference this validator by in schemas
        :param validator: A callable that takes data and returns validated data or raises an exception
        """
        self._validators[name] = validator

    def unregister(self, name: str) -> None:
        """Remove a validator from the registry.

        :param name: The name of the validator to remove
        """
        if name in self._validators:
            del self._validators[name]

    def get(self, name: str) -> Optional[Callable[[Any], Any]]:
        """Get a validator by name.

        :param name: The name of the validator to retrieve
        :return: The validator callable, or None if not found
        """
        return self._validators.get(name)

    def has(self, name: str) -> bool:
        """Check if a validator is registered.

        :param name: The name of the validator to check
        :return: True if the validator is registered, False otherwise
        """
        return name in self._validators

    def clear(self) -> None:
        """Remove all registered validators."""
        self._validators.clear()

    @property
    def validators(self) -> Dict[str, Callable[[Any], Any]]:
        """Return a copy of all registered validators."""
        return dict(self._validators)


_registry: ValidatorRegistry = ValidatorRegistry()


def register_validator(name: str, validator: Callable[[Any], Any]) -> None:
    """Register a custom validator that can be referenced by name in schemas.

    :param name: The name to reference this validator by in schemas
    :param validator: A callable that takes data and returns validated data or raises an exception

    Example:
        >>> def validate_email(data):
        ...     if '@' not in data:
        ...         raise ValueError('Invalid email')
        ...     return data
        >>> register_validator('email', validate_email)
        >>> Schema({'email': 'email_validator'}).validate({'email': 'test@example.com'})
    """
    _registry.register(name, validator)


def unregister_validator(name: str) -> None:
    """Remove a custom validator from the registry.

    :param name: The name of the validator to remove
    """
    _registry.unregister(name)


def get_validator(name: str) -> Optional[Callable[[Any], Any]]:
    """Get a registered validator by name.

    :param name: The name of the validator to retrieve
    :return: The validator callable, or None if not found
    """
    return _registry.get(name)


def has_validator(name: str) -> bool:
    """Check if a validator is registered.

    :param name: The name of the validator to check
    :return: True if the validator is registered, False otherwise
    """
    return _registry.has(name)


def clear_validators() -> None:
    """Remove all registered validators."""
    _registry.clear()
