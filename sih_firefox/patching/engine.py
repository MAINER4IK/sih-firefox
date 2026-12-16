"""Patch execution engine.

The engine is deliberately small: run the selected patches in order, turn a
missing required target into a build error, and return the outcomes for the
report.  It never swallows exceptions: an unexpected failure aborts the build.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from ..errors import PatchError, PatchTargetError
from ..log import BuildLogger
from ..version import ExtensionVersion
from .base import Patch, PatchContext, PatchOutcome
from .registry import PatchRegistry


@dataclass
class PatchRun:
    outcomes: list[PatchOutcome]
    errors: list[str]

    @property
    def matches(self) -> int:
        return sum(outcome.matches for outcome in self.outcomes)

    def outcome(self, patch_id: str) -> PatchOutcome | None:
        for outcome in self.outcomes:
            if outcome.patch_id == patch_id:
                return outcome
        return None


class PatchEngine:
    def __init__(self, registry: PatchRegistry, logger: BuildLogger) -> None:
        self.registry = registry
        self.logger = logger

    def run(self, context: PatchContext) -> PatchRun:
        patches: Sequence[Patch] = sorted(
            self.registry.select(context.version),
            key=lambda patch: patch.stage,
        )
        outcomes: list[PatchOutcome] = []
        errors: list[str] = []
        for patch in patches:
            try:
                outcome = patch.apply(context)
            except PatchTargetError as error:
                errors.append(str(error))
                self.logger.error(str(error))
                continue
            except PatchError as error:
                errors.append(str(error))
                self.logger.error(str(error))
                continue
            outcomes.append(outcome)
            required = self.registry.required_in(patch, context.version)
            if required and outcome.matches == 0:
                message = (
                    f'patch {patch.id} ({patch.description}) matched nothing; '
                    'the source bundle changed and the port would be incomplete'
                )
                errors.append(message)
                self.logger.error(message)
            else:
                self.logger.debug(
                    f'[patch] {patch.id}: {outcome.matches} match(es), '
                    f'{len(outcome.changed_files)} file(s)')
        return PatchRun(outcomes=outcomes, errors=errors)
