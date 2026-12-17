import glob
import json
import os
import subprocess
import sys
import urllib.request

from collect_ranked import DATA, STATE

PSQL = r"C:\Program Files\PostgreSQL\18\bin\psql.exe"
CONN = ["-w", "-h", "localhost", "-U", "postgres", "-d", "practice", "-v", "ON_ERROR_STOP=1", "-q"]

SCHEMA = """
create table if not exists public_matches (
    match_id bigint primary key,
    match_seq_num bigint,
    start_time bigint,
    duration int,
    pre_game_duration int,
    lobby_type int,
    game_mode int,
    radiant_win boolean,
    radiant_team int[],
    dire_team int[],
    human_players int,
    leavers int,
    cluster int,
    first_blood_time int,
    radiant_score int,
    dire_score int
);
create table if not exists player_matches (
    match_id bigint,
    player_slot int,
    is_radiant boolean,
    hero_id int,
    hero_variant int,
    item_0 int, item_1 int, item_2 int, item_3 int, item_4 int, item_5 int,
    backpack_0 int, backpack_1 int, backpack_2 int,
    item_neutral int, item_neutral2 int,
    aghanims_scepter int, aghanims_shard int, moonshard int,
    kills int, deaths int, assists int, last_hits int, denies int,
    gold_per_min int, xp_per_min int, level int, net_worth int, gold int, gold_spent int,
    hero_damage int, tower_damage int, hero_healing int,
    leaver_status int,
    ability_upgrades jsonb,
    primary key (match_id, player_slot)
);
create table if not exists heroes (id int primary key, name text, localized_name text, primary_attr text, attack_type text, roles text[]);
create table if not exists items (id int primary key, name text);
create table if not exists abilities (id int primary key, name text);
create table if not exists _loaded_files (name text primary key, loaded_at timestamptz default now());
create index if not exists ix_public_matches_start on public_matches (start_time);
create index if not exists ix_player_matches_hero on player_matches (hero_id);
"""


def psql(*commands):
    # SQL идёт через stdin: длинные insert не влезают в командную строку Windows (WinError 206)
    script = "\n".join(c if c.startswith("\\") else c.rstrip().rstrip(";") + ";" for c in commands)
    env = dict(os.environ, PGCLIENTENCODING="UTF8")
    subprocess.run([PSQL, *CONN], input=script, text=True, encoding="utf-8", env=env, check=True)


def psql_query(sql):
    return subprocess.run([PSQL, *CONN, "-At", "-c", sql], check=True, capture_output=True, text=True).stdout.split()


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "dota-bex-study"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def lit(s):
    return "'" + str(s).replace("'", "''") + "'"


def load_constants():
    if psql_query("select count(*) from heroes")[0] != "0":
        return
    heroes = fetch("https://api.opendota.com/api/heroes")
    rows = ",".join(f"({h['id']},{lit(h['name'])},{lit(h['localized_name'])},{lit(h.get('primary_attr', ''))},"
                    f"{lit(h.get('attack_type', ''))},array[{','.join(lit(r) for r in h.get('roles', []))}]::text[])"
                    for h in heroes)
    items = fetch("https://api.opendota.com/api/constants/item_ids")
    abilities = fetch("https://api.opendota.com/api/constants/ability_ids")
    psql(f"insert into heroes values {rows} on conflict do nothing",
         "insert into items values " + ",".join(f"({int(k)},{lit(v)})" for k, v in items.items()) + " on conflict do nothing",
         "insert into abilities values " + ",".join(f"({int(k)},{lit(v)})" for k, v in abilities.items() if k.isdigit())
         + " on conflict do nothing")
    print(f"constants: {len(heroes)} heroes, {len(items)} items, {len(abilities)} abilities")


def load_parts(include_current):
    loaded = set(psql_query("select name from _loaded_files"))
    state = json.load(open(STATE)) if os.path.exists(STATE) else {"part": 0}
    for path in sorted(glob.glob(os.path.join(DATA, "*_*.csv"))):
        name = os.path.basename(path)
        part = int(name.split("_")[1][:4])
        finished = part < state["part"]
        if name in loaded or (not finished and not include_current):
            continue
        table = "public_matches" if name.startswith("matches") else "player_matches"
        p = path.replace("\\", "/")
        commands = [f"create temp table stg (like {table} including defaults)",
                    f"\\copy stg from '{p}' with (format csv, header true)",
                    f"insert into {table} select * from stg on conflict do nothing"]
        if finished:
            commands.append(f"insert into _loaded_files (name) values ({lit(name)})")
        psql(*commands)
        print("loaded", name, "" if finished else "(partial, will reload)")


def main():
    psql(SCHEMA)
    load_constants()
    load_parts("--all" in sys.argv)
    print("public_matches:", psql_query("select count(*) from public_matches")[0],
          "player_matches:", psql_query("select count(*) from player_matches")[0])


if __name__ == "__main__":
    main()
