"""Self-contained animated SVGs (no JS, no external resources)."""
import base64
import html
import math

BG, OR, DIM, TXT, WH = "#0b0d10", "#ff7a1a", "#3a4048", "#9aa4af", "#e6edf3"
MONO = "ui-monospace,SFMono-Regular,'SF Mono',Menlo,Consolas,'Liberation Mono',monospace"
REDUCED = "@media (prefers-reduced-motion: reduce){*{animation:none!important}}"


def _wrap(w: int, h: int, body: str, style: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'font-family="{MONO}"><style>{style}{REDUCED}</style>{body}</svg>')


def spectrum_svg(png: bytes, *, cols: int, loop_cols: int, bpm: float, title: str, status: str) -> str:
    """Header: a strip of `cols` columns; the first `loop_cols` are 8 bars, the
    rest repeat the start so a translateX loop over 8 bars is seamless."""
    W, H, L, R, TOP, BOT = 880, 340, 64, 20, 46, 50
    vw, vh = W - L - R, H - TOP - BOT
    beat = 60 / bpm
    strip_w = vw * cols / (loop_cols // 2)          # 4 bars visible
    period = 8 * 4 * beat
    b64 = base64.b64encode(png).decode()
    lo, hi = 30, 20000

    def y(f: float) -> float:
        return TOP + vh * (1 - math.log10(f / lo) / math.log10(hi / lo))

    labels = "".join(f'<text x="{L - 8}" y="{y(f) + 4:.1f}" text-anchor="end" font-size="10" fill="{TXT}">{t}</text>'
                     for f, t in [(16000, "16k"), (4000, "4k"), (1000, "1k"), (250, "250"), (60, "60")])
    ticks = "".join(
        f'<line x1="{L + vw * k / 16:.1f}" x2="{L + vw * k / 16:.1f}" y1="{TOP + vh}" '
        f'y2="{TOP + vh + (6 if k % 4 == 0 else 3)}" stroke="{TXT if k % 4 == 0 else DIM}"/>' for k in range(17))
    t = html.escape(title)
    s = html.escape(status)
    tag_w = 12 + 7.2 * len(status)
    foot_l = "second drop, 8 bars, scrolling in real time"
    foot_r = "listen on soundcloud ▸" if status == "OUT NOW" else "the rest is on soundcloud ▸"
    body = f"""<rect width="{W}" height="{H}" rx="10" fill="{BG}"/>
<defs><clipPath id="v"><rect x="{L}" y="{TOP}" width="{vw}" height="{vh}" rx="4"/></clipPath></defs>
<text x="20" y="28" font-size="13" font-weight="700" fill="{WH}">SPECTRUM</text>
<text x="104" y="28" font-size="12" fill="{TXT}">{t} · roman dutchak · {bpm:g} BPM · drum &amp; bass</text>
<rect x="{W - 20 - tag_w:.1f}" y="14" width="{tag_w:.1f}" height="19" rx="3" fill="none" stroke="{OR}"/>
<text x="{W - 20 - tag_w / 2:.1f}" y="28" font-size="10.5" font-weight="700" text-anchor="middle" fill="{OR}" class="bl">{s}</text>
<g clip-path="url(#v)"><image class="sc" href="data:image/png;base64,{b64}" x="{L}" y="{TOP}" width="{strip_w:.1f}" height="{vh}" preserveAspectRatio="none"/></g>
<rect x="{L}" y="{TOP}" width="{vw}" height="{vh}" rx="4" fill="none" stroke="#22272e"/>
{labels}{ticks}
<text x="{L}" y="{H - 16}" font-size="12" fill="{TXT}">{foot_l}</text>
<text x="{W - 20}" y="{H - 16}" font-size="12" text-anchor="end" fill="{OR}">{foot_r}</text>"""
    style = (f".sc{{animation:s {period:.4f}s linear infinite}}"
             f"@keyframes s{{to{{transform:translateX(-{vw * 2}px)}}}}"
             f".bl{{animation:b {beat * 2:.4f}s steps(2) infinite}}@keyframes b{{50%{{opacity:.25}}}}")
    return _wrap(W, H, body, style)


def band_svg(name: str, hz: str, word: str, env: list[list[float]], beat: float) -> str:
    """Section header; each bar replays one sub-band's energy (2 bars, 1/16 steps)."""
    W, H = 880, 44
    x0, bw = 330, 18
    period = 8 * beat
    css, bars = [], []
    for i, series in enumerate(env):
        n = len(series)
        kf = "".join(f"{k * 100 / n:.2f}%{{transform:scaleY({v:g})}}" for k, v in enumerate(series))
        css.append(f"@keyframes k{i}{{{kf}100%{{transform:scaleY({series[0]:g})}}}}.k{i}{{animation-name:k{i}}}")
        bars.append(f'<rect class="b k{i}" x="{x0 + i * bw}" y="8" width="{bw - 5}" height="28" rx="1.5"/>')
    style = (f".b{{fill:{OR};transform-box:fill-box;transform-origin:bottom;"
             f"animation-duration:{period:.4f}s;animation-iteration-count:infinite;animation-timing-function:linear}}"
             + "".join(css))
    body = (f'<rect width="{W}" height="{H}" rx="6" fill="{BG}"/>'
            f'<text x="16" y="29" font-size="19" font-weight="800" fill="{OR}">{html.escape(name)}</text>'
            f'<text x="86" y="28" font-size="11" fill="{TXT}">{html.escape(hz)}</text>'
            f'<text x="{W - 16}" y="29" text-anchor="end" font-size="13" font-weight="700" fill="{WH}">{html.escape(word)}</text>'
            f'<line x1="{x0 - 6}" x2="{x0 + len(env) * bw}" y1="36.5" y2="36.5" stroke="#22272e"/>'
            + "".join(bars))
    return _wrap(W, H, body, style)
