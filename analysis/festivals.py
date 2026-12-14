"""A small festival calendar, used to explain seasonal swings.

Dates are approximate and for 2026 only. Update them each year, and add the
festivals that matter in your region.
"""

import pandas as pd

FESTIVALS = {
    "Holi": "2026-03-04",
    "Raksha Bandhan": "2026-08-28",
    "Ganesh Chaturthi": "2026-09-14",
    "Dussehra": "2026-10-20",
    "Diwali": "2026-11-08",
}


def festivals_in_period(start, end, run_up_days: int = 7) -> list[str]:
    """Festivals that fall inside the period, or just after it (the run-up counts)."""
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    limit = end + pd.Timedelta(days=run_up_days)
    return [n for n, d in FESTIVALS.items() if start <= pd.Timestamp(d) <= limit]


def festivals_just_before(start, days: int = 21) -> list[str]:
    """Festivals that ended shortly before the period began (post-festival slowdown)."""
    start = pd.Timestamp(start)
    return [
        n for n, d in FESTIVALS.items()
        if start - pd.Timedelta(days=days) <= pd.Timestamp(d) < start
    ]
