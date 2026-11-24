"""Preserve identities for unchanged places without trusting model-written coordinates."""

from collections import defaultdict, deque
from uuid import uuid4


def preserve_identity(before, after):
    updated = after.model_copy(deep=True)
    places = defaultdict(deque)
    for day in before.days:
        for stop in day.stops:
            places[(stop.title.casefold(), stop.location.casefold())].append(stop)
    for index, day in enumerate(updated.days):
        day.id = before.days[index].id if index < len(before.days) else "d" + uuid4().hex
        for stop in day.stops:
            candidates = places[(stop.title.casefold(), stop.location.casefold())]
            if candidates:
                old = candidates.popleft()
                stop.id, stop.lat, stop.lng = old.id, old.lat, old.lng
            else:
                stop.id = "s" + uuid4().hex
    return updated
