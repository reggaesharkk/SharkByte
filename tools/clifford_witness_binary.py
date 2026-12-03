"""Bounded canonical SCW3 transport for offline Clifford witness certificates.

Decode checks framing, canonicality, and the certificate's structural validator
and digest. Numerical verification against an external request is separate.

SCW3 magic is followed by one typed map. Tags 0–127 are inline unsigned
values; 128 holds a larger unsigned integer in minimal little-endian bytes;
129 is -1; 130 is ASCII text; 131 is a list; 132 is a map. Lengths and counts
are minimal unsigned LEB128. Map keys have untagged length-prefixed ASCII
bodies in strictly ascending order. No trailing bytes are accepted.
"""

MAGIC = b"SCW3"
SCHEMA = "sharkbyte-offline-clifford-witness-certificate/v3"
MAX_CERTIFICATE_BYTES = 2 * 1024 * 1024
MAX_DEPTH = 16
MAX_NODES = 262144
MAX_LIST_ITEMS = 4096
MAX_MAP_ITEMS = 64
MAX_TEXT_BYTES = 256
MAX_INT_BITS = 1000

_UINT, _MINUS_ONE, _TEXT, _LIST, _MAP = range(128, 133)
_FIELDS = {
    "schema", "request", "state", "amplitudes", "probabilities", "hadamards",
    "amplitude_witnesses", "projections", "probability_witnesses", "record_sha256",
}


def _validate(cert):
    from .clifford_witness_v3 import validate_certificate
    validate_certificate(cert)


def _envelope(cert):
    if type(cert) is not dict or cert.keys() != _FIELDS:
        raise ValueError("invalid SCW3 certificate envelope")
    if type(cert["schema"]) is not str or cert["schema"] != SCHEMA:
        raise ValueError("invalid SCW3 certificate schema")


class _Budget:
    def __init__(self):
        self.left = MAX_NODES

    def take(self, depth):
        self.left -= 1
        if depth > MAX_DEPTH or self.left < 0:
            raise ValueError("SCW3 structural budget exceeded")


class _Writer(_Budget):
    def __init__(self):
        super().__init__()
        self.data = bytearray(MAGIC)

    def append(self, value):
        if len(self.data) == MAX_CERTIFICATE_BYTES:
            raise ValueError("SCW3 certificate byte limit exceeded")
        self.data.append(value)

    def extend(self, value):
        if len(self.data) + len(value) > MAX_CERTIFICATE_BYTES:
            raise ValueError("SCW3 certificate byte limit exceeded")
        self.data.extend(value)

    def count(self, value):
        while value >= 128:
            self.append((value & 127) | 128)
            value >>= 7
        self.append(value)

    def text(self, value):
        if type(value) is not str or len(value) > MAX_TEXT_BYTES:
            raise ValueError("invalid SCW3 text width or type")
        try:
            body = value.encode("ascii")
        except UnicodeError as exc:
            raise ValueError("SCW3 text must be ASCII") from exc
        self.count(len(body))
        self.extend(body)

    def value(self, value, depth=0):
        self.take(depth)
        typ = type(value)
        if typ is int:
            if 0 <= value < 128:
                self.append(value)
            elif value == -1:
                self.append(_MINUS_ONE)
            elif value >= 128 and value.bit_length() <= MAX_INT_BITS:
                self.append(_UINT)
                width = (value.bit_length() + 7) // 8
                self.count(width)
                self.extend(value.to_bytes(width, "little"))
            else:
                raise ValueError("invalid SCW3 integer")
        elif typ is str:
            self.append(_TEXT)
            self.text(value)
        elif typ is list:
            if len(value) > MAX_LIST_ITEMS or len(value) > self.left:
                raise ValueError("invalid SCW3 list count")
            self.append(_LIST)
            self.count(len(value))
            for child in value:
                self.value(child, depth + 1)
        elif typ is dict:
            if len(value) > MAX_MAP_ITEMS or len(value) > self.left:
                raise ValueError("invalid SCW3 map count")
            if any(type(key) is not str or len(key) > MAX_TEXT_BYTES for key in value):
                raise ValueError("invalid SCW3 map key")
            self.append(_MAP)
            self.count(len(value))
            for key in sorted(value):
                self.text(key)
                self.value(value[key], depth + 1)
        else:
            raise ValueError("unsupported SCW3 value type")


class _Reader(_Budget):
    def __init__(self, blob):
        super().__init__()
        if type(blob) is not bytes or len(blob) > MAX_CERTIFICATE_BYTES:
            raise ValueError("SCW3 input must be bounded immutable bytes")
        self.raw = memoryview(blob)
        self.pos = 0

    def read(self, size):
        end = self.pos + size
        if end > len(self.raw):
            raise ValueError("truncated SCW3 certificate")
        result = self.raw[self.pos:end]
        self.pos = end
        return result

    def u8(self):
        return self.read(1)[0]

    def count(self, max_count):
        first = self.u8()
        if first < 128:
            result = first
        else:
            second = self.u8()
            # Every configured length is at most 4096, so three bytes can
            # never be canonical. A zero upper chunk is overlong encoding.
            if not 0 < second < 128:
                raise ValueError("noncanonical SCW3 length")
            result = (first & 127) | (second << 7)
        if result > max_count:
            raise ValueError("SCW3 declared length exceeds bound")
        return result

    def text(self):
        width = self.count(MAX_TEXT_BYTES)
        try:
            return self.read(width).tobytes().decode("ascii")
        except UnicodeError as exc:
            raise ValueError("SCW3 text must be ASCII") from exc

    def value(self, depth=0):
        self.take(depth)
        tag = self.u8()
        if tag < 128:
            return tag
        if tag == _UINT:
            width = self.count((MAX_INT_BITS + 7) // 8)
            raw = self.read(width)
            if not raw or not raw[-1]:
                raise ValueError("nonminimal SCW3 integer")
            value = int.from_bytes(raw, "little")
            if value < 128 or value.bit_length() > MAX_INT_BITS:
                raise ValueError("noncanonical or out-of-range SCW3 integer")
            return value
        if tag == _MINUS_ONE:
            return -1
        if tag == _TEXT:
            return self.text()
        if tag == _LIST:
            count = self.count(min(MAX_LIST_ITEMS, self.left))
            return [self.value(depth + 1) for _ in range(count)]
        if tag == _MAP:
            count = self.count(min(MAX_MAP_ITEMS, self.left))
            result = {}
            last_key = None
            for _ in range(count):
                key = self.text()
                if last_key is not None and key <= last_key:
                    raise ValueError("SCW3 map keys must be strictly sorted")
                result[key] = self.value(depth + 1)
                last_key = key
            return result
        raise ValueError("unknown SCW3 tag")


def encode(cert):
    """Emit canonical bounded bytes; does not independently replay any claim."""
    _envelope(cert)
    writer = _Writer()
    writer.value(cert)
    _validate(cert)
    return bytes(writer.data)


def decode(blob):
    """Decode a canonical sealed certificate, not a numerical verdict."""
    reader = _Reader(blob)
    if reader.read(len(MAGIC)) != MAGIC:
        raise ValueError("wrong SCW3 magic")
    value = reader.value()
    if reader.pos != len(blob):
        raise ValueError("trailing SCW3 bytes")
    _envelope(value)
    _validate(value)
    return value
