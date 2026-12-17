import csv
import os
import sys
from collections import Counter
from datetime import datetime, timezone

from steam_api import SteamApi, block_time, heroes_of

HEROES = [
    ("Void Spirit", 126, "2019-11-26"),
    ("Snapfire", 128, "2019-11-26"),
    ("Hoodwink", 123, "2020-12-17"),
    ("Dawnbreaker", 135, "2021-04-09"),
    ("Marci", 136, "2021-10-28"),
    ("Primal Beast", 137, "2022-02-23"),
    ("Muerta", 138, "2023-03-06"),
    ("Ringmaster", 131, "2024-08-22"),
    ("Kez", 145, "2024-11-07"),
    ("Largo", 155, "2025-12-15"),
]

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "releases.csv")
SCAN_BEFORE = 1000
SCAN_AFTER = 8000


def ts(s):
    return int(datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp())


def fmt(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


class Finder:
    def __init__(self, api):
        self.api = api
        self.anchors = []

    def time_at(self, seq):
        ms = self.api.by_seq(seq)
        t = block_time(ms)
        self.anchors.append((seq, t))
        return t, ms

    def seq_at(self, target, tol=900):
        if not self.anchors:
            self.time_at(4_000_000_000)
            self.time_at(self.api.latest_seq() - 100_000)
        lo = max((a for a in self.anchors if a[1] <= target), default=None)
        hi = min((a for a in self.anchors if a[1] > target), default=None)
        for _ in range(40):
            if abs(lo[1] - target) <= tol:
                return lo[0]
            if hi[0] - lo[0] <= 200:
                return lo[0]
            g = lo[0] + int((target - lo[1]) / (hi[1] - lo[1]) * (hi[0] - lo[0]))
            g = min(max(g, lo[0] + 100), hi[0] - 100)
            t, _ = self.time_at(g)
            if t <= target:
                lo = (g, t)
            else:
                hi = (g, t)
        return lo[0]

    def present(self, seq, hero):
        return any(hero in heroes_of(m) for m in self.api.by_seq(seq))


def find(finder, name, hero, day):
    api = finder.api
    lo = finder.seq_at(ts(day) - 86400)
    hi = finder.seq_at(ts(day) + 3 * 86400)
    if finder.present(lo, hero):
        return {"hero": name, "note": "hero already present a day before the date"}
    if not finder.present(hi, hero):
        return {"hero": name, "note": "hero absent 3 days after the date"}
    while hi - lo > 100:
        mid = (lo + hi) // 2
        if finder.present(mid, hero):
            hi = mid
        else:
            lo = mid
    matches = {}
    seq = hi - SCAN_BEFORE
    while seq < hi + SCAN_AFTER:
        ms = api.by_seq(seq)
        for m in ms:
            matches[m["match_id"]] = m
        seq = ms[-1]["match_seq_num"] + 1
    ms = sorted(matches.values(), key=lambda m: m["start_time"])
    with_hero = [m for m in ms if hero in heroes_of(m)]
    ranked_hero = [m for m in with_hero if m["lobby_type"] == 7]
    first_any = with_hero[0]
    first_ranked = ranked_hero[0] if ranked_hero else None
    anchor = first_any
    starts = [m["start_time"] for m in ms if anchor["start_time"] - 3 * 3600 <= m["start_time"] <= anchor["start_time"]]
    gaps = [(b - a, a, b) for a, b in zip(starts, starts[1:])]
    gap = max(gaps) if gaps else (0, 0, 0)
    after = [m for m in ms if m["start_time"] >= anchor["start_time"]]
    ranked_after = [m for m in after if m["lobby_type"] == 7]
    return {
        "hero": name,
        "hero_id": hero,
        "first_any_start": fmt(first_any["start_time"]),
        "first_any_lobby": first_any["lobby_type"],
        "first_ranked_start": fmt(first_ranked["start_time"]) if first_ranked else "",
        "first_ranked_unix": first_ranked["start_time"] if first_ranked else "",
        "first_ranked_match_id": first_ranked["match_id"] if first_ranked else "",
        "first_ranked_seq": first_ranked["match_seq_num"] if first_ranked else "",
        "max_gap_min": round(gap[0] / 60, 1),
        "gap_end": fmt(gap[2]) if gap[2] else "",
        "scanned": len(ms),
        "hero_lobbies": dict(Counter(m["lobby_type"] for m in with_hero)),
        "ranked_after": len(ranked_after),
        "ranked_with_hero_share": round(sum(hero in heroes_of(m) for m in ranked_after) / len(ranked_after), 3) if ranked_after else "",
        "note": "",
    }


def main():
    only = set(sys.argv[1:])
    api = SteamApi()
    finder = Finder(api)
    fields = ["hero", "hero_id", "first_any_start", "first_any_lobby", "first_ranked_start", "first_ranked_unix",
              "first_ranked_match_id", "first_ranked_seq", "max_gap_min", "gap_end", "scanned", "hero_lobbies",
              "ranked_after", "ranked_with_hero_share", "note"]
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for name, hero, day in HEROES:
            if only and name not in only:
                continue
            row = find(finder, name, hero, day)
            w.writerow(row)
            f.flush()
            print(row, f"calls={api.calls} errors={api.errors}", flush=True)


if __name__ == "__main__":
    main()
