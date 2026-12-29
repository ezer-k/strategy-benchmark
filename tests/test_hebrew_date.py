import os
import unittest

from experiments.hebrew_date.benchmark import EXPECTED, score

REFERENCE = """from datetime import date, timedelta
from pyluach import dates

def hebrew_date(day=None, after_sunset=False):
    day = day or date.today()
    h = dates.HebrewDate.from_pydate(day + timedelta(days=after_sunset))
    return h.year, h.month_name(hebrew=True), h.day
"""


@unittest.skipUnless(os.getenv("TEST_HEBREW_DATE"), "requires the Docker scoring image")
class HebrewDateTests(unittest.TestCase):
    def test_correct(self):
        self.assertEqual(score(f"```python\n{REFERENCE}```", EXPECTED), 8)

    def test_ignores_sunset(self):
        self.assertEqual(score(REFERENCE.replace("days=after_sunset", "days=0"), EXPECTED), 5)

    def test_invalid(self):
        self.assertEqual(score("not valid Python", EXPECTED), 0)

    def test_always_today(self):
        source = REFERENCE.replace("day + timedelta(days=after_sunset)", "datetime.today()")
        self.assertEqual(score("from datetime import datetime\n" + source, EXPECTED), 1)
