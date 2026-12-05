"""Tassi di cambio XRP/XLM verso USD/EUR (CoinGecko, cache breve, fallback silenzioso)."""
import threading
import time

_CACHE = {"ts": 0.0, "rates": {}}
_LOCK = threading.Lock()
_TTL = 60


def fetch_rates(timeout: int = 6) -> dict:
    """Ritorna {xrp_usd, xrp_eur, xlm_usd, xlm_eur, ts} oppure {} se non disponibile."""
    now = time.time()
    with _LOCK:
        if _CACHE["rates"] and (now - _CACHE["ts"]) < _TTL:
            return dict(_CACHE["rates"])
    try:
        import requests
        s = requests.Session()
        try:
            s.trust_env = False
        except Exception:
            pass
        r = s.get(
            "https://api.coingecko.com/api/v3/simple/price",
            params={"ids": "ripple,stellar", "vs_currencies": "usd,eur"},
            timeout=timeout,
            headers={"accept": "application/json"},
        )
        if r.status_code == 200:
            j = r.json() or {}
            rip = j.get("ripple") or {}
            ste = j.get("stellar") or {}
            rates = {}
            if rip.get("usd") is not None:
                rates["xrp_usd"] = float(rip["usd"])
            if rip.get("eur") is not None:
                rates["xrp_eur"] = float(rip["eur"])
            if ste.get("usd") is not None:
                rates["xlm_usd"] = float(ste["usd"])
            if ste.get("eur") is not None:
                rates["xlm_eur"] = float(ste["eur"])
            if rates:
                rates["ts"] = int(now)
                with _LOCK:
                    _CACHE["ts"] = now
                    _CACHE["rates"] = dict(rates)
                return rates
    except Exception as e:
        try:
            print(f"[rates] fetch errore: {e}")
        except Exception:
            pass
    with _LOCK:
        return dict(_CACHE["rates"]) if _CACHE["rates"] else {}
