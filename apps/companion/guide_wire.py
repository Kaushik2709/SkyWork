"""Version 1 of the one-shot guide worker protocol. No input authority."""
import json
import re
import struct

from guide import Point

LIMIT = 65536


def pack(fields):
    payload = json.dumps(fields, allow_nan=False, ensure_ascii=False, separators=(",", ":")).encode()
    if len(payload) > LIMIT:
        raise ValueError("Oversized message")
    return struct.pack(">I", len(payload)) + payload


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate property")
    return fields


def read(stream):
    prefix = stream.read(4)
    if len(prefix) != 4:
        raise ValueError("Missing header")
    length, = struct.unpack(">I", prefix)
    if not 1 <= length <= LIMIT:
        raise ValueError("Invalid length")
    data = stream.read(length)
    if len(data) != length:
        raise ValueError("Short read")
    fields = json.loads(data.decode("utf-8"), object_pairs_hook=unique_fields)
    if not isinstance(fields, dict) or type(fields.get("version")) is not int or fields["version"] != 1:
        raise ValueError("Invalid version")
    if not isinstance(fields.get("session"), str) or not re.fullmatch("[0-9a-f]{32}", fields["session"]):
        raise ValueError("Invalid session")
    for name in ("generation", "revision", "request"):
        if type(fields.get(name)) is not int or not 1 <= fields[name] < 2**63:
            raise ValueError("Invalid identifier")
    return fields


def identity(fields):
    return {key: fields[key] for key in ("version", "session", "generation", "revision", "request")}


def valid_answer(value):
    return (isinstance(value, str) and 1 <= len(value) <= 600 and value.isprintable()
            and bool(value.strip()))


def response(stream, ticket, allowed_engines, *, explain=False):
    fields = read(stream)
    if identity(fields) != ticket or stream.read(1):
        raise ValueError("Unrelated or trailing reply")
    keys = set(fields) - set(ticket)
    if fields.get("kind") == "error" and keys == {"kind", "error"}:
        message = fields["error"]
        if isinstance(message, str) and 1 <= len(message) <= 100 and message.isprintable():
            return {"error": message}
    if explain and fields.get("kind") == "answer" and keys == {"kind", "answer", "engine"}:
        if valid_answer(fields["answer"]) and fields["engine"] in allowed_engines:
            return {"answer": fields["answer"], "engine": fields["engine"]}
    if not explain and fields.get("kind") == "point" and keys == {"kind", "points", "engine"}:
        points = fields["points"]
        if (isinstance(points, list) and len(points) == 1 and isinstance(points[0], list)
                and len(points[0]) == 2 and fields["engine"] in allowed_engines):
            point = Point(*points[0])
            return {"x": point.x, "y": point.y, "engine": fields["engine"]}
    raise ValueError("Invalid guide reply")
