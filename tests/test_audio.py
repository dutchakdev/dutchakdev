import pytest

np = pytest.importorskip("numpy")
from readmegen.audio import align_downbeat, band_envelopes, estimate_bpm  # noqa: E402

pytestmark = pytest.mark.audio
SR = 22050


def click_track(bpm, seconds, offset=0.0, accent_every=4):
    """Short decaying noise bursts on every beat; every `accent_every`-th one is a loud low kick."""
    x = np.zeros(int(SR * seconds), np.float32)
    beat = 60 / bpm
    rng = np.random.default_rng(1)
    n = int((seconds - offset) / beat)
    t = np.arange(int(0.05 * SR)) / SR
    for k in range(n):
        i = int((offset + k * beat) * SR)
        if k % accent_every == 0:
            burst = np.sin(2 * np.pi * 55 * t) * np.exp(-t * 40)
        else:
            burst = 0.25 * rng.standard_normal(len(t)) * np.exp(-t * 120)
        x[i:i + len(t)] += burst[: len(x) - i]
    return x


def test_estimate_bpm_click_track():
    x = click_track(172, 20)
    assert abs(estimate_bpm(x, SR) - 172) <= 0.5


def test_align_downbeat_finds_kick():
    bpm = 172
    bar = 4 * 60 / bpm
    x = click_track(bpm, 20, offset=0.5)
    got = align_downbeat(x, SR, bpm, approx_start=4.0)
    n = round((got - 0.5) / bar)
    assert abs(got - (0.5 + n * bar)) <= 0.03


def test_band_envelopes_shape():
    x = click_track(172, 20)
    env = band_envelopes(x, SR, 172, 2.0)
    assert set(env) == {"sub", "mid", "high", "air"}
    for rows in env.values():
        assert len(rows) == 24 and all(len(r) == 32 for r in rows)
        assert all(0.06 <= v <= 1 for r in rows for v in r)
