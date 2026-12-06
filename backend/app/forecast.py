"""Month-end forecast and budget status (decisions.md D-041). Plain functions, no database, so they are
easy to unit-test and to explain.

Forecast = weekday-aware run rate: take the last 28 days of data, work out the average cost of a weekday
and of a weekend day separately (cloud spend is lower at weekends), and multiply by the number of weekdays
and weekend days still left in the month. 28 days = exactly 4 weeks, so every weekday is counted 4 times.
"""

import calendar
from datetime import date, timedelta

WINDOW_DAYS = 28
AT_RISK_FROM = 0.90   # forecast >= 90% of budget -> at risk
OVER_ABOVE = 1.00     # forecast > 100% of budget -> over budget


def month_end(month: date) -> date:
    return month.replace(day=calendar.monthrange(month.year, month.month)[1])


def is_weekend(day: date) -> bool:
    return day.weekday() >= 5  # Saturday = 5, Sunday = 6


def days_between(start: date, end: date):
    """Every day from start to end, both included (nothing if start > end)."""
    for offset in range((end - start).days + 1):
        yield start + timedelta(days=offset)


def run_rates(daily: dict[date, float], as_of: date, first_day: date) -> tuple[float, float]:
    """(average weekday cost, average weekend-day cost) over the 28 days up to as_of.

    A day without any cost counts as 0. The window never starts before the first day of data. If the
    window has no weekend (or no weekday) at all, that rate falls back to the overall daily average.
    """
    start = max(as_of - timedelta(days=WINDOW_DAYS - 1), first_day)
    totals = {False: 0.0, True: 0.0}
    counts = {False: 0, True: 0}
    for day in days_between(start, as_of):
        totals[is_weekend(day)] += daily.get(day, 0.0)
        counts[is_weekend(day)] += 1
    all_days = counts[False] + counts[True]
    overall = (totals[False] + totals[True]) / all_days if all_days else 0.0
    weekday = totals[False] / counts[False] if counts[False] else overall
    weekend = totals[True] / counts[True] if counts[True] else overall
    return weekday, weekend


def project(rates: tuple[float, float], start: date, end: date) -> float:
    """Expected cost from start to end (both included) at the given weekday / weekend rates."""
    weekday, weekend = rates
    return sum(weekend if is_weekend(day) else weekday for day in days_between(start, end))


def month_forecast(actual: float, rates: tuple[float, float], month: date, as_of: date | None) -> float:
    """Actual cost so far + projected cost for the days of the month after as_of.
    A month that is already over just returns its actual cost."""
    end = month_end(month)
    if as_of is None or end <= as_of:
        return actual
    return actual + project(rates, max(month, as_of + timedelta(days=1)), end)


def budget_status(forecast: float, budget: float) -> str:
    """on_track (< 90% of budget), at_risk (90-100%) or over (> 100%)."""
    if budget <= 0:
        return "over" if forecast > 0 else "on_track"
    ratio = forecast / budget
    if ratio > OVER_ABOVE:
        return "over"
    if ratio >= AT_RISK_FROM:
        return "at_risk"
    return "on_track"
