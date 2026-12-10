import xml.etree.ElementTree as ET  # trusted input: our own generated SVG

from readmegen.svg import band_svg, spectrum_svg


def test_band_svg_is_valid_and_self_contained():
    out = band_svg("SUB", "20-60 Hz", "who", [[0.5] * 32] * 24, 60 / 172)
    ET.fromstring(out)
    assert "<script" not in out
    assert 'href="http' not in out
    assert "prefers-reduced-motion" in out
    assert "animation-duration:2.7907s" in out


def test_spectrum_svg_loop_math():
    out = spectrum_svg(b"\x89PNG", cols=1152, loop_cols=768, bpm=172, title="Both of Us", status="UNRELEASED")
    ET.fromstring(out)
    assert "11.1628s" in out
    assert "UNRELEASED" in out and "Both of Us" in out
    assert 'href="data:image/png;base64,' in out
    assert "prefers-reduced-motion" in out


def test_spectrum_svg_out_now_status():
    out = spectrum_svg(b"\x89PNG", cols=1152, loop_cols=768, bpm=172, title="Both of Us", status="OUT NOW")
    assert "OUT NOW" in out and "UNRELEASED" not in out
