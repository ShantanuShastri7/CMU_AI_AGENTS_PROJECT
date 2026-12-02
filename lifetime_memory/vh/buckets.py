"""The 11 ordinal duration buckets used by UDS-Time, with their spans in seconds.

Each bucket is a half-open interval [lo, hi). "forever" has hi = infinity.
A predictor that outputs a bucket is turned into one lifetime in seconds by
`point(bucket)`, the geometric midpoint of the bucket (its log-centre).
"""
import math

MIN = 60.0
HOUR = 3600.0
DAY = 86400.0
WEEK = 7 * DAY
MONTH = 30.44 * DAY
YEAR = 365.25 * DAY

NAMES = ["instant", "seconds", "minutes", "hours", "days", "weeks",
         "months", "years", "decades", "centuries", "forever"]
INDEX = {n: i for i, n in enumerate(NAMES)}

# [lo, hi) in seconds. "instant" starts at 0.1 s so it has a finite log-centre.
BOUNDS = [
    (0.1, 1.0),
    (1.0, MIN),
    (MIN, HOUR),
    (HOUR, DAY),
    (DAY, WEEK),
    (WEEK, MONTH),
    (MONTH, YEAR),
    (YEAR, 10 * YEAR),
    (10 * YEAR, 100 * YEAR),
    (100 * YEAR, 1000 * YEAR),
    (1000 * YEAR, math.inf),
]


def point(b, where=0.5):
    """One lifetime (seconds) for bucket index b.

    where=0.5 is the geometric midpoint; 0 is the lower edge, 1 the upper edge.
    The forever bucket always maps to infinity.
    """
    lo, hi = BOUNDS[b]
    if math.isinf(hi):
        return math.inf
    return math.exp(math.log(lo) + where * (math.log(hi) - math.log(lo)))


def sample(b, rng):
    """Draw a lifetime log-uniformly inside bucket b (infinity for forever)."""
    lo, hi = BOUNDS[b]
    if math.isinf(hi):
        return math.inf
    return math.exp(rng.uniform(math.log(lo), math.log(hi)))


def bucket_of(seconds):
    """Bucket index that contains a lifetime in seconds."""
    for i, (lo, hi) in enumerate(BOUNDS):
        if seconds < hi:
            return i
    return len(BOUNDS) - 1
