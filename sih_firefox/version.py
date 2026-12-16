"""Extension version model.

Chrome manifests use two to four numeric components (``2.15.0``,
``2.14.10.0``).  Comparing them as strings is wrong (``2.9.10`` < ``2.9.9``),
so every comparison goes through this value object.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import total_ordering
from typing import Iterator

from .errors import VersionError

_VERSION_RE = re.compile(r'^\s*v?(\d+(?:\.\d+){0,3})\s*$')


@total_ordering
@dataclass(frozen=True)
class ExtensionVersion:
    """Immutable, comparable version of a browser extension."""

    parts: tuple[int, ...]

    @classmethod
    def parse(cls, value: str | int | 'ExtensionVersion') -> 'ExtensionVersion':
        if isinstance(value, ExtensionVersion):
            return value
        if isinstance(value, int):
            if value < 0:
                raise VersionError(f'negative version: {value}')
            return cls((value,))
        match = _VERSION_RE.match(str(value))
        if not match:
            raise VersionError(f'not a version: {value!r}')
        return cls(tuple(int(part) for part in match.group(1).split('.')))

    def _key(self) -> tuple[int, ...]:
        # Compare 2.15 and 2.15.0 as equal.
        parts = list(self.parts)
        while len(parts) > 1 and parts[-1] == 0:
            parts.pop()
        return tuple(parts)

    def __str__(self) -> str:
        return '.'.join(str(part) for part in self.parts)

    def __repr__(self) -> str:
        return f'ExtensionVersion({str(self)!r})'

    def __iter__(self) -> Iterator[int]:
        return iter(self.parts)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, ExtensionVersion):
            return NotImplemented
        return self._key() == other._key()

    def __lt__(self, other: 'ExtensionVersion') -> bool:
        if not isinstance(other, ExtensionVersion):
            return NotImplemented
        left, right = self._key(), other._key()
        length = max(len(left), len(right))
        return left + (0,) * (length - len(left)) < right + (0,) * (length - len(right))

    def __hash__(self) -> int:
        return hash(self._key())

    @property
    def major_minor(self) -> str:
        return '.'.join(str(part) for part in self.parts[:2])

    def at_least(self, other: str | 'ExtensionVersion') -> bool:
        return self >= ExtensionVersion.parse(other)

    def below(self, other: str | 'ExtensionVersion') -> bool:
        return self < ExtensionVersion.parse(other)

    def between(self, lower: str, upper: str) -> bool:
        return ExtensionVersion.parse(lower) <= self < ExtensionVersion.parse(upper)
