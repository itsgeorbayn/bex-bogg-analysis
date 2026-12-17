import json
import os
import subprocess
import time
import urllib.error
import urllib.request

BASE = "https://api.steampowered.com/IDOTA2Match_570"
MIN_INTERVAL = 1.2
WIFI_PROFILES = ["KblCb", "KblCb2"]
RETRY_HTTP = (429, 500, 502, 503, 504)


def log(msg):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), msg, flush=True)


def wifi_connected():
    try:
        out = subprocess.run(["netsh", "wlan", "show", "interfaces"], capture_output=True, text=True, timeout=15).stdout
    except Exception:
        return False
    return any(line.split(":", 1)[0].strip() == "State" and "connected" == line.split(":", 1)[1].strip()
               for line in out.splitlines() if ":" in line)


def reconnect_wifi():
    if wifi_connected():
        return
    for name in WIFI_PROFILES:
        log(f"wifi: trying {name}")
        subprocess.run(["netsh", "wlan", "connect", f"name={name}"], capture_output=True, timeout=15)
        for _ in range(10):
            time.sleep(3)
            if wifi_connected():
                log(f"wifi: connected via {name}")
                return


def keep_awake():
    try:
        import ctypes
        # ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED: без DISPLAY экран гаснет по таймеру,
        # ноут уходит в Modern Standby, и Armoury Crate на батарее переводит его в гибернацию (12.12 21:35)
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001 | 0x00000002)
    except Exception:
        pass


class SteamApi:
    def __init__(self, key=None):
        self.key = key or os.environ["STEAM_API_KEY"]
        self.last = 0.0
        self.calls = 0
        self.errors = 0

    def _get(self, method, **params):
        params["key"] = self.key
        url = f"{BASE}/{method}/v1/?" + "&".join(f"{k}={v}" for k, v in params.items())
        delay = 5
        net_fails = 0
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
                net_fails += 1
                if net_fails == 1 or net_fails % 10 == 0:
                    log(f"network error #{net_fails}: {e}")
                if net_fails % 3 == 0:
                    reconnect_wifi()
                time.sleep(min(10 * net_fails, 60))

    def by_seq(self, seq, n=100):
        res = self._get("GetMatchHistoryBySequenceNum", start_at_match_seq_num=seq, matches_requested=n)
        return res.get("matches", [])

    def latest_seq(self):
        res = self._get("GetMatchHistory", matches_requested=1)
        return res["matches"][0]["match_seq_num"]


def heroes_of(match):
    return [p.get("hero_id", 0) for p in match.get("players", [])]


def block_time(matches):
    ts = sorted(m["start_time"] for m in matches)
    return ts[len(ts) // 2]
