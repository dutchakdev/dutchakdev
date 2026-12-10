"""Local-only audio stage: WAV -> data/spectrum.png + data/bands.json.

Needs numpy (requirements-audio.txt). Never runs in CI; the WAV is never committed.

    python -m readmegen.audio "both of us_master.wav" --title "Both of Us" --bpm 172 --start 126.4
"""
import argparse
import json
import pathlib
import wave

import numpy as np

from .png import encode_png

BANDS = {"sub": (20, 60), "mid": (250, 4000), "high": (6000, 16000), "air": (16000, 20000)}
PALETTE = [(0, (11, 13, 16)), (.28, (48, 14, 22)), (.5, (160, 42, 12)), (.72, (255, 122, 26)), (1, (255, 232, 190))]
COLS_PER_BEAT = 24
ROWS = 150
LOW_SPLIT_HZ = 250          # below: FFT 8192 (finer bins), above: FFT 4096


def load_wav(path) -> tuple[np.ndarray, int]:
    """Mono float32 in [-1, 1]; 16- or 24-bit PCM."""
    with wave.open(str(path), "rb") as w:
        sr, ch, sw, n = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
        raw = w.readframes(n)
    if sw == 2:
        x = np.frombuffer(raw, "<i2").astype(np.float32) / 32768
    elif sw == 3:
        b = np.frombuffer(raw, np.uint8).reshape(-1, 3).astype(np.int32)
        v = b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16)
        x = np.where(v >= 1 << 23, v - (1 << 24), v).astype(np.float32) / (1 << 23)
    else:
        raise ValueError(f"unsupported sample width: {sw * 8} bit")
    return x.reshape(-1, ch).mean(1), sr


def _stft_cols(x: np.ndarray, centers: list[int], n_fft: int) -> np.ndarray:
    """Magnitude spectra (bins, len(centers)) of windows centered on `centers`."""
    win = np.hanning(n_fft).astype(np.float32)
    half = n_fft // 2
    xp = np.pad(x, (half, half))
    return np.stack([np.abs(np.fft.rfft(xp[c:c + n_fft] * win)) for c in centers], 1)


def estimate_bpm(x: np.ndarray, sr: int, lo: float = 150, hi: float = 185) -> float:
    """Spectral-flux onset envelope + autocorrelation over the beat and its multiples."""
    hop, n_fft = 512, 2048
    frames = (len(x) - n_fft) // hop
    win = np.hanning(n_fft).astype(np.float32)
    idx = np.arange(n_fft)[None, :] + hop * np.arange(frames)[:, None]
    mags = np.abs(np.fft.rfft(x[idx] * win, axis=1))
    flux = np.maximum(np.diff(mags, axis=0), 0).sum(1)
    flux = flux - flux.mean()
    ac = np.correlate(flux, flux, "full")[len(flux) - 1:]
    fps = sr / hop

    def score(bpm: float) -> float:
        lags = [int(round(k * 60 * fps / bpm)) for k in (1, 2, 4, 8)]
        return sum(ac[g] for g in lags if g < len(ac))

    return float(max(np.arange(lo, hi + 1e-9, 0.25), key=score))


def align_downbeat(x: np.ndarray, sr: int, bpm: float, approx_start: float) -> float:
    """Shift `approx_start` (within one bar) so the grid's bar starts land on the kicks."""
    beat = 60 / bpm
    bar = 4 * beat
    low = np.fft.rfftfreq(4096, 1 / sr) < 120

    def score(off: float) -> float:
        cs = [int((approx_start + off + k * beat) * sr) for k in range(32)]
        m = _stft_cols(x, cs, 4096)[low].sum(0)
        return float(m[::4].sum())

    offs = np.arange(0, bar, beat / 16)
    return float(approx_start + max(offs, key=score))


def loudest_section(x: np.ndarray, sr: int, bpm: float, bars: int = 8) -> float:
    """Start (s) of the loudest `bars`-bar window, 0.1 s resolution."""
    step = sr // 10
    rms = np.sqrt(np.convolve(x ** 2, np.ones(sr) / sr, "same")[::step])
    w = int(bars * 4 * 60 / bpm * 10)
    return float(np.argmax(np.convolve(rms, np.ones(w), "valid")) / 10)


def _band_rows(spec: np.ndarray, freqs: np.ndarray, edges: np.ndarray) -> np.ndarray:
    rows = []
    for a, b in zip(edges[:-1], edges[1:]):
        sel = (freqs >= a) & (freqs < b)
        if sel.any():
            rows.append(spec[sel].max(0))
        else:                                       # interpolate between neighbour bins
            mid = np.sqrt(a * b)
            j = int(np.clip(np.searchsorted(freqs, mid), 1, len(freqs) - 1))
            w = (mid - freqs[j - 1]) / (freqs[j] - freqs[j - 1])
            rows.append((1 - w) * spec[j - 1] + w * spec[j])
    return np.array(rows)


def spectrogram_rgb(x: np.ndarray, sr: int, bpm: float, start: float) -> np.ndarray:
    """(150, 12 bars * 4 * 24, 3) uint8: 8 bars from `start`, then its first 4 bars again."""
    beat = 60 / bpm
    hop = beat / COLS_PER_BEAT
    loop = 8 * 4 * COLS_PER_BEAT
    cols = 12 * 4 * COLS_PER_BEAT
    centers = [int((start + (i % loop) * hop) * sr) for i in range(cols)]
    edges = np.geomspace(30, 20000, ROWS + 1)
    split = int(np.searchsorted(edges, LOW_SPLIT_HZ))
    lo = _band_rows(_stft_cols(x, centers, 8192) * 0.5, np.fft.rfftfreq(8192, 1 / sr), edges[:split + 1])
    hi = _band_rows(_stft_cols(x, centers, 4096), np.fft.rfftfreq(4096, 1 / sr), edges[split:])
    db = 20 * np.log10(np.vstack([lo, hi]) + 1e-9)
    top = np.percentile(db, 99.7)
    v = (np.clip((db - (top - 62)) / 62, 0, 1) ** 1.9)[::-1]        # high frequencies on top
    xs = [p for p, _ in PALETTE]
    cs = np.array([c for _, c in PALETTE], float)
    return np.stack([np.interp(v, xs, cs[:, c]) for c in range(3)], -1).astype(np.uint8)


def band_envelopes(x: np.ndarray, sr: int, bpm: float, start: float) -> dict[str, list[list[float]]]:
    """Per band: 24 log-spaced sub-bands x 32 sixteenths (2 bars), p10..p99 normalized, floor 0.06."""
    beat = 60 / bpm
    centers = [int((start + (k + 0.5) * beat / 4) * sr) for k in range(32)]
    s4 = 20 * np.log10(_stft_cols(x, centers, 4096) + 1e-9)
    s8 = 20 * np.log10(_stft_cols(x, centers, 8192) + 1e-9)
    f4, f8 = np.fft.rfftfreq(4096, 1 / sr), np.fft.rfftfreq(8192, 1 / sr)
    out = {}
    for name, (a, b) in BANDS.items():
        spec, freqs = (s8, f8) if b <= LOW_SPLIT_HZ else (s4, f4)
        hi_edge = min(b, sr / 2 * 0.999)
        rows = _band_rows(spec, freqs, np.geomspace(a, max(hi_edge, a * 1.01), 25))
        p10, p99 = np.percentile(rows, 10), np.percentile(rows, 99)
        norm = np.clip((rows - p10) / max(p99 - p10, 1e-6), 0.06, 1)
        out[name] = np.round(norm.astype(np.float64), 2).tolist()
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("wav")
    ap.add_argument("--title", required=True)
    ap.add_argument("--bpm", type=float)
    ap.add_argument("--start", type=float, help="approximate start of the 8 bars (s); default: loudest section")
    ap.add_argument("--root", default=".", help="repo root (writes data/spectrum.png, data/bands.json)")
    a = ap.parse_args(argv)
    x, sr = load_wav(a.wav)
    bpm = a.bpm or estimate_bpm(x, sr)
    start = align_downbeat(x, sr, bpm, a.start if a.start is not None else loudest_section(x, sr, bpm))
    rgb = spectrogram_rgb(x, sr, bpm, start)
    data = pathlib.Path(a.root) / "data"
    data.mkdir(exist_ok=True)
    (data / "spectrum.png").write_bytes(encode_png(rgb))
    meta = {"header": a.title, "bpm": bpm, "beat": 60 / bpm, "start": round(start, 3),
            "cols": rgb.shape[1], "loop_cols": 8 * 4 * COLS_PER_BEAT,
            "bands": band_envelopes(x, sr, bpm, start)}
    (data / "bands.json").write_text(json.dumps(meta, separators=(",", ":")) + "\n")
    print(json.dumps({k: v for k, v in meta.items() if k != "bands"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
