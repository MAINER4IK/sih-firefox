"""Version catalog: what was downloaded, analysed and ported.

The catalog is the project's memory of every requested SIH version.  It records
what actually happened - including "unavailable" and "failed" - so the README
can make claims that are backed by data instead of by hope.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from ..constants import CHROME_EXTENSION_ID

SCHEMA_VERSION = 1

STATUS_PENDING = 'pending'
STATUS_UNAVAILABLE = 'unavailable'
STATUS_DOWNLOADED = 'downloaded'
STATUS_PORTED = 'ported'
STATUS_FAILED = 'failed'

# Requested by the project brief, newest first.  2.15.2 is already in
# ``chrome-src/`` and is the byte-for-byte regression baseline.
KNOWN_VERSIONS: tuple[str, ...] = (
    '2.15.2',
    '2.15.1',
    '2.15.0',
    '2.14.10',
    '2.11.10',
    '2.11.9',
    '2.10.6',
    '2.10.2',
    '2.10.0',
    '2.9.23',
    '2.9.22',
    '2.9.21',
    '2.9.20',
    '2.9.19',
    '2.9.18',
    '2.9.17',
    '2.9.16',
    '2.9.14',
)


@dataclass
class VersionRecord:
    """One row of the catalog."""

    version: str
    status: str = STATUS_PENDING
    extension_id: str = CHROME_EXTENSION_ID
    sha256: str | None = None
    size: int | None = None
    source: str | None = None
    url: str | None = None
    downloaded_at: str | None = None
    crx_path: str | None = None
    source_dir: str | None = None
    output_dir: str | None = None
    analysis: dict[str, Any] | None = None
    build: dict[str, Any] | None = None
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {'version': self.version, 'status': self.status}
        for name in ('extension_id', 'sha256', 'size', 'source', 'url',
                     'downloaded_at', 'crx_path', 'source_dir', 'output_dir',
                     'analysis', 'build'):
            value = getattr(self, name)
            if value not in (None, ''):
                data[name] = value
        if self.notes:
            data['notes'] = list(self.notes)
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> 'VersionRecord':
        return cls(
            version=str(data['version']),
            status=str(data.get('status', STATUS_PENDING)),
            extension_id=str(data.get('extension_id', CHROME_EXTENSION_ID)),
            sha256=data.get('sha256'),
            size=data.get('size'),
            source=data.get('source'),
            url=data.get('url'),
            downloaded_at=data.get('downloaded_at'),
            crx_path=data.get('crx_path'),
            source_dir=data.get('source_dir'),
            output_dir=data.get('output_dir'),
            analysis=data.get('analysis'),
            build=data.get('build'),
            notes=list(data.get('notes', [])),
        )

    def add_note(self, note: str) -> None:
        if note and note not in self.notes:
            self.notes.append(note)


class HistoryCatalog:
    """Reads and writes ``versions/history.json``."""

    def __init__(self, path: str | Path, extension_id: str = CHROME_EXTENSION_ID) -> None:
        self.path = Path(path)
        self.extension_id = extension_id

    def load(self) -> list[VersionRecord]:
        if not self.path.is_file():
            return []
        try:
            data = json.loads(self.path.read_text(encoding='utf-8'))
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError(f'cannot read version catalog {self.path}: {error}') from error
        return [VersionRecord.from_dict(item) for item in data.get('versions', [])]

    def save(self, records: Iterable[VersionRecord]) -> None:
        ordered = sorted(
            records,
            key=lambda record: _version_key(record.version),
            reverse=True,
        )
        document = {
            'schema': SCHEMA_VERSION,
            'extension': {
                'id': self.extension_id,
                'name': 'Steam Inventory Helper',
                'chrome_web_store': (
                    f'https://chromewebstore.google.com/detail/{self.extension_id}'),
            },
            'versions': [record.to_dict() for record in ordered],
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(document, indent=2, ensure_ascii=False) + '\n'
        self.path.write_text(text, encoding='utf-8')

    def upsert(self, record: VersionRecord) -> list[VersionRecord]:
        records = [existing for existing in self.load()
                   if existing.version != record.version]
        records.append(record)
        self.save(records)
        return records

    def get(self, version: str) -> VersionRecord | None:
        for record in self.load():
            if record.version == version:
                return record
        return None


def _version_key(version: str) -> tuple[int, ...]:
    parts = version.split('.')
    key = []
    for part in parts:
        try:
            key.append(int(part))
        except ValueError:
            key.append(0)
    return tuple(key)


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()
