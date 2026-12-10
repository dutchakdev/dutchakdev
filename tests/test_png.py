import struct

import pytest

np = pytest.importorskip("numpy")
from readmegen.png import encode_png  # noqa: E402


def test_png_roundtrip_header():
    data = encode_png(np.zeros((2, 3, 3), np.uint8))
    assert data.startswith(b"\x89PNG\r\n\x1a\n")
    i = data.index(b"IHDR")
    w, h = struct.unpack(">II", data[i + 4:i + 12])
    assert (w, h) == (3, 2)
