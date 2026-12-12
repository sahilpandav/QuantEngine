"""Daily exchange-session coverage checks without inventing missing bars."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta

import exchange_calendars as xcals

from quantengine.data import Candle
from quantengine.dataset import summarize_candles


@dataclass(frozen=True)
class SessionCoverage:
    calendar: str
    expected_sessions: tuple[date, ...]
    missing_sessions: tuple[date, ...]
    unexpected_sessions: tuple[date, ...]


def inspect_daily_sessions(
    candles: Iterable[Candle], calendar_name: str, start: date, end: date,
) -> SessionCoverage:
    """Compare daily bar dates with exchange sessions in [start, end).

    This detects absent session dates, not intraday gaps or vendor outages.
    Candle timestamps are converted to the calendar's timezone before taking
    their date, which matters for Yahoo's exchange-local midnight labels.
    """
    if (not isinstance(start, date) or isinstance(start, datetime)
            or not isinstance(end, date) or isinstance(end, datetime)
            or start >= end):
        raise ValueError("start and end must be ordered dates")
    rows = list(candles)
    summarize_candles(rows)
    calendar = xcals.get_calendar(calendar_name)
    sessions = calendar.sessions_in_range(start.isoformat(),
                                          (end - timedelta(days=1)).isoformat())
    expected = tuple(item.date() for item in sessions)
    observed = [item.timestamp.astimezone(calendar.tz).date() for item in rows]
    if len(observed) != len(set(observed)):
        raise ValueError("multiple daily candles map to the same exchange session")
    observed_set = set(observed)
    expected_set = set(expected)
    return SessionCoverage(
        calendar_name, expected,
        tuple(sorted(expected_set - observed_set)),
        tuple(sorted(observed_set - expected_set)),
    )
