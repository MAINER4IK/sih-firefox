"""CRX container parsing and safe ZIP extraction.

A CRX file is:

* CRX2: ``Cr24`` + version ``2`` (uint32 LE) + public-key length + signature
  length + key + signature + ZIP;
* CRX3: ``Cr24`` + version ``3`` (uint32 LE) + header length + protobuf header
  + ZIP.

Only the ZIP is used to build the port, but the header carries the signing key,
which gives us the Chrome extension id without trusting the file name.  Nothing
here executes or trusts package content beyond the ZIP structure itself.
"""

from __future__ import annotations

import hashlib
import json
import stat
import struct
import zipfile
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Any, Iterator, Mapping

from ..errors import CrxError
from ..version import ExtensionVersion

MAGIC = b'Cr24'
SUPPORTED_VERSIONS = (2, 3)
_MAX_HEADER = 4 * 1024 * 1024
_ZIP_MAGIC = (b'PK\x03\x04', b'PK\x05\x06')


@dataclass(frozen=True)
class CrxHeader:
    version: int
    header_length: int
    payload_offset: int
    public_key: bytes | None
    signatures: tuple[bytes, ...]
    crx_id: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            'version': self.version,
            'header_length': self.header_length,
            'payload_offset': self.payload_offset,
            'has_public_key': self.public_key is not None,
            'signature_count': len(self.signatures),
            'extension_id': self.crx_id,
        }


def parse_crx(data: bytes) -> CrxHeader:
    """Read the CRX header and validate that the payload is a ZIP."""
    if len(data) < 12:
        raise CrxError('file is too small to be a CRX package')
    if data[:4] != MAGIC:
        raise CrxError('missing CR24 magic: this is not a CRX file')
    version = struct.unpack_from('<I', data, 4)[0]
    if version not in SUPPORTED_VERSIONS:
        raise CrxError(f'unsupported CRX version: {version}')

    if version == 2:
        key_length, signature_length = struct.unpack_from('<II', data, 8)
        if key_length > _MAX_HEADER or signature_length > _MAX_HEADER:
            raise CrxError('CRX2 header is implausibly large')
        offset = 16 + key_length + signature_length
        if offset > len(data):
            raise CrxError('CRX2 header is truncated')
        public_key = data[16:16 + key_length]
        signature = data[16 + key_length:offset]
        header = CrxHeader(
            version=2,
            header_length=offset - 12,
            payload_offset=offset,
            public_key=public_key or None,
            signatures=(signature,) if signature else (),
            crx_id=extension_id_from_key(public_key) if public_key else None,
        )
    else:
        header_length = struct.unpack_from('<I', data, 8)[0]
        if header_length > _MAX_HEADER:
            raise CrxError('CRX3 header is implausibly large')
        offset = 12 + header_length
        if offset > len(data):
            raise CrxError('CRX3 header is truncated')
        header_data = data[12:offset]
        key, signature, crx_id = _parse_crx3_header(header_data)
        header = CrxHeader(
            version=3,
            header_length=header_length,
            payload_offset=offset,
            public_key=key,
            signatures=(signature,) if signature else (),
            crx_id=crx_id,
        )

    if data[header.payload_offset:header.payload_offset + 4] not in _ZIP_MAGIC:
        raise CrxError('CRX payload is not a ZIP archive')
    return header


def _read_varint(data: bytes, offset: int) -> tuple[int, int]:
    result = 0
    shift = 0
    while True:
        if offset >= len(data):
            raise CrxError('truncated varint in the CRX3 header')
        byte = data[offset]
        offset += 1
        result |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return result, offset
        shift += 7
        if shift > 63:
            raise CrxError('varint in the CRX3 header is too long')


def _iter_fields(data: bytes) -> Iterator[tuple[int, int, Any]]:
    offset = 0
    while offset < len(data):
        key, offset = _read_varint(data, offset)
        field, wire = key >> 3, key & 0x07
        if field == 0:
            raise CrxError('invalid protobuf field number in the CRX3 header')
        if wire == 0:
            value, offset = _read_varint(data, offset)
        elif wire == 1:
            value = data[offset:offset + 8]
            offset += 8
        elif wire == 2:
            length, offset = _read_varint(data, offset)
            value = data[offset:offset + length]
            if len(value) != length:
                raise CrxError('truncated length-delimited field in the CRX3 header')
            offset += length
        elif wire == 5:
            value = data[offset:offset + 4]
            offset += 4
        else:
            raise CrxError(f'unsupported protobuf wire type {wire} in the CRX3 header')
        if offset > len(data):
            raise CrxError('truncated field in the CRX3 header')
        yield field, wire, value


def _parse_crx3_header(header: bytes) -> tuple[bytes | None, bytes | None, str | None]:
    public_key: bytes | None = None
    signature: bytes | None = None
    crx_id: str | None = None
    for field, _wire, value in _iter_fields(header):
        if field in (2, 3) and isinstance(value, bytes):  # AsymmetricKeyProof
            proof_key, proof_signature = _parse_proof(value)
            if public_key is None and proof_key:
                public_key, signature = proof_key, proof_signature
        elif field == 10000 and isinstance(value, bytes):  # CrxSignedHeader
            for inner, _inner_wire, inner_value in _iter_fields(value):
                if inner == 1 and isinstance(inner_value, bytes) and len(inner_value) == 16:
                    crx_id = _id_from_bytes(inner_value)
    derived = extension_id_from_key(public_key) if public_key else None
    return public_key, signature, crx_id or derived


def _parse_proof(data: bytes) -> tuple[bytes | None, bytes | None]:
    key: bytes | None = None
    signature: bytes | None = None
    for field, _wire, value in _iter_fields(data):
        if field == 1 and isinstance(value, bytes):
            key = value
        elif field == 2 and isinstance(value, bytes):
            signature = value
    return key, signature


def extension_id_from_key(public_key: bytes) -> str:
    """Chrome extension id: first 16 bytes of SHA-256(key), nibbles as a-p."""
    digest = hashlib.sha256(public_key).digest()[:16]
    return _id_from_bytes(digest)


def _id_from_bytes(raw: bytes) -> str:
    result = []
    for byte in raw:
        for nibble in (byte >> 4, byte & 0x0F):
            result.append(chr(ord('a') + nibble))
    return ''.join(result)


def _is_symlink(info: zipfile.ZipInfo) -> bool:
    mode = info.external_attr >> 16
    return bool(mode) and stat.S_ISLNK(mode)


class CrxArchive:
    """A validated CRX file held in memory."""

    def __init__(self, data: bytes, origin: str = '') -> None:
        if not data:
            raise CrxError('empty CRX payload')
        self._data = data
        self.origin = origin
        self.header = parse_crx(data)
        self.sha256 = hashlib.sha256(data).hexdigest()
        self.size = len(data)

    @classmethod
    def from_path(cls, path: str | Path) -> 'CrxArchive':
        path = Path(path)
        try:
            return cls(path.read_bytes(), origin=str(path))
        except OSError as error:
            raise CrxError(f'cannot read CRX file {path}: {error}') from error

    @property
    def payload(self) -> memoryview:
        return memoryview(self._data)[self.header.payload_offset:]

    @property
    def raw(self) -> bytes:
        """The complete CRX bytes (immutable, no copy)."""
        return self._data

    @property
    def extension_id(self) -> str | None:
        return self.header.crx_id

    def open_zip(self) -> zipfile.ZipFile:
        try:
            return zipfile.ZipFile(BytesIO(self.payload))
        except zipfile.BadZipFile as error:
            raise CrxError(f'CRX payload is not a valid ZIP: {error}') from error

    def verify(self) -> None:
        """Check the ZIP central directory and every file's CRC."""
        try:
            with self.open_zip() as archive:
                bad = archive.testzip()
                if bad is not None:
                    raise CrxError(f'corrupt ZIP member in CRX payload: {bad}')
                if 'manifest.json' not in archive.namelist():
                    raise CrxError('CRX payload has no manifest.json at its root')
        except zipfile.BadZipFile as error:
            raise CrxError(f'CRX payload is not a valid ZIP: {error}') from error

    def manifest(self) -> Mapping[str, Any]:
        with self.open_zip() as archive:
            try:
                raw = archive.read('manifest.json')
            except KeyError as error:
                raise CrxError('CRX payload has no manifest.json') from error
        try:
            manifest = json.loads(raw.decode('utf-8-sig'))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise CrxError(f'manifest.json is not valid JSON: {error}') from error
        if not isinstance(manifest, dict):
            raise CrxError('manifest.json is not a JSON object')
        return manifest

    @property
    def version(self) -> ExtensionVersion:
        raw = self.manifest().get('version')
        if not raw:
            raise CrxError('manifest.json has no version')
        return ExtensionVersion.parse(raw)

    @property
    def name(self) -> str:
        return str(self.manifest().get('name', ''))

    def extract(self, destination: str | Path) -> int:
        """Extract the payload into ``destination`` after validating every name.

        Directory traversal, absolute paths, drive letters and symlinks are
        rejected: a malicious package must not be able to write outside the
        target directory.
        """
        target = Path(destination)
        target.mkdir(parents=True, exist_ok=True)
        count = 0
        with self.open_zip() as archive:
            for info in archive.infolist():
                if _is_symlink(info):
                    raise CrxError(f'symlink in CRX payload: {info.filename!r}')
                relative = self._safe_name(info.filename)
                if relative is None:
                    continue
                path = target / relative
                if info.is_dir():
                    path.mkdir(parents=True, exist_ok=True)
                    continue
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(archive.read(info))
                count += 1
        return count

    @staticmethod
    def _safe_name(name: str) -> Path | None:
        normalized = name.replace('\\', '/')
        if not normalized or normalized.endswith('/'):
            return None
        parts = normalized.split('/')
        if parts[0] in ('', '.', '..') or any(part in ('..', '.', '') for part in parts):
            raise CrxError(f'unsafe ZIP member name: {name!r}')
        if Path(normalized).is_absolute() or ':' in parts[0]:
            raise CrxError(f'absolute ZIP member name: {name!r}')
        return Path(*parts)

    def __repr__(self) -> str:
        return (f'<CrxArchive v{self.header.version} id={self.header.crx_id} '
                f'{self.size} bytes {self.sha256[:12]}>')
