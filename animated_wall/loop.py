"""Маленький планировщик: «сделай это через столько-то миллисекунд».

Прогон вставки написан шагами с паузами и просит у хозяина только after и after_cancel, как у окна Tk. Здесь то же
самое без всякого окна.
"""
import heapq
import itertools
import time


class Loop:
    def __init__(self):
        self.jobs, self.ids, self.cancelled = [], itertools.count(1), set()

    def after(self, ms, fn):
        job = next(self.ids)
        heapq.heappush(self.jobs, (time.monotonic() + ms / 1000, job, fn))
        return job

    def after_cancel(self, job):
        self.cancelled.add(job)

    def run(self, until, timeout=None):
        """Крутить, пока until() не станет истиной. False: вышло время (секунды) или больше нечего делать."""
        end = None if timeout is None else time.monotonic() + timeout
        while not until():
            now = time.monotonic()
            if end is not None and now >= end:
                return False
            if not self.jobs:
                return False
            when, job, fn = self.jobs[0]
            if job in self.cancelled:
                heapq.heappop(self.jobs)
                self.cancelled.discard(job)
                continue
            if when > now:
                time.sleep(min(when - now, 0.05 if end is None else max(0.0, min(0.05, end - now))))
                continue
            heapq.heappop(self.jobs)
            fn()
        return True
