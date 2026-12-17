"""Непрерывный сбор ранкедов на сервере (Oracle). Пишет CSV по дням UTC, прошлые дни сжимает в gzip."""
import csv
import gzip
import json
import os
import shutil
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

BASE = "https://api.steampowered.com/IDOTA2Match_570"
DATA = os.environ.get("DATA_DIR", os.path.expanduser("~/dota-bex/data"))
STATE = os.path.join(DATA, "state.json")
MIN_INTERVAL = 1.2
IDLE_SLEEP = 30
BEX = 150
RANKED = 7
RETRY_HTTP = (429, 500, 502, 503, 504)

MATCH_FIELDS = ["match_id", "match_seq_num", "start_time", "duration", "pre_game_duration", "lobby_type", "game_mode",
                "radiant_win", "radiant_team", "dire_team", "human_players", "leavers", "cluster", "first_blood_time",
                "radiant_score", "dire_score"]
PLAYER_STATS = ["hero_id", "hero_variant", "item_0", "item_1", "item_2", "item_3", "item_4", "item_5", "backpack_0",
                "backpack_1", "backpack_2", "item_neutral", "item_neutral2", "aghanims_scepter", "aghanims_shard",
                "moonshard", "kills", "deaths", "assists", "last_hits", "denies", "gold_per_min", "xp_per_min", "level",
                "net_worth", "gold", "gold_spent", "hero_damage", "tower_damage", "hero_healing", "leaver_status"]
PLAYER_FIELDS = ["match_id", "player_slot", "is_radiant"] + PLAYER_STATS + ["ability_upgrades"]


def log(msg):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), msg, flush=True)


class SteamApi:
    def __init__(self):
        self.key = os.environ["STEAM_API_KEY"]
        self.last = 0.0
        self.calls = 0
        self.errors = 0

    def get(self, method, **params):
        params["key"] = self.key
        url = f"{BASE}/{method}/v1/?" + "&".join(f"{k}={v}" for k, v in params.items())
        delay = 5
        fails = 0
        while True:
            wait = self.last + MIN_INTERVAL - time.time()
            if wait > 0:
                time.sleep(wait)
            self.last = time.time()
            self.calls += 1
            try:
                with urllib.request.urlopen(url, timeout=30) as r:
                    return json.load(r)["result"]
            except urllib.error.HTTPError as e:
                self.errors += 1
                if e.code not in RETRY_HTTP:
                    raise
                time.sleep(delay)
                delay = min(delay * 2, 120)
            except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError, OSError) as e:
                self.errors += 1
                fails += 1
                if fails == 1 or fails % 10 == 0:
                    log(f"network error #{fails}: {e}")
                time.sleep(min(10 * fails, 60))

    def by_seq(self, seq, n=100):
        return self.get("GetMatchHistoryBySequenceNum", start_at_match_seq_num=seq, matches_requested=n).get("matches", [])

    def latest_seq(self):
        return self.get("GetMatchHistory", matches_requested=1)["matches"][0]["match_seq_num"]


def pg_array(xs):
    return "{" + ",".join(str(x) for x in xs) + "}"


def match_row(m):
    ps = m.get("players", [])
    return {
        "match_id": m["match_id"],
        "match_seq_num": m["match_seq_num"],
        "start_time": m["start_time"],
        "duration": m.get("duration", 0),
        "pre_game_duration": m.get("pre_game_duration", 0),
        "lobby_type": m["lobby_type"],
        "game_mode": m.get("game_mode"),
        "radiant_win": "t" if m.get("radiant_win") else "f",
        "radiant_team": pg_array(p.get("hero_id", 0) for p in ps if p.get("player_slot", 0) < 128),
        "dire_team": pg_array(p.get("hero_id", 0) for p in ps if p.get("player_slot", 0) >= 128),
        "human_players": m.get("human_players", len(ps)),
        "leavers": sum(1 for p in ps if p.get("leaver_status", 0) >= 2),
        "cluster": m.get("cluster"),
        "first_blood_time": m.get("first_blood_time"),
        "radiant_score": m.get("radiant_score"),
        "dire_score": m.get("dire_score"),
    }


def player_rows(m):
    for p in m.get("players", []):
        r = {"match_id": m["match_id"], "player_slot": p.get("player_slot", 0),
             "is_radiant": "t" if p.get("player_slot", 0) < 128 else "f"}
        r.update({k: p.get(k) for k in PLAYER_STATS})
        r["ability_upgrades"] = json.dumps(p.get("ability_upgrades", []), separators=(",", ":"))
        yield r


def day_of(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d")


def append(path, fields, rows):
    rows = list(rows)
    if not rows:
        return
    new = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        if new:
            w.writeheader()
        w.writerows(rows)
        f.flush()
        os.fsync(f.fileno())


def compress_old(today):
    for name in os.listdir(DATA):
        if not name.endswith(".csv") or name[-14:-4] >= today:
            continue
        src = os.path.join(DATA, name)
        tmp = src + ".gz.tmp"
        if os.path.exists(src + ".gz"):
            shutil.copyfile(src + ".gz", tmp)
        with open(src, "rb") as fi, open(tmp, "ab") as raw, gzip.GzipFile(fileobj=raw, mode="ab", compresslevel=6) as fo:
            shutil.copyfileobj(fi, fo)
        os.replace(tmp, src + ".gz")
        os.remove(src)
        log(f"compressed {name}")


def save_state(state):
    with open(STATE + ".tmp", "w") as f:
        json.dump(state, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(STATE + ".tmp", STATE)


def main():
    os.makedirs(DATA, exist_ok=True)
    api = SteamApi()
    if os.path.exists(STATE):
        state = json.load(open(STATE))
    else:
        state = {"next": api.latest_seq(), "blocks": 0, "matches": 0, "bex_matches": 0, "last_start": 0}
        log(f"start seq {state['next']}")
    last_day = None
    while True:
        ms = api.by_seq(state["next"])
        if not ms:
            time.sleep(IDLE_SLEEP)
            continue
        ranked = [m for m in ms if m.get("lobby_type") == RANKED]
        by_day = {}
        for m in ranked:
            by_day.setdefault(day_of(m["start_time"]), []).append(m)
        for day, group in by_day.items():
            append(os.path.join(DATA, f"matches_{day}.csv"), MATCH_FIELDS, (match_row(m) for m in group))
            append(os.path.join(DATA, f"players_{day}.csv"), PLAYER_FIELDS,
                   (r for m in group for r in player_rows(m)))
        state["next"] = ms[-1]["match_seq_num"] + 1
        state["blocks"] += 1
        state["matches"] += len(ranked)
        state["bex_matches"] += sum(1 for m in ranked if BEX in [p.get("hero_id") for p in m.get("players", [])])
        state["last_start"] = max(state["last_start"], max(m["start_time"] for m in ms))
        save_state(state)
        lag = time.time() - state["last_start"]
        if state["blocks"] % 200 == 0:
            log(f"blocks={state['blocks']} ranked={state['matches']} bex={state['bex_matches']} "
                f"lag_min={lag / 60:.0f} calls={api.calls} errors={api.errors}")
        today = day_of(state["last_start"] - 6 * 3600)
        if today != last_day:
            compress_old(today)
            last_day = today
        if len(ms) < 100:
            time.sleep(IDLE_SLEEP)


if __name__ == "__main__":
    main()
