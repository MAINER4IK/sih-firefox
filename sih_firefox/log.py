"""Build logger.

The build used to print through module-level functions and collect errors in a
module-level list.  Both were hidden global state: two builds in one process
shared the error list.  ``BuildLogger`` is passed explicitly instead, so each
build owns its messages.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from typing import TextIO


@dataclass
class BuildLogger:
    """Collects build messages and errors, optionally echoing them."""

    stream: TextIO | None = None
    verbose: bool = False
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def _emit(self, message: str) -> None:
        if self.stream is None:
            return
        self.stream.write(message + '\n')
        self.stream.flush()

    def info(self, message: str) -> None:
        self._emit(message)

    def debug(self, message: str) -> None:
        if self.verbose:
            self._emit(message)

    def warn(self, message: str) -> None:
        self.warnings.append(message)
        self._emit('[warn] ' + message)

    def error(self, message: str) -> None:
        self.errors.append(message)
        self._emit('[error] ' + message)

    def exception(self, message: str, error: BaseException) -> None:
        self.error(f'{message}: {type(error).__name__}: {error}')

    @property
    def has_errors(self) -> bool:
        return bool(self.errors)

    def summary(self) -> str:
        if not self.errors:
            return 'build finished without errors'
        lines = [f'{len(self.errors)} build problem(s):']
        lines.extend('  - ' + message for message in self.errors)
        return '\n'.join(lines)


def stdout_logger(verbose: bool = False) -> BuildLogger:
    return BuildLogger(stream=sys.stdout, verbose=verbose)


def silent_logger() -> BuildLogger:
    return BuildLogger(stream=None)
