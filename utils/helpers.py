#!/usr/bin/env python3
"""
utils/helpers.py - Funzioni di utilità per il CLI e per il backend
Contiene sia funzioni pure (senza stato) sia alcune funzioni legacy che
richiedono un'istanza CLI (da spostare in futuro in un mixin dedicato).
"""

import re
import json
import logging
import time
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any

logger = logging.getLogger(__name__)

# ============================================================
# FUNZIONI PURE (FORMATTAZIONE, VALIDAZIONE, DECODIFICA)
# ============================================================

def format_time_ago(timestamp: int) -> str:
    """Converte un timestamp Unix in una stringa 'X tempo fa'."""
    if not timestamp:
        return "Mai"
    now = int(time.time())
    diff = now - timestamp
    if diff < 60:
        return "Poco fa"
    elif diff < 3600:
        mins = diff // 60
        return f"{mins} min fa" if mins > 1 else "1 min fa"
    elif diff < 86400:
        hours = diff // 3600
        return f"{hours} ore fa" if hours > 1 else "1 ora fa"
    elif diff < 604800:
        days = diff // 86400
        return f"{days} giorni fa" if days > 1 else "1 giorno fa"
    else:
        weeks = diff // 604800
        return f"{weeks} sett fa" if weeks > 1 else "1 sett fa"


def parse_tx_date(tx: Dict, tx_data: Dict) -> str:
    """
    Estrae una data leggibile da una transazione.
    Prova prima il campo 'date' (timestamp Ripple) poi 'close_time_iso'.
    """
    date_str = ""
    try:
        if "date" in tx:
            ledger_time = tx.get("date", 0)
            if ledger_time:
                date_obj = datetime.fromtimestamp(ledger_time + 946684800)  # Ripple epoch offset
                date_str = date_obj.strftime("%Y-%m-%d %H:%M:%S")
    except:
        pass
    if not date_str and "close_time_iso" in tx_data:
        try:
            close_time = tx_data.get("close_time_iso", "")
            if close_time:
                date_str = close_time.replace("T", " ").replace("Z", "")[:19]
        except:
            pass
    return date_str


def decode_currency_hex(currency_hex: str) -> str:
    """
    Decodifica un codice valuta esadecimale (es. '5553440000000000...') 
    in una stringa leggibile se possibile, altrimenti restituisce l'originale.
    """
    if not currency_hex:
        return ""
    if len(currency_hex) == 3:  # Codice ISO standard (es. USD)
        return currency_hex
    try:
        bytes_data = bytes.fromhex(currency_hex)
        # Rimuove i byte nulli finali
        while bytes_data and bytes_data[-1] == 0:
            bytes_data = bytes_data[:-1]
        result = bytes_data.decode('utf-8', errors='ignore').strip()
        # Controlla che tutti i caratteri siano stampabili
        if result and all(32 <= ord(c) <= 126 for c in result):
            return result
    except:
        pass
    return currency_hex


def validate_wallet_name(name: str) -> bool:
    """Valida un nome di wallet: solo lettere, numeri, underscore e trattini."""
    if not name:
        return False
    return bool(re.match(r'^[a-zA-Z0-9_-]+$', name))


def validate_xrp_address(address: str) -> bool:
    """Controllo basilare per indirizzo XRP (inizia con 'r')."""
    return address.startswith('r') and len(address) >= 25


def validate_xlm_address(address: str) -> bool:
    """Controllo basilare per indirizzo Stellar (inizia con 'G')."""
    return address.startswith('G') and len(address) >= 56


def format_address(address: str, length: int = 8) -> str:
    """Abbrevia un indirizzo mostrando i primi e gli ultimi caratteri."""
    if len(address) <= length * 2:
        return address
    return f"{address[:length]}...{address[-length:]}"


def get_network_display(network: str) -> str:
    """Converte il nome della rete in una forma maiuscola più leggibile."""
    display = {"mainnet": "MAINNET", "testnet": "TESTNET", "devnet": "DEVNET"}
    return display.get(network, network.upper())


def get_active_wallet_name(active_wallet_name_file: Path) -> Optional[str]:
    """
    Legge il nome del wallet attivo dal file indicato.
    Restituisce None se il file non esiste o è vuoto.
    """
    if active_wallet_name_file.exists():
        try:
            with open(active_wallet_name_file, 'r') as f:
                name = f.read().strip()
                if name:
                    return name
        except:
            pass
    return None


def get_wallet_display(active_wallet_name_file: Path) -> str:
    """
    Restituisce il nome del wallet attivo per la visualizzazione.
    Se non c'è un wallet attivo, restituisce "nessun wallet".
    """
    name = get_active_wallet_name(active_wallet_name_file)
    return name if name else "nessun wallet"


# ============================================================
# FUNZIONI LEGACY (NON PURE - RICHIEDONO UN'ISTANZA CLI)
# Da spostare in un mixin del backend in futuro
# ============================================================

def ensure_wallet_settings(cli_instance) -> bool:
    """
    Legge il wallet attivo e imposta network e crypto di conseguenza.
    USA DIRECTLY wallet._xrp_manager
    """
    wallet_name = get_active_wallet_name(cli_instance.active_wallet_name_file)
    if not wallet_name:
        return False

    wallet_file = cli_instance.wallets_dir / f"{wallet_name}.json"
    if not wallet_file.exists():
        return False

    try:
        with open(wallet_file, 'r') as f:
            data = json.load(f)

        saved_network = data.get("network", "testnet")
        saved_crypto = data.get("crypto_type", "XRP")

        # 🔥 USA DIRETTAMENTE wallet._xrp_manager
        if cli_instance.wallet and cli_instance.wallet._xrp_manager:
            manager = cli_instance.wallet._xrp_manager
            
            if saved_network != manager.network:
                manager.set_network(saved_network)
                logger.info(f"🌐 Rete impostata: {saved_network.upper()}")
            
            if saved_crypto != manager.crypto_type:
                manager.set_crypto(saved_crypto)
                logger.info(f"🪙 Crypto impostata: {saved_crypto}")
            
            # Carica i dati se necessario
            if not manager.is_loaded():
                manager.seed_type = data.get("seed_type")
                manager.seed_phrase = data.get("seed_phrase")
                manager.seed_numbers = data.get("seed_numbers")
                manager.passphrase = data.get("passphrase", "")
                
                base_private_hex = data.get("base_private")
                if base_private_hex:
                    manager.base_private = bytes.fromhex(base_private_hex)
                
                manager.base_seed_xrp = data.get("base_seed_xrp")
                manager.base_seed_stellar = data.get("base_seed_stellar")
                manager._correct_address = data.get("current_address")
                manager.crypto_type = saved_crypto
                manager.network = saved_network
                
                # Carica wallet derivati
                manager._derived_wallets = {}
                for w_data in data.get("derived_wallets", []):
                    try:
                        from wallet_manager import WalletInfo
                        info = WalletInfo.from_dict(w_data)
                        manager._derived_wallets[f"{info.keyword}:{info.index}"] = info
                    except:
                        pass
                
                logger.info(f"✅ Wallet caricato: {wallet_name}")
            
            return True
        else:
            logger.warning("Wallet non inizializzato")
            return False

    except Exception as e:
        logger.error(f"Errore: {e}")
        return False


def save_address_to_wallet(cli_instance, name: str, address: str) -> bool:
    if not name:
        return False
    
    target = cli_instance.wallets_dir / f"{name}.json"
    if not target.exists():
        return False
    
    try:
        with open(target, 'r') as f:
            data = json.load(f)
        data["current_address"] = address
        with open(target, 'w') as f:
            json.dump(data, f, indent=2)
        return True
    except:
        return False