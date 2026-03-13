from typing import Any, Union


class Literal:
    def __init__(
        self,
        value: Any,
        description: Union[str, None] = None,
        title: Union[str, None] = None,
    ) -> None:
        self._schema: Any = value
        self._description: Union[str, None] = description
        self._title: Union[str, None] = title

    def __str__(self) -> str:
        return str(self._schema)

    def __repr__(self) -> str:
        return f'Literal("{self._schema}", description="{self._description or ""}")'

    @property
    def description(self) -> Union[str, None]:
        return self._description

    @property
    def title(self) -> Union[str, None]:
        return self._title

    @property
    def schema(self) -> Any:
        return self._schema
