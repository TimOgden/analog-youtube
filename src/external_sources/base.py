from typing import Protocol


class ExternalSource(Protocol):
    def authenticate(self) -> None:
        ...

    def is_authenticated(self) -> bool:
        ...

