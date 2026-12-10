from dataclasses import dataclass
from datetime import date


@dataclass
class Repo:
    name: str
    url: str
    version: str
    pushed: date
    blurb: str
    daily: list[int]          # 42 values, oldest -> newest


@dataclass
class Track:
    title: str
    slug: str
    date: str                 # "YYYY-MM", or "soon" for unreleased
    length: str               # "m:ss"
    plays: int | None = None
    unreleased: bool = False
