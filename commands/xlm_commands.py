#!/usr/bin/env python3
"""
commands/xlm_commands.py - Comandi per XLM (Stellar)
"""

import logging
import requests
import json
from typing import Optional, Dict, Any, List, Tuple
from datetime import datetime

logger = logging.getLogger(__name__)
from utils.constants import STELLAR_BASE_FEE, STELLAR_EXPLORER_URLS, STELLAR_FRIENDBOT_URL, STELLAR_NODE_URLS, STROOPS_PER_XLM

from i18n import N_


def _t(key: str, **params) -> str:
    """Traduzione lazy (rispetta PAX_WALLET_LANG a runtime)."""
    return N_().t(key, **params)

# Import condizionale per stellar_sdk
try:
    from stellar_sdk import Keypair, TransactionBuilder, Network, Asset
    from stellar_sdk.memo import IdMemo, TextMemo
    from stellar_sdk.exceptions import NotFoundError, BadRequestError
    STELLAR_SDK_AVAILABLE = True
except ImportError:
    STELLAR_SDK_AVAILABLE = False
    logger.warning("⚠️ stellar-sdk non installato. I comandi XLM non saranno disponibili.")

    class Keypair: pass
    class TransactionBuilder: pass
    class Network: pass
    class Asset: pass
    class IdMemo: pass
    class TextMemo: pass


def _check_stellar_available() -> bool:
    if not STELLAR_SDK_AVAILABLE:
        print(_t("commands.xlm.check_stellar_available.stellar_sdk_non_installato"))
        print(_t("commands.xlm.check_stellar_available.installa_con_pip_install_stellar_sdk"))
        return False
    return True


def _get_manager(cli_instance):
    """Ottiene il manager dal CLI (supporta sia vecchio che nuovo)"""
    if hasattr(cli_instance, 'wallet') and cli_instance.wallet:
        return cli_instance.wallet._xrp_manager
    if hasattr(cli_instance, 'manager'):
        return cli_instance.manager
    return None


def history_xlm(cli_instance, args):
    """Storico transazioni per XLM (Stellar)"""
    if not _check_stellar_available():
        return
    
    manager = _get_manager(cli_instance)
    if not manager or not manager.is_loaded():
        print(_t("commands.xlm.history_xlm.nessun_wallet_caricato"))
        return

    limit = 50
    json_output = False
    
    clean_args = []
    i = 0
    while i < len(args):
        if args[i] == "--limit" or args[i] == "-l":
            if i + 1 < len(args) and args[i + 1].isdigit():
                limit = int(args[i + 1])
                if limit > 200:
                    print(_t("commands.xlm.history_xlm.limite_massimo_200_transazioni"))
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
        
        wallet_name = "nessun wallet"
        if hasattr(cli_instance, '_get_active_wallet_name'):
            wallet_name = cli_instance._get_active_wallet_name() or "nessun wallet"
        elif hasattr(cli_instance, 'active_wallet_name_file'):
            try:
                if cli_instance.active_wallet_name_file.exists():
                    wallet_name = cli_instance.active_wallet_name_file.read_text().strip() or "nessun wallet"
            except:
                pass

        print(_t("commands.xlm.history_xlm.n_storico_transazioni_xlm"))
        print("=" * 80)
        print(_t("commands.xlm.history_xlm.wallet_wallet_name", wallet_name=wallet_name))
        print(_t("commands.xlm.history_xlm.indirizzo_address", address=address))
        print(_t("commands.xlm.history_xlm.limite_limit_transazioni", limit=limit))
        print("=" * 80)

        if manager.network == "mainnet":
            horizon_url = STELLAR_NODE_URLS["mainnet"]
        else:
            horizon_url = STELLAR_NODE_URLS["testnet"]

        url = f"{horizon_url}/accounts/{address}/transactions?limit={limit}&order=desc"
        logger.info(f"Richiesta Horizon: {url}")
        
        response = requests.get(url, timeout=30)
        
        if response.status_code != 200:
            print(_t("commands.xlm.history_xlm.errore_horizon_response_status_code", arg1=response.status_code))
            print(_t("commands.xlm.history_xlm.response_text_200", arg1=response.text[:200]))
            return
            
        data = response.json()
        transactions = data.get('_embedded', {}).get('records', [])
        
        if not transactions:
            print(_t("commands.xlm.history_xlm.nessuna_transazione_trovata"))
            return

        if json_output:
            print(json.dumps(transactions, indent=2, default=str))
            return

        print(_t("commands.xlm.history_xlm.n"))
        print(_t("commands.xlm.history_xlm.data_ora_tipo_importo_fee_da_a_memo"))
        print(_t("commands.xlm.history_xlm.msg"))

        # Recupera le operazioni in un'unica richiesta (evita N+1)
        ops_by_txn = {}
        try:
            ops_url = (
                f"{horizon_url}/accounts/{address}/operations"
                "?limit=200&order=desc&join=transactions"
            )
            ops_response = requests.get(ops_url, timeout=10)
            if ops_response.status_code == 200:
                for op in ops_response.json().get('_embedded', {}).get('records', []):
                    tx_hash = op.get('transaction_hash') or op.get('transaction', {}).get('hash')
                    if tx_hash:
                        ops_by_txn.setdefault(tx_hash, []).append(op)
        except Exception as e:
            logger.debug(f"Errore recupero operations (batch): {e}")

        for idx, tx in enumerate(transactions[:limit], 1):
            created_at = tx.get('created_at', '')
            date_str = created_at.replace('T', ' ').replace('Z', '')[:19] if created_at else ''
            
            tx_type = tx.get('type', 'unknown')
            
            amount_str = ""
            from_to = ""
            direction = ""
            
            ops = ops_by_txn.get(tx.get('hash'))
            if ops is None:
                # Fallback (raro): operazione non inclusa nel batch
                try:
                    operations_url = f"{horizon_url}/transactions/{tx.get('hash')}/operations"
                    ops_response = requests.get(operations_url, timeout=5)
                    ops = (
                        ops_response.json().get('_embedded', {}).get('records', [])
                        if ops_response.status_code == 200
                        else []
                    )
                except Exception as e:
                    logger.debug(f"Errore recupero operations: {e}")
                    ops = []
            try:
                if ops:
                    for op in ops[:1]:
                        op_type = op.get('type', '')
                        
                        if op_type == 'payment':
                            amount = float(op.get('amount', 0))
                            asset_type = op.get('asset_type', 'native')
                            asset_code = "XLM" if asset_type == 'native' else op.get('asset_code', '?')
                            from_acct = op.get('from', '')
                            to_acct = op.get('to', '')
                            
                            if to_acct == address:
                                from_to = f"Da: {from_acct}"
                                direction = "RICEVUTO"
                            elif from_acct == address:
                                from_to = f"A: {to_acct}"
                                direction = "INVIATO"
                            else:
                                from_to = f"{from_acct} → {to_acct}"
                                direction = "ALTRO"
                            amount_str = f"{amount:.7f} {asset_code}"
                            break
                            
                        elif op_type == 'create_account':
                            amount = float(op.get('starting_balance', 0))
                            to_acct = op.get('account', '')
                            from_acct = op.get('funder', '')
                            if to_acct == address:
                                from_to = f"Da: {from_acct}"
                                direction = "RICEVUTO"
                            else:
                                from_to = f"A: {to_acct}"
                                direction = "INVIATO"
                            amount_str = f"{amount:.7f} XLM"
                            break
                            
                        elif op_type in ['path_payment_strict_send', 'path_payment_strict_receive']:
                            amount = float(op.get('amount', 0))
                            from_acct = op.get('from', '')
                            to_acct = op.get('to', '')
                            if to_acct == address:
                                from_to = f"Da: {from_acct}"
                                direction = "RICEVUTO"
                            else:
                                from_to = f"A: {to_acct}"
                                direction = "INVIATO"
                            amount_str = f"{amount:.7f} XLM"
                            break
                            
                        elif op_type == 'account_merge':
                            into_acct = op.get('into', '')
                            from_acct = op.get('account', '')
                            from_to = f"{from_acct} → {into_acct}"
                            direction = "MERGE"
                            amount_str = ""
                            break
                            
                        elif op_type in ['set_options', 'change_trust', 'allow_trust', 'manage_data']:
                            from_acct = op.get('source_account', '')
                            if from_acct == address:
                                from_to = f"Da: {from_acct}"
                                direction = "OPERAZIONE"
                            else:
                                from_to = f"Account: {from_acct}"
                                direction = "OPERAZIONE"
                            amount_str = ""
                            break
                            
                        else:
                            from_to = f"Operazione: {op_type.replace('_', ' ').title()}"
                            direction = "ALTRO"
                            amount_str = ""
                            break
                            
            except Exception as e:
                logger.debug(f"Errore recupero operations: {e}")
                from_to = tx_type.replace('_', ' ').title()
                direction = "ALTRO"
                amount_str = ""

            memo_text = ""
            memo_type = tx.get('memo_type', '')
            memo_value = tx.get('memo', '')
            
            if memo_value:
                if memo_type == 'text':
                    memo_text = f"📝 {memo_value}"
                elif memo_type == 'id':
                    memo_text = f"📝 ID: {memo_value}"
                elif memo_type == 'hash':
                    memo_text = f"📝 Hash: {memo_value}"
                else:
                    memo_text = f"📝 {memo_value}"

            # 🔥 FEE CORRETTA: da stroops a XLM
            fee_stroops = tx.get('fee_charged', 0)
            try:
                # 🔥 CONVERTI STROOPS → XLM (1 XLM = 10.000.000 stroops)
                fee_xlm = int(fee_stroops) / STROOPS_PER_XLM
                fee_display = f"{fee_xlm:.8f}".rstrip('0').rstrip('.')
                if not fee_display or fee_display == '':
                    fee_display = "0"
                fee_display += " XLM"
            except Exception as e:
                logger.debug(f"Errore conversione fee: {e}")
                fee_display = str(fee_stroops) + " stroops"

            from_to_display = from_to
            memo_display = memo_text

            print(_t("commands.xlm.history_xlm.idx_2_date_str_19_19_direction_10_amount", idx=idx, arg2=date_str[:19], direction=direction, amount_str=amount_str, fee_display=fee_display, from_to_display=from_to_display, memo_display=memo_display))

        print(_t("commands.xlm.history_xlm.msg_2"))

        if manager.network == "mainnet":
            explorer = f"{STELLAR_EXPLORER_URLS['mainnet']}{address}"
        else:
            explorer = f"{STELLAR_EXPLORER_URLS['testnet']}{address}"
        print(_t("commands.xlm.history_xlm.n_visualizza_tutto_explorer", explorer=explorer))

        try:
            balance = manager.get_balance()
            print(_t("commands.xlm.history_xlm.saldo_attuale_balance_7f_xlm", balance=balance))
        except:
            pass

        print(_t("commands.xlm.history_xlm.mostrate_min_len_transactions_limit_di_l", arg1=min(len(transactions), limit), arg2=len(transactions)))

    except requests.exceptions.Timeout:
        print(_t("commands.xlm.history_xlm.timeout_nella_richiesta_a_horizon"))
    except requests.exceptions.ConnectionError:
        print(_t("commands.xlm.history_xlm.errore_di_connessione_a_horizon"))
    except Exception as e:
        print(_t("commands.xlm.history_xlm.errore_e", e=e))
        logger.error(f"Errore storico XLM: {e}", exc_info=True)


def send_xlm(cli_instance, args):
    """Invia XLM (Stellar) con supporto memo"""
    if not _check_stellar_available():
        return
    
    manager = _get_manager(cli_instance)
    if not manager or not manager.is_loaded():
        print(_t("commands.xlm.history_xlm.nessun_wallet_caricato"))
        return

    if not args or len(args) < 2:
        print(_t("commands.xlm.send_xlm.specifica_destinatario_e_importo"))
        print(_t("commands.xlm.send_xlm.esempio_send_g_10"))
        return

    dest_arg = args[0]

    try:
        amount = float(args[1])
        if amount <= 0:
            print(_t("commands.xlm.send_xlm.l_importo_deve_essere_maggiore_di_0"))
            return
    except ValueError:
        print(_t("commands.xlm.send_xlm.importo_non_valido"))
        return

    memo_text = ""
    memo_id = None
    parse_args = list(args)

    if len(parse_args) > 2:
        for arg in parse_args[2:]:
            if arg.startswith('"') and arg.endswith('"'):
                memo_text = arg[1:-1]
            elif arg.startswith("'") and arg.endswith("'"):
                memo_text = arg[1:-1]
            else:
                memo_text = arg

    destination = dest_arg

    try:
        source_address = manager.get_address()
        
        wallet_name = "nessun wallet"
        if hasattr(cli_instance, '_get_active_wallet_name'):
            wallet_name = cli_instance._get_active_wallet_name() or "nessun wallet"
        
        rete = "TESTNET" if manager.network == "testnet" else "MAINNET"

        print(_t("commands.xlm.send_xlm.n_invio_xlm_rete", rete=rete))
        print("=" * 60)
        print(_t("commands.xlm.history_xlm.wallet_wallet_name", wallet_name=wallet_name))
        print(_t("commands.xlm.send_xlm.da_source_address", source_address=source_address))
        print(_t("commands.xlm.send_xlm.a_destination", destination=destination))
        print(_t("commands.xlm.send_xlm.importo_amount_xlm", amount=amount))
        if memo_text:
            print(_t("commands.xlm.send_xlm.memo_memo_text", memo_text=memo_text))
        print("=" * 60)

        manager._init_stellar()
        if not manager.stellar_manager:
            print(_t("commands.xlm.send_xlm.manager_stellar_non_inizializzato"))
            return

        balance = manager.stellar_manager.get_balance(source_address)
        base_fee = STELLAR_BASE_FEE
        total_needed = amount + (base_fee / STROOPS_PER_XLM)
        
        if balance < total_needed:
            print(_t("commands.xlm.send_xlm.saldo_insufficiente_inclusa_fee_minima"))
            print(_t("commands.xlm.send_xlm.hai_balance_7f_xlm", balance=balance))
            print(_t("commands.xlm.send_xlm.servono_total_needed_7f_xlm_importo_fee", total_needed=total_needed))
            return

        keypair = Keypair.from_secret(manager.base_seed_stellar)
        source_account = manager.stellar_manager.server.load_account(keypair.public_key)

        builder = TransactionBuilder(
            source_account=source_account,
            network_passphrase=manager.stellar_manager.network_passphrase,
            base_fee=base_fee
        )
        builder.set_timeout(300)

        builder.append_payment_op(
            destination=destination,
            amount=str(amount),
            asset=Asset.native()
        )

        if memo_id is not None:
            builder.add_memo(IdMemo(memo_id))
        elif memo_text:
            builder.add_memo(TextMemo(memo_text[:64]))

        transaction = builder.build()
        from crypto_signing import sign_xlm_transaction
        sign_xlm_transaction(transaction, keypair)
        response = manager.stellar_manager.server.submit_transaction(transaction)

        if response.get('hash'):
            print(_t("commands.xlm.send_xlm.n_transazione_inviata"))
            print("=" * 60)
            print(_t("commands.xlm.send_xlm.hash_response_get_hash_unknown", arg1=response.get('hash', 'unknown')))
            print(_t("commands.xlm.send_xlm.ledger_response_get_ledger_0", arg1=response.get('ledger', 0)))
            print("=" * 60)

            new_balance = manager.stellar_manager.get_balance(source_address)
            print(_t("commands.xlm.send_xlm.nuovo_saldo_new_balance_7f_xlm", new_balance=new_balance))
        else:
            print(_t("commands.xlm.send_xlm.errore_nella_transazione_response", response=response))

    except BadRequestError as e:
        print(_t("commands.xlm.send_xlm.errore_richiesta_e", e=e))
        if "insufficient balance" in str(e):
            print(_t("commands.xlm.send_xlm.saldo_insufficiente_per_la_transazione_i"))
    except Exception as e:
        print(_t("commands.xlm.history_xlm.errore_e", e=e))
        logger.error(f"Errore invio XLM: {e}", exc_info=True)


def info_xlm(cli_instance, args):
    """Info wallet per XLM (Stellar)"""
    if not _check_stellar_available():
        return
    
    manager = _get_manager(cli_instance)
    if not manager or not manager.is_loaded():
        print(_t("commands.xlm.history_xlm.nessun_wallet_caricato"))
        return

    info = manager.get_seed_info()
    rete = "TESTNET" if manager.network == "testnet" else "MAINNET"
    
    wallet_name = "nessun wallet"
    if hasattr(cli_instance, '_get_active_wallet_name'):
        wallet_name = cli_instance._get_active_wallet_name() or "nessun wallet"

    try:
        address = manager.get_address()
    except Exception as e:
        address = f"❌ {e}"

    print(_t("commands.xlm.info_xlm.n_info_wallet_xlm"))
    print("=" * 60)
    print(_t("commands.xlm.history_xlm.wallet_wallet_name", wallet_name=wallet_name))
    print(_t("commands.xlm.info_xlm.rete_rete", rete=rete))
    print(_t("commands.xlm.info_xlm.crypto_xlm"))
    print(_t("commands.xlm.info_xlm.tipo_seed_info_get_seed_type", arg1=info.get('seed_type')))
    print(_t("commands.xlm.info_xlm.indirizzo_address", address=address))

    if address and not str(address).startswith("❌"):
        try:
            balance = manager.get_balance()
            print(_t("commands.xlm.info_xlm.saldo_balance_7f_xlm", balance=balance))
        except Exception as e:
            print(_t("commands.xlm.info_xlm.saldo_e", e=e))

    if info.get('seed_type') == 'bip39':
        print(_t("commands.xlm.info_xlm.parole_info_get_word_count", arg1=info.get('word_count')))
        print(_t("commands.xlm.info_xlm.frase_info_get_seed_phrase", arg1=info.get('seed_phrase')))
        if info.get('passphrase'):
            print(_t("commands.xlm.info_xlm.passphrase_info_get_passphrase", arg1=info.get('passphrase')))
    elif info.get('seed_type') == 'stellar_seed':
        print(_t("commands.xlm.info_xlm.seed_stellar_info_get_seed_stellar", arg1=info.get('seed_stellar')))

    try:
        manager._init_stellar()
        if manager.stellar_manager:
            account_info = manager.stellar_manager.get_account_info(address)
            if 'error' not in account_info:
                print(_t("commands.xlm.info_xlm.n_info_account_stellar"))
                print(_t("commands.xlm.info_xlm.sequence_account_info_get_sequence_n_a", arg1=account_info.get('sequence', 'N/A')))
                print(_t("commands.xlm.info_xlm.signers_len_account_info_get_signers", arg1=len(account_info.get('signers', []))))
                thresholds = account_info.get('thresholds', {})
                if thresholds:
                    print(f"   Thresholds: low={thresholds.get('low_threshold')}, "
                          f"med={thresholds.get('med_threshold')}, "
                          f"high={thresholds.get('high_threshold')}")
    except Exception as e:
        logger.warning(f"Errore info account: {e}")

    derived = manager.list_derived()
    print(_t("commands.xlm.info_xlm.nindirizzi_derivati_len_derived", arg1=len(derived)))

    print("\n" + "=" * 60)


def faucet_xlm(cli_instance):
    """Faucet per XLM (Stellar Testnet)"""
    if not _check_stellar_available():
        return
    
    manager = _get_manager(cli_instance)
    if not manager or not manager.is_loaded():
        print(_t("commands.xlm.history_xlm.nessun_wallet_caricato"))
        return

    if manager.network != "testnet":
        print(_t("commands.xlm.faucet_xlm.il_faucet_xlm_funziona_solo_su_testnet"))
        return

    try:
        address = manager.get_address()
        if not address:
            print(_t("commands.xlm.faucet_xlm.nessun_wallet_caricato_crea_un_wallet_pr"))
            return

        print(_t("commands.xlm.faucet_xlm.n_faucet_xlm_richiesta_xlm_di_test"))
        print("=" * 60)
        print(_t("commands.xlm.faucet_xlm.richiesta_per_address", address=address))

        response = requests.get(
            f"{STELLAR_FRIENDBOT_URL}/?addr={address}",
            timeout=30
        )

        if response.status_code == 200:
            print(_t("commands.xlm.faucet_xlm.xlm_di_test_ricevuti"))
            
            manager._init_stellar()
            if manager.stellar_manager:
                balance = manager.stellar_manager.get_balance(address)
                print(_t("commands.xlm.faucet_xlm.nuovo_saldo_balance_7f_xlm", balance=balance))
            else:
                print(_t("commands.xlm.faucet_xlm.controlla_il_saldo_con_balance"))
        else:
            print(_t("commands.xlm.faucet_xlm.errore_response_status_code", arg1=response.status_code))
            try:
                error_data = response.json()
                print(_t("commands.xlm.faucet_xlm.dettaglio_error_data_get_detail_n_a", arg1=error_data.get('detail', 'N/A')))
            except:
                print(_t("commands.xlm.faucet_xlm.risposta_response_text_200", arg1=response.text[:200]))
                
    except requests.exceptions.Timeout:
        print(_t("commands.xlm.faucet_xlm.timeout_nella_richiesta_a_friendbot"))
    except requests.exceptions.ConnectionError:
        print(_t("commands.xlm.faucet_xlm.errore_di_connessione_a_friendbot"))
    except Exception as e:
        print(_t("commands.xlm.history_xlm.errore_e", e=e))
        logger.error(f"Errore faucet XLM: {e}", exc_info=True)


__all__ = ['send_xlm', 'history_xlm', 'info_xlm', 'faucet_xlm']
