import json
import os
import subprocess
import urllib.request

PSQL = os.environ.get("PSQL", r"C:\Program Files\PostgreSQL\18\bin\psql.exe")
DB = os.environ.get("PG_DB", "practice")

req = urllib.request.Request("https://api.opendota.com/api/constants/items", headers={"User-Agent": "dota-bex-analysis"})
items = json.load(urllib.request.urlopen(req, timeout=60))

rows = []
for key, it in items.items():
    if "id" not in it:
        continue
    components = it.get("components") or []
    consumable = it.get("qual") == "consumable"
    finished = (len(components) > 0 or key == "blink") and not consumable
    rows.append((it["id"], key, it.get("dname") or key, finished))

sql = ["drop table if exists item_class;",
       "create table item_class (id int primary key, key text, name text, finished boolean);",
       "copy item_class from stdin with (format csv);"]
body = "\n".join(f'{i},{k},"{n.replace(chr(34), chr(34) * 2)}",{str(f).lower()}' for i, k, n, f in rows)
script = "\n".join(sql) + "\n" + body + "\n\\.\nselect count(*) filter (where finished) as finished, count(*) as total from item_class;\n"
env = dict(os.environ, PGCLIENTENCODING="UTF8")
subprocess.run([PSQL, "-h", "localhost", "-U", "postgres", "-d", DB, "-v", "ON_ERROR_STOP=1"], input=script.encode("utf-8"), env=env, check=True)
