"""A small experimental wire format with exact, testable byte accounting."""

from dataclasses import dataclass
from functools import lru_cache
import math
import struct

HEADER = struct.Struct("<4sHHqQII")
PREFIX = struct.Struct("<BBH")
WIDTH = struct.Struct("<H")
SCALAR64 = struct.Struct("<qd")


@lru_cache(maxsize=64)
def layouts(width):
    # Both payload lengths must fit the unsigned 16-bit record prefix.
    if type(width) is not int or not 1 <= width <= (65535 - 12) // 8:
        raise ValueError("Invalid channel count")
    return struct.Struct(f"<q{width}f"), struct.Struct(f"<q{2*width}fI")


def header_size(width):
    return HEADER.size + (0 if width == 6 else WIDTH.size)


def summary_capacity(budget, width):
    return (budget - header_size(width)) // (PREFIX.size + layouts(width)[1].size)


RAW, SUMMARY = layouts(6)
RAW_BYTES = PREFIX.size + RAW.size
SUMMARY_BYTES = PREFIX.size + SUMMARY.size


@dataclass(frozen=True)
class Sample:
    timestamp_us: int
    values: tuple[float, ...]
    binary64: bool = False

    def __post_init__(self):
        if type(self.timestamp_us) is not int or not 0 <= self.timestamp_us < 2**63:
            raise ValueError("Expected a nonnegative int64 timestamp")
        raw, _ = layouts(len(self.values))
        if not all(math.isfinite(value) for value in self.values):
            raise ValueError("Expected finite measurements")
        if self.binary64:
            if len(self.values) != 1:
                raise ValueError("Binary64 requires one channel")
            object.__setattr__(self, "values", (float(self.values[0]),))
            return
        # Use the same binary32 precision on both sides of retention decisions.
        try:
            encoded = raw.pack(self.timestamp_us, *self.values)
        except (OverflowError, struct.error) as error:
            raise ValueError("Measurements must fit binary32") from error
        object.__setattr__(self, "values", raw.unpack(encoded)[1:])


@dataclass(frozen=True)
class RawRecord:
    sample: Sample
    reason: int = 0

    def encode(self) -> bytes:
        if type(self.reason) is not int or not 0 <= self.reason <= 31:
            raise ValueError("Unknown raw-record reason flags")
        raw = SCALAR64 if self.sample.binary64 else layouts(len(self.sample.values))[0]
        return PREFIX.pack(1, self.reason, raw.size) + raw.pack(
            self.sample.timestamp_us, *self.sample.values
        )


@dataclass(frozen=True)
class SummaryRecord:
    start_us: int
    minimum: tuple[float, ...]
    maximum: tuple[float, ...]
    count: int

    def encode(self) -> bytes:
        if len(self.minimum) != len(self.maximum) or not 0 < self.count < 2**32:
            raise ValueError("Invalid summary dimensions or count")
        if any(
            not math.isfinite(low) or not math.isfinite(high) or low > high
            for low, high in zip(self.minimum, self.maximum)
        ):
            raise ValueError("Invalid summary bounds")
        _, summary = layouts(len(self.minimum))
        return PREFIX.pack(2, 0, summary.size) + summary.pack(
            self.start_us, *self.minimum, *self.maximum, self.count
        )


@dataclass(frozen=True)
class Packet:
    start_us: int
    duration_us: int
    budget_bytes: int
    records: tuple[RawRecord | SummaryRecord, ...]
    channels: int = 6
    binary64: bool = False

    def encode(self) -> bytes:
        if (
            not 0 <= self.start_us < 2**63
            or not 0 < self.duration_us < 2**63
            or self.start_us + self.duration_us >= 2**63
            or not HEADER.size <= self.budget_bytes < 2**32
        ):
            raise ValueError("Invalid packet configuration")
        layouts(self.channels)
        if self.binary64 and self.channels != 1:
            raise ValueError("Binary64 requires one channel")
        raw_timestamps = set()
        for record in self.records:
            if self.binary64 != (
                isinstance(record, RawRecord) and record.sample.binary64
            ):
                raise ValueError("Unexpected record precision")
            values = (
                record.sample.values
                if isinstance(record, RawRecord)
                else record.minimum
            )
            if len(values) != self.channels:
                raise ValueError("Record width differs from packet channel count")
            timestamp = (
                record.sample.timestamp_us
                if isinstance(record, RawRecord)
                else record.start_us
            )
            if not self.start_us <= timestamp < self.start_us + self.duration_us:
                raise ValueError("Record outside packet interval")
            if isinstance(record, RawRecord):
                if timestamp in raw_timestamps:
                    raise ValueError("Duplicate raw timestamp")
                raw_timestamps.add(timestamp)
        body = b"".join(record.encode() for record in self.records)
        encoded = (
            HEADER.pack(
                b"TAER",
                3 if self.binary64 else (1 if self.channels == 6 else 2),
                header_size(self.channels),
                self.start_us,
                self.duration_us,
                self.budget_bytes,
                len(self.records),
            )
            + (b"" if self.channels == 6 else WIDTH.pack(self.channels))
            + body
        )
        if len(encoded) > self.budget_bytes:
            raise ValueError("Packet exceeds its byte budget")
        return encoded


HEADER_FORMATS = {
    (1, HEADER.size),
    (2, HEADER.size + WIDTH.size),
    (3, HEADER.size + WIDTH.size),
}


def decode_packet(encoded: bytes) -> Packet:
    if len(encoded) < HEADER.size:
        raise ValueError("Truncated packet header")
    magic, version, size, start, duration, budget, count = HEADER.unpack_from(encoded)
    if (
        magic != b"TAER"
        or (version, size) not in HEADER_FORMATS
        or not size <= len(encoded) <= budget
    ):
        raise ValueError("Invalid packet header")
    width = 6 if version == 1 else WIDTH.unpack_from(encoded, HEADER.size)[0]
    raw, summary = layouts(width)
    if version == 3:
        if width != 1:
            raise ValueError("Binary64 requires one channel")
        raw = SCALAR64
    offset, records = size, []
    for _ in range(count):
        if offset + PREFIX.size > len(encoded):
            raise ValueError("Truncated record prefix")
        kind, reason, length = PREFIX.unpack_from(encoded, offset)
        offset += PREFIX.size
        if offset + length > len(encoded):
            raise ValueError("Truncated record payload")
        payload = encoded[offset : offset + length]
        if kind == 1 and length == raw.size:
            fields = raw.unpack(payload)
            record = RawRecord(Sample(fields[0], fields[1:], version == 3), reason)
            timestamp = record.sample.timestamp_us
        elif kind == 2 and length == summary.size and reason == 0:
            fields = summary.unpack(payload)
            record = SummaryRecord(
                fields[0], fields[1 : 1 + width], fields[1 + width : -1], fields[-1]
            )
            timestamp = record.start_us
        else:
            raise ValueError("Unknown record type, size, or flags")
        if not start <= timestamp < start + duration:
            raise ValueError("Record outside packet interval")
        record.encode()  # Validate summary semantics as well as raw fields.
        records.append(record)
        offset += length
    packet = Packet(start, duration, budget, tuple(records), width, version == 3)
    if offset != len(encoded) or packet.encode() != encoded:
        raise ValueError("Trailing bytes or noncanonical encoding")
    return packet
