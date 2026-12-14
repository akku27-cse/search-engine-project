from typing import Protocol


class CacheBackend(Protocol):
    def execute(self, command: str, *args):
        """Run a single Redis command and return its decoded reply."""
        ...
