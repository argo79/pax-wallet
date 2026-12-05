"""Preferenze UI condivise desktop/Android (ui_prefs.json): vista saldo."""
import json
from paths import data_file


def _path():
    return data_file('ui_prefs.json', migrate=False)


def load_prefs() -> dict:
    try:
        p = _path()
        if p.exists():
            return json.loads(p.read_text(encoding='utf-8')) or {}
    except Exception:
        pass
    return {}


def save_prefs(prefs: dict) -> None:
    try:
        _path().write_text(json.dumps(prefs, ensure_ascii=False, indent=2), encoding='utf-8')
    except Exception as e:
        print(f"[prefs] save errore: {e}")


def format_balance(balance, crypto, rates=None, prefs=None):
    """Ritorna (testo_crypto, testo_fiat). testo_fiat puo' essere ''. """
    if prefs is None:
        prefs = load_prefs()
    rates = rates or {}
    eth = crypto or 'XRP'
    try:
        b = float(balance)
    except Exception:
        b = 0.0
    if bool(prefs.get('hide_balance', False)):
        return ('••••••', '')
    unit = prefs.get('balance_unit', 'unit')
    if eth == 'XLM':
        txt = f"{int(round(b * 10_000_000)):,} stroops" if unit in ('drops', 'stroops') else f"{b:.6f} XLM"
    else:
        txt = f"{int(round(b * 1_000_000)):,} drops" if unit == 'drops' else f"{b:.6f} XRP"
    fiat = ''
    cur = prefs.get('balance_currency', 'none')
    if cur in ('eur', 'usd'):
        rate = rates.get(f"{eth.lower()}_{cur}")
        fiat = f"≈ {b * float(rate):,.2f} {cur.upper()}" if rate else "≈ ─"
    return (txt, fiat)
