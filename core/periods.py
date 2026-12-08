"""Period comparison logic (no Streamlit here, so it is easy to test)."""

from dataclasses import dataclass

import pandas as pd

PERIOD_OPTIONS = [
    "Last 7 days vs previous 7 days",
    "Last 30 days vs previous 30 days",
    "This month vs last month",
]


@dataclass(frozen=True)
class Period:
    label: str
    cur_start: pd.Timestamp
    cur_end: pd.Timestamp
    prev_start: pd.Timestamp
    prev_end: pd.Timestamp

    @property
    def cur_days(self) -> int:
        return (self.cur_end - self.cur_start).days + 1

    def describe(self) -> str:
        fmt = "%d %b"
        return (
            f"Current: {self.cur_start.strftime(fmt)} to {self.cur_end.strftime(fmt)}  |  "
            f"Previous: {self.prev_start.strftime(fmt)} to {self.prev_end.strftime(fmt)}"
        )


def build_period(label: str, as_of) -> Period:
    """Turn a label like 'Last 30 days vs previous 30 days' into two date ranges.

    as_of is the latest date in the data, so the app works with any dataset.
    """
    as_of = pd.Timestamp(as_of).normalize()

    if label.startswith("This month"):
        cur_start = as_of.replace(day=1)
        n = (as_of - cur_start).days + 1
        prev_start = cur_start - pd.DateOffset(months=1)
        prev_end = min(prev_start + pd.Timedelta(days=n - 1), cur_start - pd.Timedelta(days=1))
        return Period(label, cur_start, as_of, prev_start, prev_end)

    n = 7 if label.startswith("Last 7") else 30
    cur_start = as_of - pd.Timedelta(days=n - 1)
    prev_end = cur_start - pd.Timedelta(days=1)
    prev_start = prev_end - pd.Timedelta(days=n - 1)
    return Period(label, cur_start, as_of, prev_start, prev_end)
