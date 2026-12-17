import csv
import json
import os
import sys
import time

from find_release import Finder
from steam_api import SteamApi, heroes_of, keep_awake, log

DATA = os.environ.get("DATA_DIR", "data/ranked")
STATE = os.path.join(DATA, "state.json")
ANCHOR = 1796854271
STOP = ANCHOR + 48 * 3600  # первые 48 ч после выхода Bex
BEX = 150
RANKED = 7
BLOCKS_PER_PART = 1000

MATCH_FIELDS = ["match_id", "match_seq_num", "start_time", "duration", "pre_game_duration", "lobby_type", "game_mode",
                "radiant_win", "radiant_team", "dire_team", "human_players", "leavers", "cluster", "first_blood_time",
                "radiant_score", "dire_score"]
PLAYER_STATS = ["hero_id", "hero_variant", "item_0", "item_1", "item_2", "item_3", "item_4", "item_5", "backpack_0",
                "backpack_1", "backpack_2", "item_neutral", "item_neutral2", "aghanims_scepter", "aghanims_shard",
                "moonshard", "kills", "deaths", "assists", "last_hits", "denies", "gold_per_min", "xp_per_min", "level",
                "net_worth", "gold", "gold_spent", "hero_damage", "tower_damage", "hero_healing", "leaver_status"]
PLAYER_FIELDS = ["match_id", "player_slot", "is_radiant"] + PLAYER_STATS + ["ability_upgrades"]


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


def part_paths(part):
    return (os.path.join(DATA, f"matches_{part:04d}.csv"), os.path.join(DATA, f"players_{part:04d}.csv"))


def append(path, fields, rows):
    new = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        if new:
            w.writeheader()
        w.writerows(rows)
        f.flush()
        os.fsync(f.fileno())


def main():
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else None
    os.makedirs(DATA, exist_ok=True)
    keep_awake()
    api = SteamApi()
    if os.path.exists(STATE):
        state = json.load(open(STATE))
    else:
        seq = Finder(api).seq_at(ANCHOR - 2400)
        state = {"next": seq, "blocks": 0, "part": 0, "matches": 0, "bex_matches": 0, "last_start": 0}
        log(f"start seq {seq}")
    done_blocks = 0
    empty_after_stop = 0
    while limit is None or done_blocks < limit:
        ms = api.by_seq(state["next"])
        if not ms:
            log("no matches returned, stopping")
            break
        if min(m["start_time"] for m in ms) >= STOP or empty_after_stop >= 50:
            log(f"48h cutoff reached, stopping")
            break
        ranked = [m for m in ms if m.get("lobby_type") == RANKED and ANCHOR <= m["start_time"] < STOP]
        if state["last_start"] >= STOP and not ranked:
            empty_after_stop += 1
        else:
            empty_after_stop = 0
        bex = [m for m in ranked if BEX in heroes_of(m)]
        mpath, ppath = part_paths(state["part"])
        append(mpath, MATCH_FIELDS, (match_row(m) for m in ranked))
        append(ppath, PLAYER_FIELDS, (r for m in bex for r in player_rows(m)))
        state["next"] = ms[-1]["match_seq_num"] + 1
        state["blocks"] += 1
        state["matches"] += len(ranked)
        state["bex_matches"] += len(bex)
        state["last_start"] = max(state["last_start"], max(m["start_time"] for m in ms))
        if state["blocks"] % BLOCKS_PER_PART == 0:
            state["part"] += 1
        with open(STATE + ".tmp", "w") as f:
            json.dump(state, f)
            f.flush()
            os.fsync(f.fileno())
        for attempt in range(30):  # state.json может быть открыт на чтение кем-то ещё (WinError 5)
            try:
                os.replace(STATE + ".tmp", STATE)
                break
            except PermissionError:
                if attempt == 29:
                    raise
                time.sleep(1)
        done_blocks += 1
        if state["blocks"] % 200 == 0:
            log(f"blocks={state['blocks']} ranked={state['matches']} bex={state['bex_matches']} "
                f"hours_covered={(state['last_start'] - ANCHOR) / 3600:.1f} calls={api.calls} errors={api.errors}")
        if len(ms) < 100 and state["last_start"] > time.time() - 7200:
            log("caught up with live matches, stopping")
            break
    log(f"stopped: blocks={state['blocks']} ranked={state['matches']} bex={state['bex_matches']}")


if __name__ == "__main__":
    main()
