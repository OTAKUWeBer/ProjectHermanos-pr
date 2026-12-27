from __future__ import annotations

import json
import struct
from pathlib import Path

ASSET_DIR = Path(__file__).resolve().parent.parent / "assets"
SCHEMA: dict[str, dict[str, list]] = json.loads((ASSET_DIR / "lobby-schema.json").read_text(encoding="utf-8"))
_BY_TAG: dict[str, dict[int, tuple[str, str]]] = {
    name: {int(tag): (field, kind) for field, (tag, kind) in fields.items()} for name, fields in SCHEMA.items()
}
_INTEGERS = ("uint", "int", "bool")
_U64 = 0xFFFFFFFFFFFFFFFF


def varint(value: int) -> bytes:
    value &= _U64
    out = bytearray()
    while value > 0x7F:
        out.append((value & 0x7F) | 0x80)
        value >>= 7
    out.append(value)
    return bytes(out)


def _length_delimited(tag: int, body: bytes) -> bytes:
    return varint((tag << 3) | 2) + varint(len(body)) + body


def _encode_value(tag: int, kind: str, value: object) -> bytes:
    if kind in _INTEGERS:
        return varint(tag << 3) + varint(int(value))
    if kind == "string":
        return _length_delimited(tag, str(value).encode("utf-8"))
    if kind == "bytes":
        return _length_delimited(tag, bytes(value))
    if kind == "float":
        return varint((tag << 3) | 5) + struct.pack("<f", float(value))
    if kind == "double":
        return varint((tag << 3) | 1) + struct.pack("<d", float(value))
    return _length_delimited(tag, value if isinstance(value, bytes) else encode(kind, value))


def encode(name: str, values: dict[str, object]) -> bytes:
    fields = SCHEMA[name]
    unknown = values.keys() - fields.keys()
    if unknown:
        raise KeyError(f"{name} has no field {sorted(unknown)}")
    chunks = []
    for field, (tag, kind) in fields.items():
        value = values.get(field)
        if value is None:
            continue
        if kind.startswith("*"):
            chunks.extend(_encode_value(tag, kind[1:], item) for item in value)
        elif value or kind not in (*_INTEGERS, "string", "bytes", "float", "double"):
            chunks.append(_encode_value(tag, kind, value))
    return b"".join(chunks)


def _read_varint(data: bytes, offset: int) -> tuple[int, int]:
    value = shift = 0
    while True:
        if offset >= len(data) or shift > 63:
            raise ValueError("bad varint")
        byte = data[offset]
        offset += 1
        value |= (byte & 0x7F) << shift
        if byte < 0x80:
            return value & _U64, offset
        shift += 7


def _blank(kind: str) -> object:
    if kind.startswith("*"):
        return []
    return {"string": "", "bytes": b"", "float": 0.0, "double": 0.0, "bool": False, "uint": 0, "int": 0}.get(kind)


def _signed(value: int) -> int:
    return value - (1 << 64) if value >> 63 else value


def _convert(kind: str, value: object) -> object:
    if kind == "bool":
        return bool(value)
    if kind == "int":
        return _signed(int(value))
    return value


def _decode_chunk(kind: str, chunk: bytes) -> list[object]:
    if kind == "string":
        return [chunk.decode("utf-8", "replace")]
    if kind == "bytes":
        return [chunk]
    if kind in _INTEGERS:
        items, offset = [], 0
        while offset < len(chunk):
            value, offset = _read_varint(chunk, offset)
            items.append(_convert(kind, value))
        return items
    if kind in SCHEMA:
        return [decode(kind, chunk)]
    raise ValueError(f"unexpected bytes for {kind}")


def decode(name: str, data: bytes) -> dict[str, object]:
    by_tag = _BY_TAG[name]
    out = {field: _blank(kind) for field, (_, kind) in SCHEMA[name].items()}
    offset = 0
    while offset < len(data):
        key, offset = _read_varint(data, offset)
        wire = key & 7
        if wire == 0:
            raw, offset = _read_varint(data, offset)
        elif wire in (1, 5):
            size = 8 if wire == 1 else 4
            if offset + size > len(data):
                raise ValueError("truncated field")
            raw = struct.unpack("<d" if wire == 1 else "<f", data[offset:offset + size])[0]
            offset += size
        elif wire == 2:
            size, offset = _read_varint(data, offset)
            if offset + size > len(data):
                raise ValueError("truncated field")
            raw = data[offset:offset + size]
            offset += size
        else:
            raise ValueError(f"unsupported wire type {wire}")
        entry = by_tag.get(key >> 3)
        if entry is None:
            continue
        field, kind = entry
        base = kind.lstrip("*")
        items = _decode_chunk(base, raw) if wire == 2 else [_convert(base, raw)]
        if kind.startswith("*"):
            out[field].extend(items)
        elif items:
            out[field] = items[-1]
    return out
