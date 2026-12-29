"""Runs only inside the disposable scoring container."""
import datetime
import json
import sys
from contextlib import redirect_stdout


class FixedDate(datetime.date):
    @classmethod
    def today(cls):
        return cls(2024, 4, 22)


class FixedDateTime(datetime.datetime):
    @classmethod
    def today(cls):
        return cls.combine(FixedDate.today(), datetime.time(12))


datetime.datetime = FixedDateTime
datetime.date = FixedDate
source, cases = json.load(sys.stdin)
namespace = {}
results = []
with redirect_stdout(None):
    try:
        exec(source, namespace)
        function = namespace["hebrew_date"]
    except Exception:
        sys.exit(1)
    for day, sunset in cases:
        try:
            args = [FixedDate.fromisoformat(day)] if day else []
            result = function(*args, **({"after_sunset": True} if sunset else {}))
            valid = (type(result) is tuple and len(result) == 3
                     and tuple(map(type, result)) == (int, str, int))
            results.append(result if valid else None)
        except Exception:
            results.append(None)
print(json.dumps(results))
