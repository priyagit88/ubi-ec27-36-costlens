"""Forecast maths (decisions.md D-041). No database needed."""

from datetime import date, timedelta

import pytest

from app.forecast import budget_status, month_end, month_forecast, project, run_rates

NOV_29 = date(2026, 11, 29)  # a Sunday


def weekday_weekend_series(start: date, end: date, weekday: float, weekend: float) -> dict[date, float]:
    days = (end - start).days + 1
    return {start + timedelta(d): weekend if (start + timedelta(d)).weekday() >= 5 else weekday
            for d in range(days)}


def test_month_end():
    assert month_end(date(2026, 11, 1)) == date(2026, 11, 30)
    assert month_end(date(2026, 12, 1)) == date(2026, 12, 31)
    assert month_end(date(2028, 2, 1)) == date(2028, 2, 29)  # leap year


def test_run_rates_split_weekdays_and_weekends():
    daily = weekday_weekend_series(date(2026, 9, 1), NOV_29, weekday=400, weekend=200)
    assert run_rates(daily, NOV_29, date(2026, 9, 1)) == (400, 200)


def test_run_rates_ignore_days_before_the_window():
    daily = weekday_weekend_series(date(2026, 9, 1), NOV_29, weekday=400, weekend=200)
    daily[date(2026, 10, 1)] = 1_000_000  # far outside the last 28 days
    assert run_rates(daily, NOV_29, date(2026, 9, 1)) == (400, 200)


def test_missing_days_count_as_zero():
    daily = {NOV_29 - timedelta(days=d): 280.0 for d in range(28) if d % 2 == 0}  # every other day
    weekday, weekend = run_rates(daily, NOV_29, date(2026, 9, 1))
    assert weekday + weekend > 0
    assert weekday < 280 and weekend < 280


def test_short_history_without_weekend_uses_overall_average():
    first = date(2026, 11, 2)  # Monday
    daily = {first + timedelta(d): 100.0 for d in range(3)}  # Mon-Wed only
    assert run_rates(daily, first + timedelta(days=2), first) == (100, 100)


def test_project_counts_weekdays_and_weekends():
    # December 2026: 23 weekdays + 8 weekend days
    assert project((400, 200), date(2026, 12, 1), date(2026, 12, 31)) == 23 * 400 + 8 * 200
    assert project((400, 200), date(2026, 12, 2), date(2026, 12, 1)) == 0  # empty range


def test_month_forecast():
    rates = (400.0, 200.0)
    # November: data to the 29th, the 30th (a Monday) is projected
    assert month_forecast(9800, rates, date(2026, 11, 1), NOV_29) == 10200
    # December: no data yet -> the whole month is projected
    assert month_forecast(0, rates, date(2026, 12, 1), NOV_29) == 10800
    # September is over -> just the actual
    assert month_forecast(10400, rates, date(2026, 9, 1), NOV_29) == 10400
    assert month_forecast(5, rates, date(2026, 12, 1), None) == 5  # no data at all


@pytest.mark.parametrize(("forecast", "budget", "expected"), [
    (8999, 10000, "on_track"),
    (9000, 10000, "at_risk"),    # exactly 90% is at risk
    (10000, 10000, "at_risk"),   # exactly on budget is not over
    (10001, 10000, "over"),
    (0, 0, "on_track"),
    (1, 0, "over"),
])
def test_budget_status(forecast, budget, expected):
    assert budget_status(forecast, budget) == expected
