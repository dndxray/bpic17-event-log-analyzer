
import pandas as pd

from columns import ACTIVITY, CASE, LIFECYCLE, RESOURCE, TIME

DEFAULT_START = "2024-01-01 00:00"


class LogBuilder:
    def __init__(self, start=DEFAULT_START):
        self._clock = pd.Timestamp(start, tz="UTC")
        self._current = None
        self._rows = []

    def case(self, case_id):
        self._current = case_id
        return self

    def event(self, activity, lifecycle="complete", resource="user1", at=None):
        if self._current is None:
            raise ValueError("Panggil .case(id) sebelum .event()")
        if at is None:
            self._clock += pd.Timedelta(hours=1)
            stamp = self._clock
        else:
            stamp = pd.Timestamp(at)
            stamp = stamp.tz_localize("UTC") if stamp.tzinfo is None else stamp.tz_convert("UTC")
        self._rows.append((self._current, activity, stamp, lifecycle, resource))
        return self

    def trace(self, case_id, *activities, **event_kwargs):
        self.case(case_id)
        for activity in activities:
            self.event(activity, **event_kwargs)
        return self

    def build(self):
        df = pd.DataFrame(self._rows, columns=[CASE, ACTIVITY, TIME, LIFECYCLE, RESOURCE])
        df[TIME] = pd.to_datetime(df[TIME], utc=True)
        return df
