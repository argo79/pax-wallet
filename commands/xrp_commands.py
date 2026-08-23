#!/usr/bin/env python3
"""
commands/xrp_commands.py - Comandi per XRP (XRPL)
Include sia funzioni CLI (stampa) sia funzioni direct per il backend.
"""

import logging
import json
import time
from typing import Optional, Dict, Any, List, Tuple
from datetime import datetime

logger = logging.getLogger(__name__)

# Import condizionale per xrpl-py
try:
    from xrpl.account import get_balance
    from xrpl.models.transactions import Payment, Memo, TrustSet
    from xrpl.transaction import autofill, sign, submit_and_wait, autofill_and_sign
    from xrpl.clients import JsonRpcClient
    from xrpl.models.amounts import IssuedCurrencyAmount
    from xrpl.wallet import Wallet as XRPWallet
    from xrpl.constants import CryptoAlgorithm
    from xrpl.models.requests import AccountTx, AccountInfo, AccountLines
    from xrpl.models.response import ResponseStatus
    XRP_AVAILABLE = True
except ImportError as e:
    XRP_AVAILABLE = False
    logger.warning(f"⚠️ xrpl-py non installato. I comandi XRP non saranno disponibili: {e}")

    # Classi placeholder per evitare errori di import
    class XRPWallet: pass
    class CryptoAlgorithm: pass
    class Payment: pass
    class Memo: pass
    class TrustSet: pass
    class IssuedCurrencyAmount: pass
    class JsonRpcClient: pass
    class AccountTx: pass
    class AccountInfo: pass
    class AccountLines: pass
    class ResponseStatus: pass


def _check_xrp_available() -> bool:
    if not XRP_AVAILABLE:
        print("❌ xrpl-py non installato!")
        print("   Installa con: pip install xrpl-py")
        return False
    return True


def _get_manager(cli_instance):
    """Ottiene il manager dal CLI (supporta sia vecchio che nuovo)"""
    if hasattr(cli_instance, 'wallet') and cli_instance.wallet:
        return cli_instance.wallet._xrp_manager
    if hasattr(cli_instance, 'manager'):
        return cli_instance.manager
    if hasattr(cli_instance, 'backend') and hasattr(cli_instance.backend, 'wallet'):
        return cli_instance.backend.wallet._xrp_manager
    return None


def _get_client(network: str = "testnet") -> Optional[JsonRpcClient]:
    """Restituisce il client XRP per il network specificato."""
    if not _check_xrp_available():
        return None
    urls = {
        "mainnet": "https://s1.ripple.com:51234/",
        "testnet": "https://s.altnet.rippletest.net:51234/",
        "devnet": "https://s.devnet.rippletest.net:51234/"
    }
    return JsonRpcClient(urls.get(network, urls["testnet"]))


def _get_wallet_from_manager(manager):
    """Ottiene il wallet XRP dal manager (supporta diversi seed_type)."""
    if not _check_xrp_available():
        return None

    seed_type = manager.seed_type

    if seed_type in ["bip39", "private_key"]:
        private_key_hex = manager.base_private.hex() if manager.base_private else None
        if not private_key_hex:
            raise ValueError("Nessuna private key disponibile")
        # ✅ USA IL METODO CORRETTO CON _standard
        public_key_hex, address = manager._private_key_to_keypair_standard(private_key_hex)
        return XRPWallet(
            public_key=public_key_hex,
            private_key=private_key_hex,
            algorithm=CryptoAlgorithm.SECP256K1
        )
    else:
        # Per XRP seed e altri tipi
        return manager.get_wallet()

def currency_code(asset: str) -> str:
    """Converte un asset in currency code XRP."""
    if len(asset) == 3:
        return asset
    return asset.encode('utf-8').hex().upper().ljust(40, '0')

# ============================================================
# FUNZIONI DIRECT (per il backend)
# ============================================================

def get_balance_direct(manager) -> Dict[str, Any]:
    """Restituisce saldo XRP in dizionario."""
    if not _check_xrp_available():
        return {"success": False, "balance": 0, "message": "xrpl-py non installato"}

    try:
        address = manager.get_address()
        client = _get_client(manager.network)
        if not client:
            return {"success": False, "balance": 0, "message": "Impossibile connettersi al client XRPL"}

        balance_drops = get_balance(address, client)
        balance = int(balance_drops) / 1_000_000 if isinstance(balance_drops, str) else balance_drops / 1_000_000
        return {"success": True, "balance": balance, "crypto": "XRP", "message": "OK"}
    except Exception as e:
        return {"success": False, "balance": 0, "message": str(e)}


def get_history_direct(manager, limit: int = 10) -> Dict[str, Any]:
    """Restituisce storico transazioni XRP in dizionario."""
    if not _check_xrp_available():
        return {"success": False, "transactions": [], "count": 0, "message": "xrpl-py non installato"}

    try:
        address = manager.get_address()
        client = _get_client(manager.network)
        if not client:
            return {"success": False, "transactions": [], "count": 0, "message": "Impossibile connettersi al client XRPL"}

        request = AccountTx(
            account=address,
            ledger_index_min=-1,
            ledger_index_max=-1,
            limit=limit,
            forward=False
        )
        response = client.request(request)

        if response.status != ResponseStatus.SUCCESS:
            return {"success": False, "transactions": [], "count": 0, "message": str(response.status)}

        transactions = response.result.get("transactions", [])
        return {
            "success": True,
            "transactions": transactions,
            "count": len(transactions),
            "address": address,
            "network": manager.network,
            "crypto": "XRP",
            "message": "OK"
        }
    except Exception as e:
        return {"success": False, "transactions": [], "count": 0, "message": str(e)}


def send_xrp_direct(manager, to_address: str, amount: float, memo: str = "",
                    destination_tag: int = None) -> Dict[str, Any]:
    """
    Invia XRP direttamente via Internet.
    Ritorna dizionario con success, tx_hash, message.
    """
    if not _check_xrp_available():
        return {"success": False, "tx_hash": "", "message": "xrpl-py non installato"}

    try:
        wallet = _get_wallet_from_manager(manager)
        if not wallet:
            return {"success": False, "tx_hash": "", "message": "Impossibile ottenere il wallet"}

        client = _get_client(manager.network)
        if not client:
            return {"success": False, "tx_hash": "", "message": "Impossibile connettersi al client XRPL"}

        source_address = wallet.classic_address
        balance_drops = get_balance(source_address, client)
        balance_xrp = int(balance_drops) / 1_000_000 if isinstance(balance_drops, str) else balance_drops / 1_000_000

        if balance_xrp < amount:
            return {"success": False, "tx_hash": "", "message": f"Saldo insufficiente: {balance_xrp:.6f} XRP"}

        amount_drops = str(int(amount * 1_000_000))
        payment_params = {
            "account": source_address,
            "amount": amount_drops,
            "destination": to_address
        }
        if memo:
            memo_hex = memo.encode('utf-8').hex()
            if len(memo_hex) % 2 != 0:
                memo_hex = '0' + memo_hex
            payment_params["memos"] = [Memo(memo_data=memo_hex)]
        if destination_tag is not None:
            payment_params["destination_tag"] = destination_tag

        payment = Payment(**payment_params)
        tx = autofill(payment, client)
        signed_tx = sign(tx, wallet)
        response = submit_and_wait(signed_tx, client)

        tx_hash = response.result.get("hash", "unknown")
        result_code = response.result.get('meta', {}).get('TransactionResult')

        if result_code == "tesSUCCESS":
            return {"success": True, "tx_hash": tx_hash, "message": "Pagamento inviato con successo!"}
        else:
            return {"success": False, "tx_hash": tx_hash, "message": f"Transazione fallita: {result_code}"}

    except Exception as e:
        return {"success": False, "tx_hash": "", "message": str(e)}


def get_trustlines_direct(manager) -> Dict[str, Any]:
    """Restituisce lista trustline XRP in dizionario."""
    if not _check_xrp_available():
        return {"success": False, "trustlines": [], "count": 0, "message": "xrpl-py non installato"}

    try:
        address = manager.get_address()
        client = _get_client(manager.network)
        if not client:
            return {"success": False, "trustlines": [], "count": 0, "message": "Impossibile connettersi al client XRPL"}

        request = AccountLines(account=address, limit=200)
        response = client.request(request)
        lines = response.result.get("lines", [])
        return {
            "success": True,
            "trustlines": lines,
            "count": len(lines),
            "message": "OK"
        }
    except Exception as e:
        return {"success": False, "trustlines": [], "count": 0, "message": str(e)}


def create_trustline_direct(manager, asset: str, issuer: str, limit: float = 0) -> Dict[str, Any]:
    """Crea/modifica trustline XRP direttamente."""
    if not _check_xrp_available():
        return {"success": False, "message": "xrpl-py non installato"}

    try:
        wallet = _get_wallet_from_manager(manager)
        if not wallet:
            return {"success": False, "message": "Impossibile ottenere il wallet"}

        client = _get_client(manager.network)
        if not client:
            return {"success": False, "message": "Impossibile connettersi al client XRPL"}

        if len(asset) == 3:
            currency = asset
        else:
            currency_hex = asset.encode('utf-8').hex().upper()
            currency = currency_hex.ljust(40, '0')

        trustline = TrustSet(
            account=wallet.classic_address,
            limit_amount=IssuedCurrencyAmount(
                currency=currency,
                issuer=issuer,
                value=str(limit) if limit > 0 else "0"
            ),
            flags=0
        )

        tx = autofill(trustline, client)
        signed_tx = sign(tx, wallet)
        response = submit_and_wait(signed_tx, client)

        tx_hash = response.result.get("hash", "unknown")
        result_code = response.result.get('meta', {}).get('TransactionResult')

        if result_code == "tesSUCCESS":
            return {"success": True, "hash": tx_hash, "message": "Trustline creata/modificata"}
        else:
            return {"success": False, "message": f"Transazione fallita: {result_code}"}

    except Exception as e:
        return {"success": False, "message": str(e)}


def remove_trustline_direct(manager, asset: str, issuer: str) -> Dict[str, Any]:
    """Rimuove trustline XRP direttamente."""
    if not _check_xrp_available():
        return {"success": False, "message": "xrpl-py non installato"}

    try:
        wallet = _get_wallet_from_manager(manager)
        if not wallet:
            return {"success": False, "message": "Impossibile ottenere il wallet"}

        client = _get_client(manager.network)
        if not client:
            return {"success": False, "message": "Impossibile connettersi al client XRPL"}

        if len(asset) == 3:
            currency = asset
        else:
            currency_hex = asset.encode('utf-8').hex().upper()
            currency = currency_hex.ljust(40, '0')

        trustline = TrustSet(
            account=wallet.classic_address,
            limit_amount=IssuedCurrencyAmount(
                currency=currency,
                issuer=issuer,
                value="0"
            ),
            flags=0x00020000  # tfClearTrustLine
        )

        tx = autofill(trustline, client)
        signed_tx = sign(tx, wallet)
        response = submit_and_wait(signed_tx, client)

        tx_hash = response.result.get("hash", "unknown")
        result_code = response.result.get('meta', {}).get('TransactionResult')

        if result_code == "tesSUCCESS":
            return {"success": True, "hash": tx_hash, "message": "Trustline rimossa"}
        else:
            return {"success": False, "message": f"Transazione fallita: {result_code}"}

    except Exception as e:
        return {"success": False, "message": str(e)}


def prepare_xrp_payment_blob(manager, to_address: str, amount: float, memo: str = "",
                             destination_tag: int = None) -> Dict[str, Any]:
    """
    Prepara e firma una transazione XRP Payment, restituendo il blob.
    Da usare per l'invio via Reticulum.
    """
    if not _check_xrp_available():
        return {"success": False, "tx_blob": "", "message": "xrpl-py non installato"}

    try:
        wallet = _get_wallet_from_manager(manager)
        if not wallet:
            return {"success": False, "tx_blob": "", "message": "Impossibile ottenere il wallet"}

        client = _get_client(manager.network)
        if not client:
            return {"success": False, "tx_blob": "", "message": "Impossibile connettersi al client XRPL"}

        source_address = wallet.classic_address
        amount_drops = str(int(amount * 1_000_000))
        payment_params = {
            "account": source_address,
            "amount": amount_drops,
            "destination": to_address
        }
        if memo:
            memo_hex = memo.encode('utf-8').hex()
            if len(memo_hex) % 2 != 0:
                memo_hex = '0' + memo_hex
            payment_params["memos"] = [Memo(memo_data=memo_hex)]
        if destination_tag is not None:
            payment_params["destination_tag"] = destination_tag

        payment = Payment(**payment_params)
        signed_tx = autofill_and_sign(payment, client, wallet)
        tx_blob = signed_tx.blob()  # Corretto per xrpl-py 5.1.0
        return {"success": True, "tx_blob": tx_blob, "message": "Blob preparato"}
    except Exception as e:
        return {"success": False, "tx_blob": "", "message": str(e)}


def prepare_trustset_blob(manager, asset: str, issuer: str, flags: int,
                          limit_value: str = "1000000000", sequence: int = None) -> Dict[str, Any]:
    """
    Prepara e firma una transazione TrustSet, restituendo il blob.
    Da usare per l'invio via Reticulum.
    Se sequence è None, viene usato 0 (placeholder), ma il chiamante deve fornirla.
    """
    if not _check_xrp_available():
        return {"success": False, "tx_blob": "", "message": "xrpl-py non installato"}

    try:
        wallet = _get_wallet_from_manager(manager)
        if not wallet:
            return {"success": False, "tx_blob": "", "message": "Impossibile ottenere il wallet"}

        if len(asset) == 3:
            currency = asset
        else:
            currency_hex = asset.encode('utf-8').hex().upper()
            currency = currency_hex.ljust(40, '0')

        trust_set = TrustSet(
            account=wallet.classic_address,
            sequence=sequence if sequence is not None else 0,
            fee="10",
            flags=flags,
            limit_amount={
                "currency": currency,
                "issuer": issuer,
                "value": limit_value
            }
        )
        signed = sign(trust_set, wallet)
        tx_blob = signed.blob()
        return {"success": True, "tx_blob": tx_blob, "message": "Blob TrustSet preparato"}
    except Exception as e:
        return {"success": False, "tx_blob": "", "message": str(e)}


# ============================================================
# FUNZIONI CLI (originali)
# ============================================================

def send_xrp(cli_instance, args):
    """
    Invia XRP (XRPL) con supporto memo.
    Uso: send_xrp <destinatario> <importo> [memo]
    """
    if not _check_xrp_available():
        return

    manager = _get_manager(cli_instance)
    if not manager or not manager.is_loaded():
        print("❌ Nessun wallet caricato!")
        return

    if not args or len(args) < 2:
        print("❌ Specifica destinatario e importo.")
        print("Esempio: send_xrp r... 10 'memo opzionale'")
        return

    destination = args[0]

    try:
        amount = float(args[1])
        if amount <= 0:
            print("❌ L'importo deve essere maggiore di 0")
            return
    except ValueError:
        print("❌ Importo non valido.")
        return

    memo_text = ""
    if len(args) > 2:
        memo_text = " ".join(args[2:])

    try:
        wallet = _get_wallet_from_manager(manager)
        if not wallet:
            print("❌ Impossibile ottenere il wallet")
            return

        client = _get_client(manager.network)
        if not client:
            return

        source_address = wallet.classic_address

        balance_drops = get_balance(source_address, client)
        balance_xrp = int(balance_drops) / 1_000_000 if isinstance(balance_drops, str) else balance_drops / 1_000_000

        if balance_xrp < amount:
            print(f"❌ Saldo insufficiente: {balance_xrp:.6f} XRP")
            return

        amount_drops = str(int(amount * 1_000_000))
        payment_params = {
            "account": source_address,
            "amount": amount_drops,
            "destination": destination
        }
        if memo_text:
            memo_hex = memo_text.encode('utf-8').hex()
            if len(memo_hex) % 2 != 0:
                memo_hex = '0' + memo_hex
            payment_params["memos"] = [Memo(memo_data=memo_hex)]

        payment = Payment(**payment_params)
        tx = autofill(payment, client)
        signed_tx = sign(tx, wallet)
        response = submit_and_wait(signed_tx, client)

        tx_hash = response.result.get("hash", "unknown")
        result_code = response.result.get('meta', {}).get('TransactionResult')

        if result_code == "tesSUCCESS":
            print(f"\n✅ TRANSAZIONE INVIATA!")
            print("=" * 60)
            print(f"Hash:   {tx_hash}")
            print(f"Da:     {source_address}")
            print(f"A:      {destination}")
            print(f"Importo: {amount:.6f} XRP")
            if memo_text:
                print(f"📝 Memo: {memo_text}")
            print("=" * 60)

            if manager.network == "mainnet":
                explorer = f"https://xrpscan.com/tx/{tx_hash}"
            else:
                explorer = f"https://testnet.xrpl.org/transactions/{tx_hash}"
            print(f"🔗 {explorer}")
        else:
            print(f"❌ Transazione fallita: {result_code}")

    except Exception as e:
        print(f"❌ Errore: {e}")
        logger.error(f"Errore invio XRP: {e}", exc_info=True)


def history_xrp(cli_instance, args):
    """
    Storico transazioni per XRP (XRPL).
    Uso: history_xrp [--limit N] [--json]
    """
    if not _check_xrp_available():
        return

    manager = _get_manager(cli_instance)
    if not manager or not manager.is_loaded():
        print("❌ Nessun wallet caricato!")
        return

    limit = 10
    json_output = False

    clean_args = []
    i = 0
    while i < len(args):
        if args[i] == "--limit" or args[i] == "-l":
            if i + 1 < len(args) and args[i + 1].isdigit():
                limit = int(args[i + 1])
                if limit > 200:
                    print("⚠️  Limite massimo 200 transazioni")
                    limit = 200
                i += 2
                continue
            else:
                i += 1
                continue
        elif args[i] == "--json":
            json_output = True
            i += 1
            continue
        clean_args.append(args[i])
        i += 1

    try:
        address = manager.get_address()
        client = _get_client(manager.network)
        if not client:
            return

        wallet_name = "nessun wallet"
        if hasattr(cli_instance, '_get_active_wallet_name'):
            wallet_name = cli_instance._get_active_wallet_name() or "nessun wallet"

        print(f"\n📜 STORICO TRANSAZIONI XRP")
        print("=" * 80)
        print(f"Wallet:    {wallet_name}")
        print(f"Indirizzo: {address}")
        print(f"Rete:      {manager.network.upper()}")
        print(f"Limite:    {limit} transazioni")
        print("=" * 80)

        request = AccountTx(
            account=address,
            ledger_index_min=-1,
            ledger_index_max=-1,
            limit=limit,
            forward=False
        )
        response = client.request(request)

        if response.status != ResponseStatus.SUCCESS:
            print(f"❌ Errore: {response.status}")
            return

        transactions = response.result.get("transactions", [])

        if not transactions:
            print("❌ Nessuna transazione trovata.")
            return

        if json_output:
            print(json.dumps(transactions, indent=2, default=str))
            return

        print("\n┌────┬─────────────────────┬────────────┬──────────────────┬────────────┬──────────────────────────────────────────────────┬────────────────────┐")
        print("│ #  │ Data/Ora            │ Tipo       │ Importo          │ Fee        │ Da/A                                              │ Memo               │")
        print("├────┼─────────────────────┼────────────┼──────────────────┼────────────┼──────────────────────────────────────────────────┼────────────────────┤")

        for idx, tx_data in enumerate(transactions[:limit], 1):
            tx = tx_data.get("tx_json", {})
            if not tx:
                continue

            tx_type = tx.get("TransactionType", "Unknown")

            date_str = ""
            if "date" in tx:
                try:
                    ledger_time = tx.get("date", 0)
                    if ledger_time:
                        date_obj = datetime.fromtimestamp(ledger_time + 946684800)
                        date_str = date_obj.strftime("%Y-%m-%d %H:%M:%S")
                except:
                    pass

            fee_drops = tx.get("Fee", "0")
            try:
                fee_xrp = int(fee_drops) / 1_000_000
                fee_str = f"{fee_xrp:.6f}".rstrip('0').rstrip('.')
                if not fee_str or fee_str == "":
                    fee_str = "0"
            except:
                fee_str = fee_drops

            if tx_type == "Payment":
                amount = tx.get("Amount", tx.get("DeliverMax", "0"))

                if isinstance(amount, dict):
                    token_value = amount.get('value', '0')
                    token_currency = amount.get('currency', '???')

                    if len(token_currency) > 3:
                        try:
                            bytes_data = bytes.fromhex(token_currency)
                            while bytes_data and bytes_data[-1] == 0:
                                bytes_data = bytes_data[:-1]
                            decoded = bytes_data.decode('utf-8', errors='ignore').strip()
                            if decoded and all(32 <= ord(c) <= 126 for c in decoded):
                                token_currency = decoded
                        except:
                            pass

                    try:
                        val_float = float(token_value)
                        amount_str = f"{val_float:.6f}".rstrip('0').rstrip('.')
                        if not amount_str:
                            amount_str = "0"
                        amount_str += f" {token_currency}"
                    except:
                        amount_str = f"{token_value[:8]} {token_currency}"
                else:
                    try:
                        amount_xrp = int(amount) / 1_000_000
                        amount_str = f"{amount_xrp:.6f}".rstrip('0').rstrip('.')
                        if not amount_str:
                            amount_str = "0"
                        amount_str += " XRP"
                    except:
                        amount_str = f"{amount} drops"

                sender = tx.get("Account", "unknown")
                destination = tx.get("Destination", "unknown")

                if destination == address:
                    direction = "RICEVUTO"
                    da_a = f"Da: {sender}"
                elif sender == address:
                    direction = "INVIATO"
                    da_a = f"A: {destination}"
                else:
                    direction = "ALTRO"
                    da_a = f"{sender} → {destination}"

                memo_display = ""
                memos = tx.get("Memos", [])
                if memos:
                    try:
                        memo_dict = memos[0].get("Memo", {})
                        memo_data = memo_dict.get("MemoData", "")
                        if memo_data:
                            try:
                                memo_bytes = bytes.fromhex(memo_data)
                                memo_text = memo_bytes.decode('utf-8', errors='ignore')[:30]
                            except:
                                try:
                                    import base64
                                    while len(memo_data) % 4 != 0:
                                        memo_data += '='
                                    memo_bytes = base64.b64decode(memo_data)
                                    memo_text = memo_bytes.decode('utf-8', errors='ignore')[:30]
                                except:
                                    memo_text = memo_data[:30]

                            if memo_text:
                                memo_clean = ''.join(c for c in memo_text if c.isprintable() or c == ' ')
                                if memo_clean.strip():
                                    memo_display = memo_clean[:30]
                    except:
                        pass

                da_a_display = da_a[:48] + "..." if len(da_a) > 48 else da_a
                memo_display = memo_display[:18] + "..." if len(memo_display) > 18 else memo_display

                print(f"│ {idx:<2} │ {date_str[:19]:<19} │ {direction:<10} │ {amount_str:<16} │ {fee_str:<10} │ {da_a_display:<48} │ {memo_display:<18} │")
            else:
                print(f"│ {idx:<2} │ {date_str[:19]:<19} │ {tx_type:<10} │ {'':<16} │ {fee_str:<10} │ {'':<48} │ {'':<18} │")

        print("└────┴─────────────────────┴────────────┴──────────────────┴────────────┴──────────────────────────────────────────────────┴────────────────────┘")
        print(f"Totale: {len(transactions)} transazioni mostrate")

        if manager.network == "mainnet":
            explorer = f"https://xrpscan.com/account/{address}"
        else:
            explorer = f"https://testnet.xrpl.org/accounts/{address}"
        print(f"\n🔗 Visualizza tutto: {explorer}")

    except Exception as e:
        print(f"❌ Errore: {e}")
        logger.error(f"Errore storico XRP: {e}", exc_info=True)


def info_xrp(cli_instance, args):
    """
    Info wallet per XRP (XRPL).
    Uso: info_xrp [--show-private]
    """
    if not _check_xrp_available():
        return

    manager = _get_manager(cli_instance)
    if not manager or not manager.is_loaded():
        print("❌ Nessun wallet caricato!")
        return

    show_private = "--show-private" in args

    try:
        address = manager.get_address()
        wallet = _get_wallet_from_manager(manager)

        wallet_name = "nessun wallet"
        if hasattr(cli_instance, '_get_active_wallet_name'):
            wallet_name = cli_instance._get_active_wallet_name() or "nessun wallet"

        print("\n📋 INFO WALLET XRP")
        print("=" * 60)
        print(f"Wallet:    {wallet_name}")
        print(f"Rete:      {manager.network.upper()}")
        print(f"Crypto:    XRP")
        print(f"Seed Type: {manager.seed_type}")
        print(f"🏠 Indirizzo: {address}")

        try:
            client = _get_client(manager.network)
            if client:
                balance_drops = get_balance(address, client)
                balance = int(balance_drops) / 1_000_000 if isinstance(balance_drops, str) else balance_drops / 1_000_000
                print(f"💰 Saldo:   {balance:.6f} XRP")
        except Exception as e:
            print(f"💰 Saldo:   ❌ {e}")

        if wallet:
            print(f"📤 Public Key: {wallet.public_key}")

        if show_private and wallet:
            print(f"🔐 Private Key: {wallet.private_key}")

        info = manager.get_seed_info()
        if info.get('seed_type') == 'bip39':
            print(f"Parole: {info.get('word_count')}")
            if show_private:
                print(f"Frase: {info.get('seed_phrase')}")
                if info.get('passphrase'):
                    print(f"🔐 Passphrase: {info.get('passphrase')}")
        elif info.get('seed_type') == 'xrp_seed':
            if show_private:
                print(f"Seed XRP: {info.get('seed_xrp')}")
        elif info.get('seed_type') == 'numbers':
            if show_private:
                print(f"Secret Numbers: {info.get('formatted')}")

        derived = manager.list_derived()
        if derived:
            print(f"\n📂 Wallet derivati: {len(derived)}")
            for w in derived[:5]:
                print(f"   - {w.get('address', 'N/A')} ({w.get('keyword', 'default')}:{w.get('index', 0)})")

        print("\n" + "=" * 60)

    except Exception as e:
        print(f"❌ Errore: {e}")
        logger.error(f"Errore info XRP: {e}", exc_info=True)


def fund_testnet_xrp(cli_instance):
    """
    Faucet per XRP Testnet.
    NOTA: XRP non ha un faucet API automatico come Stellar.
    Usa https://xrpl.org/resources/dev-tools/xrp-faucet.html
    """
    if not _check_xrp_available():
        return

    manager = _get_manager(cli_instance)
    if not manager or not manager.is_loaded():
        print("❌ Nessun wallet caricato!")
        return

    if manager.network != "testnet":
        print("❌ Il faucet XRP funziona SOLO su TESTNET!")
        return

    try:
        address = manager.get_address()
        if not address:
            print("❌ Nessun wallet caricato. Crea un wallet prima.")
            return

        print(f"\n💰 FAUCET XRP - RICHIESTA XRP DI TEST")
        print("=" * 60)
        print(f"📤 Richiesta per: {address}")
        print()
        print("⚠️  XRP non ha un faucet API automatico.")
        print("   Usa il faucet manuale:")
        print(f"   🔗 https://xrpl.org/resources/dev-tools/xrp-faucet.html?account={address}")
        print()
        print("   Oppure per testnet:")
        print(f"   🔗 https://testnet.xrpl.org/accounts/{address}")

        try:
            import requests
            response = requests.get(
                f"https://faucet.xrpl.org/accounts/{address}",
                timeout=30
            )
            if response.status_code == 200:
                print("\n✅ XRP DI TEST RICEVUTI!")
                client = _get_client(manager.network)
                if client:
                    balance_drops = get_balance(address, client)
                    balance = int(balance_drops) / 1_000_000 if isinstance(balance_drops, str) else balance_drops / 1_000_000
                    print(f"💰 Nuovo saldo: {balance:.6f} XRP")
            else:
                print(f"\n⚠️  Non è stato possibile usare il faucet automatico.")
                print("   Usa il link manuale sopra.")
        except:
            pass

    except Exception as e:
        print(f"❌ Errore: {e}")
        logger.error(f"Errore faucet XRP: {e}", exc_info=True)


def trustline_xrp(cli_instance, args):
    """
    Gestione trustline per XRP.
    Uso: trustline_xrp [list|create|remove] [asset] [issuer] [limit]
    """
    if not _check_xrp_available():
        return

    manager = _get_manager(cli_instance)
    if not manager or not manager.is_loaded():
        print("❌ Nessun wallet caricato!")
        return

    if not args or args[0] == "list":
        try:
            address = manager.get_address()
            print("\n🔗 TRUSTLINE XRP")
            print("=" * 60)
            print("⚠️  Per vedere le trustline, usa un explorer:")
            if manager.network == "mainnet":
                print(f"   🔗 https://xrpscan.com/account/{address}/trustlines")
            else:
                print(f"   🔗 https://testnet.xrpl.org/accounts/{address}/trustlines")
            print("=" * 60)
        except Exception as e:
            print(f"❌ Errore: {e}")

    elif args[0] == "create":
        if len(args) < 4:
            print("❌ Uso: trustline_xrp create <asset> <issuer> <limit>")
            return

        asset = args[1]
        issuer = args[2]
        try:
            limit = float(args[3])
        except ValueError:
            print("❌ Limite non valido")
            return

        try:
            wallet = _get_wallet_from_manager(manager)
            if not wallet:
                return

            client = _get_client(manager.network)
            if not client:
                return

            if len(asset) == 3:
                currency = asset
            else:
                currency_hex = asset.encode('utf-8').hex().upper()
                currency = currency_hex.ljust(40, '0')

            trustline = TrustSet(
                account=wallet.classic_address,
                limit_amount=IssuedCurrencyAmount(
                    currency=currency,
                    issuer=issuer,
                    value=str(limit) if limit > 0 else "0"
                ),
                flags=0
            )

            tx = autofill(trustline, client)
            signed_tx = sign(tx, wallet)
            response = submit_and_wait(signed_tx, client)

            tx_hash = response.result.get("hash", "unknown")
            result_code = response.result.get('meta', {}).get('TransactionResult')

            if result_code == "tesSUCCESS":
                print(f"\n✅ Trustline creata per {asset}!")
                print(f"Hash: {tx_hash}")
                if manager.network == "mainnet":
                    print(f"🔗 https://xrpscan.com/tx/{tx_hash}")
                else:
                    print(f"🔗 https://testnet.xrpl.org/transactions/{tx_hash}")
            else:
                print(f"❌ Transazione fallita: {result_code}")

        except Exception as e:
            print(f"❌ Errore: {e}")

    elif args[0] == "remove":
        if len(args) < 3:
            print("❌ Uso: trustline_xrp remove <asset> <issuer>")
            return

        asset = args[1]
        issuer = args[2]

        try:
            wallet = _get_wallet_from_manager(manager)
            if not wallet:
                return

            client = _get_client(manager.network)
            if not client:
                return

            if len(asset) == 3:
                currency = asset
            else:
                currency_hex = asset.encode('utf-8').hex().upper()
                currency = currency_hex.ljust(40, '0')

            trustline = TrustSet(
                account=wallet.classic_address,
                limit_amount=IssuedCurrencyAmount(
                    currency=currency,
                    issuer=issuer,
                    value="0"
                ),
                flags=0x00020000  # tfClearTrustLine
            )

            tx = autofill(trustline, client)
            signed_tx = sign(tx, wallet)
            response = submit_and_wait(signed_tx, client)

            tx_hash = response.result.get("hash", "unknown")
            result_code = response.result.get('meta', {}).get('TransactionResult')

            if result_code == "tesSUCCESS":
                print(f"\n✅ Trustline rimossa per {asset}!")
                print(f"Hash: {tx_hash}")
            else:
                print(f"❌ Transazione fallita: {result_code}")

        except Exception as e:
            print(f"❌ Errore: {e}")

    else:
        print("❌ Comando non riconosciuto.")
        print("Uso: trustline_xrp [list|create|remove] [asset] [issuer] [limit]")


def send_token_xrp(cli_instance, args):
    """
    Invia token (issued currency) su XRP.
    Uso: send_token_xrp <destinatario> <token> <importo> <issuer> [destination_tag]
    """
    if not _check_xrp_available():
        return

    manager = _get_manager(cli_instance)
    if not manager or not manager.is_loaded():
        print("❌ Nessun wallet caricato!")
        return

    if len(args) < 4:
        print("❌ Uso: send_token_xrp <destinatario> <token> <importo> <issuer> [destination_tag]")
        return

    destination = args[0]
    token = args[1]
    try:
        amount = float(args[2])
    except ValueError:
        print("❌ Importo non valido")
        return
    issuer = args[3]
    destination_tag = None
    if len(args) > 4:
        try:
            destination_tag = int(args[4])
        except ValueError:
            pass

    try:
        wallet = _get_wallet_from_manager(manager)
        if not wallet:
            return

        client = _get_client(manager.network)
        if not client:
            return

        if len(token) == 3:
            currency = token
        else:
            currency_hex = token.encode('utf-8').hex().upper()
            currency = currency_hex.ljust(40, '0')

        amount_obj = IssuedCurrencyAmount(currency=currency, issuer=issuer, value=str(amount))

        payment_params = {
            "account": wallet.classic_address,
            "destination": destination,
            "amount": amount_obj
        }
        if destination_tag is not None:
            payment_params["destination_tag"] = destination_tag

        payment = Payment(**payment_params)
        signed_tx = autofill_and_sign(payment, client, wallet)
        response = submit_and_wait(signed_tx, client)

        tx_hash = response.result.get("hash", "unknown")
        result_code = response.result.get('meta', {}).get('TransactionResult')

        if result_code == "tesSUCCESS":
            print(f"\n✅ {amount} {token} inviati!")
            print(f"Hash: {tx_hash}")
            if destination_tag is not None:
                print(f"Destination Tag: {destination_tag}")
            if manager.network == "mainnet":
                print(f"🔗 https://xrpscan.com/tx/{tx_hash}")
            else:
                print(f"🔗 https://testnet.xrpl.org/transactions/{tx_hash}")
        else:
            print(f"❌ Transazione fallita: {result_code}")

    except Exception as e:
        print(f"❌ Errore: {e}")
        logger.error(f"Errore invio token XRP: {e}", exc_info=True)

def send_token_direct(manager, to_address: str, token: str, amount: float,
                      issuer: str = None, destination_tag: int = None) -> Dict[str, Any]:
    """
    Invia token (issued currency) su XRP direttamente via Internet.
    Ritorna un dizionario con success, tx_hash, message.
    """
    if not _check_xrp_available():
        return {"success": False, "tx_hash": "", "message": "xrpl-py non installato"}

    try:
        wallet = _get_wallet_from_manager(manager)
        if not wallet:
            return {"success": False, "tx_hash": "", "message": "Impossibile ottenere il wallet"}

        client = _get_client(manager.network)
        if not client:
            return {"success": False, "tx_hash": "", "message": "Impossibile connettersi al client XRPL"}

        if not issuer:
            issuer = wallet.classic_address

        # Prepara il currency code
        if len(token) == 3:
            currency = token
        else:
            currency_hex = token.encode('utf-8').hex().upper()
            currency = currency_hex.ljust(40, '0')

        amount_obj = IssuedCurrencyAmount(
            currency=currency,
            issuer=issuer,
            value=str(amount)
        )

        payment_params = {
            "account": wallet.classic_address,
            "destination": to_address,
            "amount": amount_obj
        }
        if destination_tag is not None:
            payment_params["destination_tag"] = destination_tag

        payment = Payment(**payment_params)
        signed_tx = autofill_and_sign(payment, client, wallet)
        response = submit_and_wait(signed_tx, client)

        tx_hash = response.result.get("hash", "unknown")
        result_code = response.result.get("meta", {}).get("TransactionResult")

        if result_code == "tesSUCCESS":
            return {"success": True, "tx_hash": tx_hash, "message": f"{amount} {token} sent"}
        else:
            return {"success": False, "tx_hash": tx_hash, "message": f"Transazione fallita: {result_code}"}

    except Exception as e:
        return {"success": False, "tx_hash": "", "message": str(e)}

def authorize_trustline_direct(manager, asset: str, issuer: str) -> Dict[str, Any]:
    """Autorizza l'emittente a inviarti token (XRP)."""
    if not _check_xrp_available():
        return {"success": False, "message": "xrpl-py non installato"}
    try:
        wallet = _get_wallet_from_manager(manager)
        client = _get_client(manager.network)
        if not wallet or not client:
            return {"success": False, "message": "Impossibile ottenere wallet/client"}
        # Flag tfSetfAuth = 0x00010000
        trust_set = TrustSet(
            account=wallet.classic_address,
            limit_amount=IssuedCurrencyAmount(
                currency=currency_code(asset),
                issuer=issuer,
                value="0"
            ),
            flags=0x00010000
        )
        tx = autofill(trust_set, client)
        signed_tx = sign(tx, wallet)
        response = submit_and_wait(signed_tx, client)
        tx_hash = response.result.get("hash", "unknown")
        result_code = response.result.get('meta', {}).get('TransactionResult')
        if result_code == "tesSUCCESS":
            return {"success": True, "hash": tx_hash, "message": "Autorizzazione completata"}
        else:
            return {"success": False, "message": f"Transazione fallita: {result_code}"}
    except Exception as e:
        return {"success": False, "message": str(e)}


def unauthorize_trustline_direct(manager, asset: str, issuer: str) -> Dict[str, Any]:
    """Revoca l'autorizzazione dell'emittente (XRP)."""
    if not _check_xrp_available():
        return {"success": False, "message": "xrpl-py non installato"}
    try:
        wallet = _get_wallet_from_manager(manager)
        client = _get_client(manager.network)
        if not wallet or not client:
            return {"success": False, "message": "Impossibile ottenere wallet/client"}
        # Flag tfClearAuth = 0x00040000
        trust_set = TrustSet(
            account=wallet.classic_address,
            limit_amount=IssuedCurrencyAmount(
                currency=currency_code(asset),
                issuer=issuer,
                value="0"
            ),
            flags=0x00040000
        )
        tx = autofill(trust_set, client)
        signed_tx = sign(tx, wallet)
        response = submit_and_wait(signed_tx, client)
        tx_hash = response.result.get("hash", "unknown")
        result_code = response.result.get('meta', {}).get('TransactionResult')
        if result_code == "tesSUCCESS":
            return {"success": True, "hash": tx_hash, "message": "Revoca completata"}
        else:
            return {"success": False, "message": f"Transazione fallita: {result_code}"}
    except Exception as e:
        return {"success": False, "message": str(e)}


def set_no_ripple_direct(manager, asset: str, issuer: str) -> Dict[str, Any]:
    """Blocca il rippling (XRP)."""
    if not _check_xrp_available():
        return {"success": False, "message": "xrpl-py non installato"}
    try:
        wallet = _get_wallet_from_manager(manager)
        client = _get_client(manager.network)
        if not wallet or not client:
            return {"success": False, "message": "Impossibile ottenere wallet/client"}
        trust_set = TrustSet(
            account=wallet.classic_address,
            limit_amount=IssuedCurrencyAmount(
                currency=currency_code(asset),
                issuer=issuer,
                value="0"
            ),
            flags=0x00020000  # tfSetNoRipple
        )
        tx = autofill(trust_set, client)
        signed_tx = sign(tx, wallet)
        response = submit_and_wait(signed_tx, client)
        tx_hash = response.result.get("hash", "unknown")
        result_code = response.result.get('meta', {}).get('TransactionResult')
        if result_code == "tesSUCCESS":
            return {"success": True, "hash": tx_hash, "message": "Ripple bloccato"}
        else:
            return {"success": False, "message": f"Transazione fallita: {result_code}"}
    except Exception as e:
        return {"success": False, "message": str(e)}


def clear_no_ripple_direct(manager, asset: str, issuer: str) -> Dict[str, Any]:
    """Permetti il rippling (XRP)."""
    if not _check_xrp_available():
        return {"success": False, "message": "xrpl-py non installato"}
    try:
        wallet = _get_wallet_from_manager(manager)
        client = _get_client(manager.network)
        if not wallet or not client:
            return {"success": False, "message": "Impossibile ottenere wallet/client"}
        trust_set = TrustSet(
            account=wallet.classic_address,
            limit_amount=IssuedCurrencyAmount(
                currency=currency_code(asset),
                issuer=issuer,
                value="0"
            ),
            flags=0x00040000  # tfClearNoRipple
        )
        tx = autofill(trust_set, client)
        signed_tx = sign(tx, wallet)
        response = submit_and_wait(signed_tx, client)
        tx_hash = response.result.get("hash", "unknown")
        result_code = response.result.get('meta', {}).get('TransactionResult')
        if result_code == "tesSUCCESS":
            return {"success": True, "hash": tx_hash, "message": "Ripple permesso"}
        else:
            return {"success": False, "message": f"Transazione fallita: {result_code}"}
    except Exception as e:
        return {"success": False, "message": str(e)}


def modify_trustline_limit_direct(manager, asset: str, issuer: str, new_limit: float) -> Dict[str, Any]:
    """Modifica il limite della trustline (XRP)."""
    if not _check_xrp_available():
        return {"success": False, "message": "xrpl-py non installato"}
    try:
        wallet = _get_wallet_from_manager(manager)
        client = _get_client(manager.network)
        if not wallet or not client:
            return {"success": False, "message": "Impossibile ottenere wallet/client"}
        trust_set = TrustSet(
            account=wallet.classic_address,
            limit_amount=IssuedCurrencyAmount(
                currency=currency_code(asset),
                issuer=issuer,
                value=str(new_limit)
            ),
            flags=0
        )
        tx = autofill(trust_set, client)
        signed_tx = sign(tx, wallet)
        response = submit_and_wait(signed_tx, client)
        tx_hash = response.result.get("hash", "unknown")
        result_code = response.result.get('meta', {}).get('TransactionResult')
        if result_code == "tesSUCCESS":
            return {"success": True, "hash": tx_hash, "message": "Limite modificato"}
        else:
            return {"success": False, "message": f"Transazione fallita: {result_code}"}
    except Exception as e:
        return {"success": False, "message": str(e)}


def freeze_trustline_direct(manager, asset: str, issuer: str) -> Dict[str, Any]:
    """Congela la trustline (XRP)."""
    if not _check_xrp_available():
        return {"success": False, "message": "xrpl-py non installato"}
    try:
        wallet = _get_wallet_from_manager(manager)
        client = _get_client(manager.network)
        if not wallet or not client:
            return {"success": False, "message": "Impossibile ottenere wallet/client"}
        trust_set = TrustSet(
            account=wallet.classic_address,
            limit_amount=IssuedCurrencyAmount(
                currency=currency_code(asset),
                issuer=issuer,
                value="0"
            ),
            flags=0x00100000  # tfSetFreeze
        )
        tx = autofill(trust_set, client)
        signed_tx = sign(tx, wallet)
        response = submit_and_wait(signed_tx, client)
        tx_hash = response.result.get("hash", "unknown")
        result_code = response.result.get('meta', {}).get('TransactionResult')
        if result_code == "tesSUCCESS":
            return {"success": True, "hash": tx_hash, "message": "Trustline congelata"}
        else:
            return {"success": False, "message": f"Transazione fallita: {result_code}"}
    except Exception as e:
        return {"success": False, "message": str(e)}


def unfreeze_trustline_direct(manager, asset: str, issuer: str) -> Dict[str, Any]:
    """Scongela la trustline (XRP)."""
    if not _check_xrp_available():
        return {"success": False, "message": "xrpl-py non installato"}
    try:
        wallet = _get_wallet_from_manager(manager)
        client = _get_client(manager.network)
        if not wallet or not client:
            return {"success": False, "message": "Impossibile ottenere wallet/client"}
        trust_set = TrustSet(
            account=wallet.classic_address,
            limit_amount=IssuedCurrencyAmount(
                currency=currency_code(asset),
                issuer=issuer,
                value="0"
            ),
            flags=0x00200000  # tfClearFreeze
        )
        tx = autofill(trust_set, client)
        signed_tx = sign(tx, wallet)
        response = submit_and_wait(signed_tx, client)
        tx_hash = response.result.get("hash", "unknown")
        result_code = response.result.get('meta', {}).get('TransactionResult')
        if result_code == "tesSUCCESS":
            return {"success": True, "hash": tx_hash, "message": "Trustline scongelata"}
        else:
            return {"success": False, "message": f"Transazione fallita: {result_code}"}
    except Exception as e:
        return {"success": False, "message": str(e)}


def allow_trust_issuer_direct(manager, asset: str, issuer: str, trustor: str) -> Dict[str, Any]:
    """Issuer: autorizza un trustor (AllowTrust) su XRP."""
    if not _check_xrp_available():
        return {"success": False, "message": "xrpl-py non installato"}
    try:
        wallet = _get_wallet_from_manager(manager)
        client = _get_client(manager.network)
        if not wallet or not client:
            return {"success": False, "message": "Impossibile ottenere wallet/client"}
        # AllowTrust per XRP richiede TrustSet con flag tfSetfAuth e autorizzazione account
        # Non esiste un AllowTrust separato su XRP; qui usiamo TrustSet con flag di autorizzazione.
        # (In realtà, AllowTrust è per account issuer e trustor.)
        # Per il nostro caso, facciamo un TrustSet con flag 0x00010000 per l'issuer stesso.
        trust_set = TrustSet(
            account=wallet.classic_address,
            limit_amount=IssuedCurrencyAmount(
                currency=currency_code(asset),
                issuer=issuer,
                value="0"
            ),
            flags=0x00010000
        )
        tx = autofill(trust_set, client)
        signed_tx = sign(tx, wallet)
        response = submit_and_wait(signed_tx, client)
        tx_hash = response.result.get("hash", "unknown")
        result_code = response.result.get('meta', {}).get('TransactionResult')
        if result_code == "tesSUCCESS":
            return {"success": True, "hash": tx_hash, "message": "Trustor autorizzato"}
        else:
            return {"success": False, "message": f"Transazione fallita: {result_code}"}
    except Exception as e:
        return {"success": False, "message": str(e)}


def revoke_trust_issuer_direct(manager, asset: str, issuer: str, trustor: str) -> Dict[str, Any]:
    """Issuer: revoca autorizzazione su XRP (non supportato direttamente)."""
    return {
        "success": False,
        "message": "Su XRP la revoca dell'autorizzazione da parte dell'issuer non è supportata direttamente. Il trustor deve rimuovere la trustline."
    }


def set_issuer_flag_direct(manager, flag_name: str, enable: bool) -> Dict[str, Any]:
    """Imposta/rimuove flag issuer su XRP."""
    if not _check_xrp_available():
        return {"success": False, "message": "xrpl-py non installato"}
    try:
        wallet = _get_wallet_from_manager(manager)
        client = _get_client(manager.network)
        if not wallet or not client:
            return {"success": False, "message": "Impossibile ottenere wallet/client"}
        from xrpl.models.transactions import AccountSet
        from xrpl.models.transactions import AccountSetFlag

        flag_map = {
            "RequireAuth": AccountSetFlag.ASF_REQUIRE_AUTH,
            "RequireDest": AccountSetFlag.ASF_REQUIRE_DEST,
            "DisallowXRP": AccountSetFlag.ASF_DISALLOW_XRP,
        }
        if flag_name not in flag_map:
            return {"success": False, "message": f"Flag non valido: {flag_name}"}
        flag = flag_map[flag_name]
        if enable:
            account_set = AccountSet(account=wallet.classic_address, set_flag=flag)
        else:
            account_set = AccountSet(account=wallet.classic_address, clear_flag=flag)
        tx = autofill(account_set, client)
        signed_tx = sign(tx, wallet)
        response = submit_and_wait(signed_tx, client)
        tx_hash = response.result.get("hash", "unknown")
        result_code = response.result.get('meta', {}).get('TransactionResult')
        if result_code == "tesSUCCESS":
            return {"success": True, "hash": tx_hash, "message": f"Flag {flag_name} {'attivato' if enable else 'disattivato'}"}
        else:
            return {"success": False, "message": f"Transazione fallita: {result_code}"}
    except Exception as e:
        return {"success": False, "message": str(e)}


def get_issuer_flags_direct(manager) -> Dict[str, Any]:
    """Restituisce lo stato dei flag issuer su XRP."""
    if not _check_xrp_available():
        return {"success": False, "message": "xrpl-py non installato"}
    try:
        wallet = _get_wallet_from_manager(manager)
        client = _get_client(manager.network)
        if not wallet or not client:
            return {"success": False, "message": "Impossibile ottenere wallet/client"}
        request = AccountInfo(account=wallet.classic_address, ledger_index="validated")
        response = client.request(request)
        if response.status != "success":
            return {"success": False, "message": f"Errore XRPL: {response.status}"}
        account_data = response.result.get('account_data', {})
        flags = account_data.get('Flags', 0)
        return {
            "success": True,
            "flags": {
                "RequireAuth": bool(flags & 0x00010000),
                "RequireDest": bool(flags & 0x00020000),
                "DisallowXRP": bool(flags & 0x00080000)
            }
        }
    except Exception as e:
        return {"success": False, "message": str(e)}


def get_issuer_info_direct(manager, issuer_address: str) -> Dict[str, Any]:
    """Ottiene informazioni pubbliche su un issuer su XRP."""
    if not _check_xrp_available():
        return {"success": False, "message": "xrpl-py non installato"}
    try:
        client = _get_client(manager.network)
        if not client:
            return {"success": False, "message": "Impossibile connettersi al client XRPL"}
        request = AccountInfo(account=issuer_address, ledger_index="validated")
        response = client.request(request)
        if response.status != "success":
            return {"success": False, "message": f"Errore XRPL: {response.status}"}
        account_data = response.result.get('account_data', {})
        flags = account_data.get('Flags', 0)
        flag_info = {
            "RequireAuth": bool(flags & 0x00010000),
            "RequireDest": bool(flags & 0x00020000),
            "DisallowXRP": bool(flags & 0x00080000),
            "GlobalFreeze": bool(flags & 0x00400000),
            "NoFreeze": bool(flags & 0x00200000),
        }
        return {
            "success": True,
            "issuer": issuer_address,
            "balance_xrp": int(account_data.get('Balance', 0)) / 1_000_000,
            "sequence": account_data.get('Sequence', 0),
            "flags_raw": flags,
            "flags": flag_info,
            "message": "OK"
        }
    except Exception as e:
        return {"success": False, "message": str(e)}


__all__ = [
    # Funzioni CLI
    'send_xrp',
    'history_xrp',
    'info_xrp',
    'fund_testnet_xrp',
    'trustline_xrp',
    'send_token_xrp',
    # Funzioni direct (per il backend)
    'get_balance_direct',
    'get_history_direct',
    'send_xrp_direct',
    'get_trustlines_direct',
    'create_trustline_direct',
    'remove_trustline_direct',
    'prepare_xrp_payment_blob',
    'prepare_trustset_blob',
    'send_token_direct',
    'authorize_trustline_direct',
    'unauthorize_trustline_direct',
    'set_no_ripple_direct',
    'clear_no_ripple_direct',
    'modify_trustline_limit_direct',
    'freeze_trustline_direct',
    'unfreeze_trustline_direct',
    'allow_trust_issuer_direct',
    'revoke_trust_issuer_direct',
    'set_issuer_flag_direct',
    'get_issuer_flags_direct',
    'get_issuer_info_direct',
    # Helper
    'currency_code',
]