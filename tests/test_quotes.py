from datetime import date, timedelta

from app.quotes import QUOTES, quote_of_the_day


def test_quote_changes_every_day_and_cycles():
    day = date(2026, 12, 28)
    week = [quote_of_the_day(day + timedelta(days=n)) for n in range(len(QUOTES))]
    assert len(set(week)) == len(QUOTES)
    assert quote_of_the_day(day + timedelta(days=len(QUOTES))) == week[0]
