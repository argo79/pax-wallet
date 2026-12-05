#!/usr/bin/env python3
"""
paxwallet.py - CLI Frontend per PAX Wallet
Usa WalletBackend per TUTTA la logica
Solo UI e menu - con supporto rubrica
"""

import sys
import json
import getpass
import os
import time
import signal
import threading
from pathlib import Path
from typing import Optional, Dict, Any, List

# ============================================================
# IMPORTA IL BACKEND E LE UTILITY CONDIVISE
# ============================================================

from wallet_backend import WalletBackend, create_backend, Colors, format_time_ago, parse_tx_date
from i18n import N_


# ============================================================
# VERSIONE
# ============================================================
VERSION = "0.11.0"
__version__ = VERSION


# ============================================================
# FUNZIONI DI STAMPA CON COLORI (USANO Colors DAL BACKEND)
# ============================================================

def print_green(msg): print(f"{Colors.GREEN}{msg}{Colors.RESET}")
def print_yellow(msg): print(f"{Colors.YELLOW}{msg}{Colors.RESET}")
def print_blue(msg): print(f"{Colors.BLUE}{msg}{Colors.RESET}")
def print_red(msg): print(f"{Colors.RED}{msg}{Colors.RESET}")
def print_cyan(msg): print(f"{Colors.CYAN}{msg}{Colors.RESET}")
def print_bold(msg): print(f"{Colors.BOLD}{msg}{Colors.RESET}")


# ============================================================
# UTILITY (solo specifiche del frontend)
# ============================================================

def format_address(address: str, length: int = 25) -> str:
    if not address:
        return "N/A"
    if len(address) <= length:
        return address
    return address[:length] + "..."


# ============================================================
# CLASSE CLI
# ============================================================

class PaxWalletCLI:
    """Frontend CLI per PAX Wallet - USA IL BACKEND"""
    
    def __init__(self, lang: Optional[str] = None):
        self.i18n = N_(lang)
        self.t = self.i18n.t
        self.backend: Optional[WalletBackend] = None
        self._password: Optional[str] = None
        self._running = True

    # ============================================================
    # UNLOCK
    # ============================================================
    
    def _unlock(self) -> bool:
        """Chiede la password e inizializza il backend"""
        print("\n" + "=" * 60)
        print("  🔐 PAX WALLET - UNLOCK")
        print("=" * 60)
        print("")
        
        env_password = os.environ.get("PAX_WALLET_PASSWORD") or None
        if env_password:
            print("🔐 Password presa da PAX_WALLET_PASSWORD")

        temp_backend = create_backend()
        has_encrypted = temp_backend._has_encrypted_files()
        
        if has_encrypted:
            print(self.t("unlock.inserisci_la_password_per_sbloccare_il_w"))
            print("")
            max_attempts = 3
            attempts = 0
            
            while attempts < max_attempts:
                password = env_password if env_password else getpass.getpass("🔐 Password: ")
                if not password:
                    print_red(self.t("unlock.la_password_non_pu_essere_vuota"))
                    attempts += 1
                    continue
                
                self.backend = create_backend(password)
                result = self.backend.init()
                
                active = self.backend.get_active_wallet()
                if active.get("name") and active.get("loaded"):
                    self._password = password
                    print_green(self.t("unlock.password_verificata"))
                    return True
                
                attempts += 1
                remaining = max_attempts - attempts
                print_red(self.t("unlock.password_errata_tentativi_rimasti_remain", remaining=remaining))

                if env_password:
                    # headless: non riprovare la stessa password
                    return False
                
                if remaining == 0:
                    print_red(self.t("unlock.troppi_tentativi_falliti"))
                    return False
        else:
            print(self.t("unlock.nessun_wallet_cifrato_trovato"))
            print(self.t("unlock.crea_una_nuova_password_per_proteggere_i"))
            print("")
            if env_password:
                password = env_password
                print("🔐 Nuova password presa da PAX_WALLET_PASSWORD")
            else:
                while True:
                    password = getpass.getpass(self.t("unlock.nuova_password"))
                    if not password:
                        print_red(self.t("unlock.la_password_non_pu_essere_vuota_2"))
                        continue
                    confirm = getpass.getpass(self.t("unlock.conferma_password"))
                    if confirm == password:
                        break
                    print_red(self.t("unlock.le_password_non_corrispondono"))
            
            self._password = password
            self.backend = create_backend(password)
            self.backend.init()
            print_green(self.t("unlock.password_creata"))
            return True
        
        return False
    
    # ============================================================
    # MAIN LOOP
    # ============================================================
    
    def run(self):
        """Avvia il loop principale"""
        if not self._unlock():
            print_red(self.t("run.impossibile_avviare_pax_wallet"))
            return
        
        print_bold("\n" + "=" * 60)
        print_bold("    💰 PAX WALLET")
        print_bold("=" * 60)
        print("")
        print_green(self.t("run.wallet_cifrato_con_aes_256_gcm"))
        print_green(self.t("run.reticulum_attivo_if_self_backend_reticul", arg1='Attivo' if self.backend.reticulum else 'Non disponibile'))
        
        while self._running:
            try:
                self._show_main_menu()
                choice = input(self.t("run.nscelta")).strip()
                self._handle_main_choice(choice)
            except KeyboardInterrupt:
                print("\n")
                print_yellow(self.t("run.interrotto"))
                break
            except Exception as e:
                print_red(self.t("run.errore_e", e=e))
        
        self._cleanup()
        print_green(self.t("run.arrivederci"))
    
    def run_gateway(self):
        """Avvia il gateway Reticulum senza menu (server / systemd)."""
        if not self._unlock():
            print_red("❌ Impossibile sbloccare il wallet")
            sys.exit(1)

        if not self.backend or not self.backend.reticulum:
            print_red("❌ Reticulum non disponibile")
            sys.exit(2)

        result = self.backend.start_gateway()
        if not result.get("success"):
            print_red(f"❌ Gateway non avviato: {result.get('message', 'errore')}")
            sys.exit(3)

        status = {}
        try:
            status = self.backend.get_gateway_status().get("status", {}) or {}
        except Exception:
            pass

        print_green("✅ Gateway attivo")
        print(f"   Nome:       {status.get('gateway_name', 'N/A')}")
        print(f"   Gateway ID: {status.get('gateway_address', 'N/A')}")
        print("   Ctrl+C / SIGTERM per fermare")

        stop = threading.Event()

        def _handle_signal(signum, _frame):
            print(f"\n⚠️ Segnale {signum} ricevuto, arresto in corso...")
            stop.set()

        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                signal.signal(sig, _handle_signal)
            except Exception:
                pass

        try:
            while not stop.is_set():
                stop.wait(5)
        finally:
            self._cleanup()
            print_green("👋 Gateway fermato")

    def _cleanup(self):
        """Pulisce alla chiusura"""
        if self.backend and self.backend.reticulum:
            try:
                if self.backend.metrics:
                    self.backend.metrics.stop_query_loop()
            except:
                pass
            try:
                status = self.backend.reticulum.get_status()
                if status.get('is_gateway', False):
                    self.backend.reticulum.stop_gateway()
            except:
                pass
    
    # ============================================================
    # MENU
    # ============================================================
    
    def _show_main_menu(self):
        """Mostra il menu principale"""
        active = self.backend.get_active_wallet() if self.backend else {}
        status = self.backend.get_status() if self.backend else {}
        
        print("\n" + "-" * 40)
        print("  1) Wallet")
        print(self.t("show_main_menu.2_mostra_saldo"))
        print(self.t("show_main_menu.3_mostra_indirizzo"))
        print(self.t("show_main_menu.4_deriva_indirizzi"))
        print(self.t("show_main_menu.5_invia_pagamento"))
        print(self.t("show_main_menu.6_info_wallet"))
        print(self.t("show_main_menu.7_storico"))
        print("  8) Fund testnet (XLM)")
        print(self.t("show_main_menu.9_esporta"))
        print(" 10) Trustline")
        print(self.t("show_main_menu.11_invia_token"))
        print(" 12) Reticulum")
        print(self.t("show_main_menu.13_rubrica"))
        print(self.t("show_main_menu.14_cambia_password"))
        print(" 15) Vista saldo (unita/valuta)")
        print(self.t("show_main_menu.0_esci"))
        
        if active.get("name"):
            print_yellow(f"  📂 Wallet: {active['name']} ({active['network'].upper()} - {active['crypto']})")
        else:
            print_red(self.t("show_main_menu.nessun_wallet_caricato"))
        
        if status.get('gateway_active'):
            print_yellow(self.t("show_main_menu.gateway_attivo"))
        print("-" * 40)
    
    def _handle_main_choice(self, choice: str):
        """Gestisce le scelte del menu principale"""
        if choice == '0':
            self._running = False
        elif choice == '1':
            self._menu_wallet()
        elif choice == '2':
            self._cmd_balance()
        elif choice == '3':
            self._cmd_address()
        elif choice == '4':
            self._cmd_derive()
        elif choice == '5':
            self._cmd_send()
        elif choice == '6':
            self._cmd_info()
        elif choice == '7':
            self._cmd_history()
        elif choice == '8':
            self._cmd_fund_testnet()
        elif choice == '9':
            self._cmd_export()
        elif choice == '10':
            self._menu_trustline()
        elif choice == '11':
            self._cmd_send_token()
        elif choice == '12':
            self._menu_reticulum()
        elif choice == '13':
            self._menu_address_book()
        elif choice == '14':
            self._cmd_change_password()
        elif choice == '15':
            self._cmd_balance_view()
        else:
            print_red(self.t("handle_main_choice.scelta_non_valida"))
    
    # ============================================================
    # SOTTOMENU WALLET
    # ============================================================
    
    def _menu_wallet(self):
        """Sottomenu gestione wallet"""
        while True:
            active = self.backend.get_active_wallet()
            wallets = self.backend.list_wallets()
            
            print("\n" + "=" * 50)
            print("  📂 WALLET")
            print("=" * 50)
            print(self.t("menu_wallet.wallet_attivo_active_get_name_or_nessuno", arg1=active.get('name') or 'NESSUNO'))
            print(self.t("menu_wallet.n_lista_wallet"))
            if wallets:
                for i, w in enumerate(wallets, 1):
                    marker = "▶" if w.get("is_active") else " "
                    address = w.get("address", "unknown")
                    print(f"    {i}. {marker} {w['name']:<15} ({w['crypto']} - {w['network']}) {address}")
            else:
                print(self.t("menu_wallet.nessun_wallet_salvato"))
            
            print("\n" + "-" * 50)
            print(self.t("menu_wallet.1_crea_wallet"))
            print(self.t("menu_wallet.2_importa_wallet"))
            print(self.t("menu_wallet.3_rimuovi_wallet"))
            print(self.t("menu_wallet.4_cambia_wallet"))
            print(self.t("menu_wallet.0_torna_al_menu_principale"))
            print("-" * 50)
            
            sub = input(self.t("menu_wallet.nscelta")).strip()
            
            if sub == '0':
                break
            elif sub == '1':
                self._cmd_create()
            elif sub == '2':
                self._cmd_import()
            elif sub == '3':
                self._cmd_remove()
            elif sub == '4':
                self._cmd_switch()
            else:
                print_red(self.t("menu_wallet.scelta_non_valida"))
    
    # ============================================================
    # COMANDI WALLET
    # ============================================================
    
    def _cmd_create(self):
        """Crea un nuovo wallet con supporto per strength e passphrase"""
        name = input(self.t("cmd_create.nome_default")).strip() or "default"
        crypto = input("Crypto (XRP/XLM): ").strip().upper() or "XRP"
        network = input(self.t("cmd_create.rete_testnet_mainnet")).strip().lower() or "testnet"
        
        print(self.t("cmd_create.n_scegli_il_numero_di_parole"))
        print(self.t("cmd_create.1_12_parole_standard"))
        print(self.t("cmd_create.2_24_parole_massima_sicurezza"))
        choice = input(self.t("cmd_create.scelta_1_o_2_default_2")).strip()
        strength = 128 if choice == "1" else 256
        
        print(self.t("cmd_create.n_passphrase_opzionale_invio_per_saltare"))
        print(self.t("cmd_create.se_la_dimentichi_il_wallet_irrecuperabil"))
        passphrase = getpass.getpass("   Passphrase: ").strip()
        if passphrase:
            confirm = getpass.getpass(self.t("cmd_create.conferma_passphrase")).strip()
            if confirm != passphrase:
                print_red(self.t("cmd_create.le_passphrase_non_corrispondono"))
                return
            print_cyan(self.t("cmd_create.passphrase_impostata"))
        else:
            print_yellow(self.t("cmd_create.nessuna_passphrase"))
        
        result = self.backend.create_wallet(name, crypto, network, strength=strength, passphrase=passphrase)
        
        if result.get("success"):
            print_green(self.t("cmd_create.n_wallet_creato_su_network_upper", arg1=network.upper()))
            print(f"   Address: {result.get('address', 'N/A')}")
            print(f"   Mnemonic: {result.get('mnemonic', 'N/A')}")
            print(f"   Word Count: {result.get('word_count', 0)}")
            if passphrase:
                print(f"   Passphrase: {'*' * len(passphrase)}")
                print_yellow(self.t("cmd_create.n_attenzione_la_passphrase_non_memorizza"))
                print_yellow(self.t("cmd_create.conservala_in_un_luogo_sicuro_separato_d"))
                print_yellow(self.t("cmd_create.senza_la_passphrase_non_puoi_recuperare_"))
            print(f"   Seed: {result.get('seed', 'N/A')}")
        else:
            print_red(self.t("cmd_create.errore_result_get_error_unknown_error", arg1=result.get('error', 'Unknown error')))
    
    def _cmd_import(self):
        """Importa un wallet con supporto per passphrase"""
        seed = input(self.t("cmd_import.inserisci_seed_mnemonic_numeri")).strip()
        if not seed:
            return
        
        words = seed.strip().split()
        is_mnemonic = len(words) in [12, 24] and all(w.isalpha() for w in words)
        
        passphrase = ""
        if is_mnemonic:
            print(self.t("cmd_import.n_passphrase_opzionale_invio_per_saltare"))
            print(self.t("cmd_import.inserisci_la_passphrase_se_il_wallet_sta"))
            passphrase = getpass.getpass("   Passphrase: ").strip()
            if passphrase:
                print_cyan(self.t("cmd_import.passphrase_usata"))
            else:
                print_yellow(self.t("cmd_import.nessuna_passphrase"))
        
        name = input(self.t("cmd_import.nome_imported")).strip() or "imported"
        crypto = input("Crypto (auto/XRP/XLM): ").strip().upper() or "auto"
        network = input(self.t("cmd_import.rete_testnet_mainnet")).strip().lower() or "testnet"
        
        result = self.backend.import_wallet(seed, name, crypto, network, passphrase=passphrase)
        if result.get("success"):
            print_green(self.t("cmd_import.n_wallet_importato"))
            print(f"   Address: {result.get('address', 'N/A')}")
            print(f"   Type: {result.get('seed_type', 'N/A')}")
            if passphrase:
                print(f"   Passphrase: {'*' * len(passphrase)}")
        else:
            print_red(self.t("cmd_import.errore_result_get_error_unknown_error", arg1=result.get('error', 'Unknown error')))
    
    def _cmd_remove(self):
        """Rimuove un wallet"""
        wallets = self.backend.list_wallets()
        if not wallets:
            print_red(self.t("cmd_remove.nessun_wallet_salvato"))
            return
        
        print(self.t("cmd_remove.n_rimuovi_wallet"))
        for i, w in enumerate(wallets, 1):
            marker = "▶" if w.get("is_active") else " "
            print(f"  {i}. {marker} {w['name']} ({w['crypto']} - {w['network']})")
        
        choice = input(self.t("cmd_remove.nnumero_wallet_da_rimuovere_o_invio")).strip()
        if not choice or not choice.isdigit():
            return
        
        idx = int(choice) - 1
        if 0 <= idx < len(wallets):
            name = wallets[idx]["name"]
            if wallets[idx].get("is_active"):
                print_red(self.t("cmd_remove.non_puoi_rimuovere_il_wallet_attivo"))
                return
            confirm = input(self.t("cmd_remove.rimuovere_name_s_n", name=name)).strip().lower()
            if confirm == 's':
                result = self.backend.remove_wallet(name)
                if result.get("success"):
                    print_green(f"✅ {result.get('message', '')}")
                else:
                    print_red(self.t("cmd_remove.result_get_message_errore", arg1=result.get('message', 'Errore')))
    
    def _cmd_switch(self):
        """Cambia wallet attivo"""
        wallets = self.backend.list_wallets()
        if not wallets:
            print_red(self.t("cmd_switch.nessun_wallet_salvato"))
            return
        
        print(self.t("cmd_switch.n_cambia_wallet"))
        for i, w in enumerate(wallets, 1):
            marker = "▶" if w.get("is_active") else " "
            address = w.get("address", "unknown")
            print(f"  {i}. {marker} {w['name']} ({w['crypto']} - {w['network']}) {address}")
        
        choice = input(self.t("cmd_switch.nnumero_wallet_o_invio")).strip()
        if not choice or not choice.isdigit():
            return
        
        idx = int(choice) - 1
        if 0 <= idx < len(wallets):
            name = wallets[idx]["name"]
            result = self.backend.switch_wallet(name)
            if result.get("success"):
                print_green(self.t("cmd_switch.wallet_cambiato_a_name", name=name))
                print_yellow(self.t("cmd_switch.rete_result_get_network_testnet_upper_cr", arg1=result.get('network', 'testnet').upper(), arg2=result.get('crypto', 'XRP')))
            else:
                print_red(self.t("cmd_switch.result_get_message_errore", arg1=result.get('message', 'Errore')))
    
    # ============================================================
    # COMANDI PRINCIPALI
    # ============================================================
    
    def _cmd_balance(self):
        """Mostra saldo"""
        result = self.backend.get_balance()
        if result.get("success"):
            try:
                from prefs_shared import format_balance
                _txt, _fiat = format_balance(result.get('balance', 0), result.get('crypto', 'XRP'), result.get('rates'))
            except Exception:
                _txt, _fiat = f"{result.get('balance', 0):.6f} {result.get('crypto', 'XRP')}", ""
            print_green(f"   Saldo: {_txt}")
            if _fiat:
                print(f"          {_fiat}")
        else:
            print_red(self.t("cmd_balance.result_get_message_errore", arg1=result.get('message', 'Errore')))

    def _cmd_balance_view(self):
        """Gestione vista saldo: unita e valuta (condivisa con Android)."""
        from prefs_shared import load_prefs, save_prefs
        while True:
            prefs = load_prefs()
            unit = prefs.get('balance_unit', 'unit')
            cur = prefs.get('balance_currency', 'none')
            hide = bool(prefs.get('hide_balance', False))
            print("\n" + "=" * 50)
            print("  👁 Vista saldo")
            print("=" * 50)
            print(f"  Unita:    {'drops/stroops' if unit in ('drops','stroops') else 'XRP/XLM'}")
            print(f"  Valuta:   {cur.upper() if cur != 'none' else 'Nessuna'}")
            print(f"  Nascosto: {'Si' if hide else 'No'}")
            print("-" * 50)
            print("  1) Cambia unita (XRP/XLM <-> drops/stroops)")
            print("  2) Cambia valuta (Nessuna -> EUR -> USD)")
            print(f"  3) {'Mostra' if hide else 'Nascondi'} saldo")
            print("  0) Indietro")
            try:
                sub = input("  Scelta: ").strip()
            except Exception:
                break
            if sub == '0':
                break
            elif sub == '1':
                prefs['balance_unit'] = 'unit' if unit in ('drops','stroops') else 'drops'; save_prefs(prefs)
            elif sub == '2':
                order = ['none','eur','usd']; prefs['balance_currency'] = order[(order.index(cur)+1) % 3] if cur in order else 'none'; save_prefs(prefs)
            elif sub == '3':
                prefs['hide_balance'] = not hide; save_prefs(prefs)
    
    def _cmd_address(self):
        """Mostra indirizzo"""
        result = self.backend.get_address()
        if result.get("success"):
            print_green(f"📤 Address: {result.get('address', 'N/A')}")
        else:
            print_red(self.t("cmd_address.result_get_message_errore", arg1=result.get('message', 'Errore')))
    
    def _cmd_derive(self):
        """Deriva indirizzi - FORMATTATO IN TABELLA"""
        keyword = input("Keyword (default): ").strip() or "default"
        count = int(input(self.t("cmd_derive.numero_5")).strip() or "5")
        
        result = self.backend.derive_addresses(keyword, count)
        
        if not result.get("success"):
            print_red(self.t("cmd_derive.result_get_message_errore", arg1=result.get('message', 'Errore')))
            return
        
        addresses = result.get("addresses", [])
        
        if not addresses:
            print_yellow(self.t("cmd_derive.nessun_indirizzo_derivato"))
            return
        
        print_bold(self.t("cmd_derive.n_indirizzi_derivati_keyword_0_len_addre", keyword=keyword, arg2=len(addresses)-1))
        print("=" * 120)
        
        print(self.t("cmd_derive.6_indirizzo_40_private_key_35_public_key", arg1='#', arg2='Indirizzo', arg3='Private Key', arg4='Public Key'))
        print("-" * 120)
        
        for addr in addresses:
            idx = addr.get("index", 0)
            address = addr.get("address", "N/A")
            priv = addr.get("private_key", "")
            pub = addr.get("public_key", "")
            
            priv_display = priv[:30] + "..." if len(priv) > 33 else priv
            pub_display = pub[:30] + "..." if len(pub) > 33 else pub
            
            print(f"{idx:<6} {address:<40} {priv_display:<35} {pub_display}")
        
        print("-" * 120)
        print(self.t("cmd_derive.totale_len_addresses_indirizzi_derivati", arg1=len(addresses)))
        print("=" * 120)
    
    def _cmd_send(self):
        """Invia pagamento XRP/XLM con memo in chiaro"""
        to_addr = input(self.t("cmd_send.indirizzo_destinatario")).strip()
        if not to_addr:
            print_red(self.t("cmd_send.indirizzo_destinatario_obbligatorio"))
            return

        try:
            amount = float(input(self.t("cmd_send.ammontare")).strip())
            if amount <= 0:
                print_red(self.t("cmd_send.l_ammontare_deve_essere_maggiore_di_zero"))
                return
        except ValueError:
            print_red(self.t("cmd_send.ammontare_non_valido_usa_il_punto_come_s"))
            return

        memo = input(self.t("cmd_send.memo_opzionale")).strip()
        encrypt = False

        if memo:
            print_yellow(self.t("cmd_send.memo_inviato_in_chiaro_non_cifrato"))

        if memo and len(memo) > 700 and self.backend.get_crypto_type() == "XRP":
            print_yellow(self.t("cmd_send.memo_molto_lungo_oltre_700_caratteri_ass"))
            if not input(self.t("cmd_send.continuare_s_n")).strip().lower() == 's':
                return

        result = self.backend.send_payment(to_addr, amount, memo, encrypt_memo=encrypt)

        if result.get("via_reticulum", False):
            print_blue(self.t("cmd_send.richiesta_transazione_via_reticulum"))

        if result.get("success"):
            print_green(self.t("cmd_send.pagamento_inviato"))
            print(f"   Hash: {result.get('tx_hash', 'N/A')}")
            if result.get("tx_hash"):
                network = self.backend.get_network()
                if network == "mainnet":
                    explorer = f"https://xrpscan.com/tx/{result['tx_hash']}"
                else:
                    explorer = f"https://testnet.xrpl.org/transactions/{result['tx_hash']}"
                print(f"   🔗 {explorer}")
        else:
            print_red(self.t("cmd_send.result_get_message_errore_sconosciuto", arg1=result.get('message', 'Errore sconosciuto')))
    
    def _cmd_info(self):
        """Info wallet - SOLO DATI PUBBLICI"""
        result = self.backend.get_wallet_info()
        if result.get("success"):
            print_bold(self.t("cmd_info.n_info_wallet"))
            print("=" * 60)
            print(self.t("cmd_info.nome_self_backend_get_active_wallet_name", arg1=self.backend._get_active_wallet_name() or 'N/A'))
            print(f"   Crypto:     {result.get('crypto', 'N/A')}")
            print(f"   Network:    {result.get('network', 'N/A').upper()}")
            print(f"   Address:    {result.get('address', 'N/A')}")
            print(f"   Seed Type:  {result.get('seed_type', 'N/A')}")
            if result.get('balance') is not None:
                try:
                    from prefs_shared import format_balance
                    _rates = result.get('rates')
                    if not _rates and getattr(self.backend, 'use_internet', False):
                        try:
                            from reticulum.rates import fetch_rates
                            _rates = fetch_rates()
                        except Exception:
                            _rates = None
                    _t2, _f2 = format_balance(result.get('balance', 0), result.get('crypto', 'XRP'), _rates)
                except Exception:
                    _t2, _f2 = f"{result.get('balance', 0):.6f} {result.get('crypto', 'XRP')}", ""
                print(f"   Balance:    {_t2}")
                if _f2:
                    print(f"               {_f2}")
            
            if result.get('derived_wallets'):
                print(self.t("cmd_info.n_wallet_derivati_len_result_get_derived", arg1=len(result.get('derived_wallets', []))))
                for w in result.get('derived_wallets', [])[:5]:
                    print(f"      - {w.get('address', 'N/A')} ({w.get('keyword', 'default')}:{w.get('index', 0)})")
            
            print("=" * 60)
        else:
            print_red(self.t("cmd_info.result_get_message_errore", arg1=result.get('message', 'Errore')))
    
    def _cmd_history(self, args=None):
        """Mostra storico transazioni - supporta XRP e XLM"""
        if not self.backend:
            print(self.t("cmd_history.backend_non_inizializzato"))
            return
        
        limit = 10
        if args and len(args) > 0:
            try:
                limit = int(args[0])
            except:
                pass
        
        result = self.backend.get_history(limit)
        
        if not result.get("success"):
            print(self.t("cmd_history.result_get_message_errore", arg1=result.get('message', 'Errore')))
            return
        
        transactions = result.get("transactions", [])
        crypto = result.get("crypto", "XRP")
        address = result.get("address", "")
        
        if not transactions:
            print(self.t("cmd_history.nessuna_transazione_trovata"))
            return
        
        print(self.t("cmd_history.n_storico_transazioni_crypto", crypto=crypto))
        print("=" * 170)
        print(self.t("cmd_history.4_data_ora_20_tipo_12_importo_22_fee_12_", arg1='#', arg2='Data/Ora', arg3='Tipo', arg4='Importo', arg5='Fee', arg6='Da/A', arg7='Memo'))
        print("-" * 170)
        
        if crypto == "XLM":
            for idx, tx_data in enumerate(transactions, 1):
                created_at = tx_data.get('created_at', '')
                date_str = created_at.replace('T', ' ').replace('Z', '')[:19] if created_at else 'N/A'
                
                amount_str = ""
                operations = tx_data.get('_embedded', {}).get('records', [])
                if operations:
                    op = operations[0]
                    op_type = op.get('type', '')
                    if op_type == 'payment':
                        amount_raw = op.get('amount', 0)
                        try:
                            if amount_raw == '' or amount_raw is None:
                                amount = 0.0
                            else:
                                amount = float(amount_raw)
                        except (ValueError, TypeError):
                            amount = 0.0
                        asset = "XLM" if op.get('asset_type') == 'native' else op.get('asset_code', '?')
                        amount_str = f"{amount:.7f} {asset}"
                    elif op_type == 'create_account':
                        amount_raw = op.get('starting_balance', 0)
                        try:
                            if amount_raw == '' or amount_raw is None:
                                amount = 0.0
                            else:
                                amount = float(amount_raw)
                        except (ValueError, TypeError):
                            amount = 0.0
                        amount_str = f"{amount:.7f} XLM"
                    elif op_type in ['path_payment_strict_send', 'path_payment_strict_receive']:
                        amount_raw = op.get('amount', 0)
                        try:
                            if amount_raw == '' or amount_raw is None:
                                amount = 0.0
                            else:
                                amount = float(amount_raw)
                        except (ValueError, TypeError):
                            amount = 0.0
                        amount_str = f"{amount:.7f} XLM"
                    elif op_type == 'account_merge':
                        amount_str = "MERGE"
                
                fee_stroops = tx_data.get('fee_charged', 0)
                try:
                    fee_xlm = int(fee_stroops) / 10_000_000
                    fee_str = f"{fee_xlm:.8f}".rstrip('0').rstrip('.')
                    if not fee_str or fee_str == '':
                        fee_str = "0"
                except:
                    fee_str = str(fee_stroops)
                
                direction = "ALTRO"
                da_a = ""
                if operations:
                    op = operations[0]
                    op_type = op.get('type', '')
                    if op_type == 'payment':
                        from_acct = op.get('from', '')
                        to_acct = op.get('to', '')
                        if to_acct == address:
                            direction = "RICEVUTO"
                            da_a = f"Da: {from_acct}"
                        elif from_acct == address:
                            direction = "INVIATO"
                            da_a = f"A: {to_acct}"
                        else:
                            direction = "ALTRO"
                            da_a = f"{from_acct} → {to_acct}"
                    elif op_type == 'create_account':
                        to_acct = op.get('account', '')
                        from_acct = op.get('funder', '')
                        if to_acct == address:
                            direction = "RICEVUTO"
                            da_a = f"Da: {from_acct}"
                        else:
                            direction = "INVIATO"
                            da_a = f"A: {to_acct}"
                    elif op_type == 'account_merge':
                        from_acct = op.get('account', '')
                        to_acct = op.get('into', '')
                        direction = "MERGE"
                        da_a = f"{from_acct} → {to_acct}"
                
                memo_str = tx_data.get('memo', '')[:28]
                print(f"{idx:<4} {date_str[:19]:<20} {direction:<12} {amount_str:<22} {fee_str:<12} {da_a:<70} {memo_str:<28}")
        
        else:  # XRP
            for idx, tx_data in enumerate(transactions, 1):
                tx = tx_data.get("tx_json", {})
                if not tx:
                    continue
                
                tx_type = tx.get("TransactionType", "Unknown")
                date_str = "N/A"
                if "date" in tx:
                    try:
                        ledger_time = tx.get("date", 0)
                        if ledger_time:
                            from datetime import datetime
                            date_obj = datetime.fromtimestamp(ledger_time + 946684800)
                            date_str = date_obj.strftime("%Y-%m-%d %H:%M:%S")
                    except:
                        pass
                elif "close_time_iso" in tx_data:
                    try:
                        date_str = tx_data.get("close_time_iso", "").replace("T", " ").replace("Z", "")[:19]
                    except:
                        pass
                
                fee_drops = tx.get("Fee", "0")
                try:
                    fee_str = f"{int(fee_drops) / 1_000_000:.6f}"
                except:
                    fee_str = str(fee_drops)
                
                direction = tx_type
                amount_str = ""
                da_a = ""
                
                if tx_type == "Payment":
                    amount = tx.get("Amount", tx.get("DeliverMax", "0"))
                    if isinstance(amount, dict):
                        token_value = amount.get('value', '0')
                        token_currency = amount.get('currency', '???')
                        # Decodifica currency hex se necessario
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
                            amount_str = f"{float(token_value):.6f} {token_currency}"
                        except:
                            amount_str = f"{token_value[:8]} {token_currency}"
                    else:
                        try:
                            amount_xrp = int(amount) / 1_000_000
                            amount_str = f"{amount_xrp:.6f} XRP"
                        except:
                            amount_str = str(amount)
                    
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
                
                elif tx_type == "TrustSet":
                    limit = tx.get("LimitAmount", {})
                    currency = limit.get("currency", "")
                    issuer = limit.get("issuer", "")
                    value = limit.get("value", "0")
                    # Decodifica currency
                    if len(currency) > 3:
                        try:
                            bytes_data = bytes.fromhex(currency)
                            while bytes_data and bytes_data[-1] == 0:
                                bytes_data = bytes_data[:-1]
                            decoded = bytes_data.decode('utf-8', errors='ignore').strip()
                            if decoded and all(32 <= ord(c) <= 126 for c in decoded):
                                currency = decoded
                        except:
                            pass
                    amount_str = f"{value} {currency}"
                    direction = "TRUSTLINE"
                    da_a = f"Issuer: {issuer}"
                
                elif tx_type == "AccountSet":
                    direction = "ACCOUNT SET"
                    da_a = "Modifica flag account"
                
                # Estrai memo
                memo_str = ""
                memos = tx.get("Memos", [])
                if memos:
                    try:
                        memo_data = memos[0].get("Memo", {}).get("MemoData", "")
                        if memo_data:
                            try:
                                memo_bytes = bytes.fromhex(memo_data)
                                memo_str = memo_bytes.decode('utf-8', errors='ignore')[:28]
                            except:
                                try:
                                    import base64
                                    while len(memo_data) % 4 != 0:
                                        memo_data += '='
                                    memo_bytes = base64.b64decode(memo_data)
                                    memo_str = memo_bytes.decode('utf-8', errors='ignore')[:28]
                                except:
                                    memo_str = memo_data[:28]
                            memo_str = ''.join(c for c in memo_str if c.isprintable() or c == ' ')
                    except:
                        pass
                
                print(f"{idx:<4} {date_str[:19]:<20} {direction:<12} {amount_str:<22} {fee_str:<12} {da_a:<70} {memo_str:<28}")
        
        print("=" * 170)
        print(self.t("cmd_history.totale_len_transactions_transazioni_most", arg1=len(transactions)))
        
        if crypto == "XLM":
            if result.get("network") == "mainnet":
                print(f"🔗 https://stellar.expert/explorer/public/account/{address}")
            else:
                print(f"🔗 https://stellar.expert/explorer/testnet/account/{address}")
        else:
            if result.get("network") == "mainnet":
                print(f"🔗 https://xrpscan.com/account/{address}")
            else:
                print(f"🔗 https://testnet.xrpl.org/accounts/{address}")
    
    def _print_transactions(self, transactions: List, address: str) -> None:
        """Stampa transazioni in formato tabella - UI SOLO"""
        import base64
        from datetime import datetime
        
        print("\n┌────┬─────────────────────┬────────────┬──────────────────┬────────────┬──────────────────────────────────────────────────┬────────────────────┐")
        print(self.t("print_transactions.data_ora_tipo_importo_fee_da_a_memo"))
        print("├────┼─────────────────────┼────────────┼──────────────────┼────────────┼──────────────────────────────────────────────────┼────────────────────┤")
        
        for idx, tx_data in enumerate(transactions, 1):
            tx = tx_data.get("tx_json", {})
            if not tx:
                continue
            
            tx_type = tx.get("TransactionType", "Unknown")
            date_str = parse_tx_date(tx, tx_data)
            
            fee_drops = tx.get("Fee", "0")
            try:
                fee_xrp = int(fee_drops) / 1_000_000
                fee_str = f"{fee_xrp:.6f}".rstrip('0').rstrip('.')
                if '.' in fee_str:
                    fee_str = fee_str[:10]
                if fee_str == "":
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
                            memo_text = ""
                            try:
                                memo_bytes = bytes.fromhex(memo_data)
                                memo_text = memo_bytes.decode('utf-8', errors='ignore')
                            except:
                                try:
                                    while len(memo_data) % 4 != 0:
                                        memo_data += '='
                                    memo_bytes = base64.b64decode(memo_data)
                                    memo_text = memo_bytes.decode('utf-8', errors='ignore')
                                except:
                                    memo_text = memo_data[:20]
                            
                            if memo_text:
                                memo_clean = ''.join(c for c in memo_text if c.isprintable() or c == ' ')
                                if memo_clean.strip():
                                    memo_display = memo_clean[:256]
                    except:
                        pass
                
                if len(da_a) > 48:
                    da_a_display = da_a[:45] + "..."
                else:
                    da_a_display = da_a
                
                if len(memo_display) > 18:
                    memo_display = memo_display[:15] + "..."
                
                print(f"│ {idx:<2} │ {date_str[:19]:<19} │ {direction:<10} │ {amount_str:<16} │ {fee_str:<10} │ {da_a_display:<48} │ {memo_display:<18} │")
            else:
                print(f"│ {idx:<2} │ {date_str[:19]:<19} │ {tx_type:<10} │ {'':<16} │ {fee_str:<10} │ {'':<48} │ {'':<18} │")
        
        print("└────┴─────────────────────┴────────────┴──────────────────┴────────────┴──────────────────────────────────────────────────┴────────────────────┘")
        print(self.t("print_transactions.totale_len_transactions_transazioni_most", arg1=len(transactions)))

    def _cmd_fund_testnet(self):
        """Fund testnet"""
        result = self.backend.fund_testnet()
        if result.get("success"):
            print_green(f"✅ {result.get('message', '')}")
        else:
            print_red(self.t("cmd_fund_testnet.result_get_message_errore", arg1=result.get('message', 'Errore')))
    
    def _cmd_export(self):
        """Esporta wallet"""
        include_private = input(self.t("cmd_export.includi_chiave_privata_s_n")).strip().lower() == 's'
        result = self.backend.export_wallet(include_private)
        if result.get("success"):
            print(json.dumps(result.get("data", {}), indent=2, default=str))
        else:
            print_red(self.t("cmd_export.result_get_message_errore", arg1=result.get('message', 'Errore')))
    
    def _cmd_change_password(self):
        """Cambia password"""
        old = getpass.getpass(self.t("cmd_change_password.password_attuale"))
        if old != self._password:
            print_red(self.t("cmd_change_password.password_errata"))
            return
        new = getpass.getpass(self.t("cmd_change_password.nuova_password"))
        confirm = getpass.getpass(self.t("cmd_change_password.conferma_password"))
        if new != confirm:
            print_red(self.t("cmd_change_password.le_password_non_corrispondono"))
            return
        result = self.backend.change_password(old, new)
        if result.get("success"):
            self._password = new
            print_green(self.t("cmd_change_password.password_cambiata_con_successo"))
        else:
            print_red(self.t("cmd_change_password.result_get_message_errore", arg1=result.get('message', 'Errore')))
    
    # ============================================================
    # TRUSTLINE
    # ============================================================
    
    def _menu_trustline(self):
        """Sottomenu trustline - CON FUNZIONI ISSUER AVANZATE"""
        while True:
            print(self.t("menu_trustline.n_gestione_trustline"))
            print(self.t("menu_trustline.1_mostra_trustline"))
            print(self.t("menu_trustline.2_crea_trustline"))
            print(self.t("menu_trustline.3_rimuovi_trustline"))
            print(self.t("menu_trustline.4_info_trustline"))
            print(self.t("menu_trustline.5_autorizza_emittente"))
            print(self.t("menu_trustline.6_revoca_autorizzazione_emittente"))
            print(self.t("menu_trustline.7_blocca_rippling"))
            print(self.t("menu_trustline.8_permetti_rippling"))
            print(self.t("menu_trustline.9_modifica_limite"))
            print(self.t("menu_trustline.10_verifica_stato"))
            print(" 11) Freeze trustline (XRP)")
            print(" 12) Unfreeze trustline (XRP)")
            print(" 13) Allow Trustor (Issuer)")
            print(" 14) Revoke Trustor (Issuer)")
            print(" 15) Set Issuer Flag")
            print(" 16) Get Issuer Flags")
            print(self.t("menu_trustline.17_info_issuer"))
            print(self.t("menu_trustline.0_torna_al_menu_principale"))
            
            sub = input(self.t("menu_trustline.nscelta")).strip()
            
            if sub == '0':
                break
            elif sub == '1':
                self._cmd_trustlines()
            elif sub == '2':
                self._cmd_trustline_create()
            elif sub == '3':
                self._cmd_trustline_remove()
            elif sub == '4':
                self._cmd_trustline_info()
            elif sub == '5':
                self._cmd_trustline_authorize()
            elif sub == '6':
                self._cmd_trustline_unauthorize()
            elif sub == '7':
                self._cmd_trustline_no_ripple()
            elif sub == '8':
                self._cmd_trustline_clear_no_ripple()
            elif sub == '9':
                self._cmd_trustline_modify_limit()
            elif sub == '10':
                self._cmd_trustline_check_status()
            elif sub == '11':
                self._cmd_trustline_freeze()
            elif sub == '12':
                self._cmd_trustline_unfreeze()
            elif sub == '13':
                self._cmd_trustline_allow_trustor()
            elif sub == '14':
                self._cmd_trustline_revoke_trustor()
            elif sub == '15':
                self._cmd_trustline_set_issuer_flag()
            elif sub == '16':
                self._cmd_trustline_get_issuer_flags()
            elif sub == '17':
                self._cmd_trustline_issuer_info()
            else:
                print_red(self.t("menu_trustline.scelta_non_valida"))
    
    def _cmd_trustlines(self):
        """Mostra trustline - CON INDIRIZZI COMPLETI E STATO RIPPLING"""
        result = self.backend.get_trustlines()
        if not result.get("success"):
            print_red(self.t("cmd_trustlines.result_get_message_errore", arg1=result.get('message', 'Errore')))
            return
        
        trustlines = result.get("trustlines", [])
        if not trustlines:
            print_yellow(self.t("cmd_trustlines.nessuna_trustline_trovata"))
            return
        
        network = "MAINNET" if self.backend.get_network() == "mainnet" else "TESTNET"
        crypto = self.backend.get_crypto_type()
        
        # Calcola larghezze DINAMICHE - NON TRONCA NULLA!
        max_asset = max(len(tl.get('currency', tl.get('asset_code', '???'))) for tl in trustlines)
        max_issuer = max(len(tl.get('issuer', tl.get('asset_issuer', 'N/A'))) for tl in trustlines)
        max_balance = max(len(f"{tl.get('balance', 0):.6f}".rstrip('0').rstrip('.')) for tl in trustlines)
        max_limit = max(len(f"{tl.get('limit', 0):.0f}") for tl in trustlines)
        
        max_asset = max(max_asset, 10)
        max_issuer = max(max_issuer, 35)
        max_balance = max(max_balance, 10)
        max_limit = max(max_limit, 10)
        
        print_bold(self.t("cmd_trustlines.n_trustlines_crypto_su_network", crypto=crypto, network=network))
        print("=" * (max_asset + max_issuer + max_balance + max_limit + 45))
        print(f"{'#':<4} {'Asset':<{max_asset+2}} {'Issuer':<{max_issuer+2}} {'Balance':<{max_balance+4}} {'Limit':<{max_limit+4}} {'Ripple':<12} {'Status'}")
        print("-" * (max_asset + max_issuer + max_balance + max_limit + 45))
        
        for i, tl in enumerate(trustlines, 1):
            asset = tl.get('currency', tl.get('asset_code', '???'))
            issuer = tl.get('issuer', tl.get('asset_issuer', 'N/A'))  # INDIRIZZO COMPLETO!
            balance = tl.get('balance', 0)
            limit = tl.get('limit', 0)
            is_active = tl.get('is_active', False)
            no_ripple = tl.get('no_ripple', False)
            
            bal_str = f"{balance:.6f}".rstrip('0').rstrip('.')
            if not bal_str:
                bal_str = "0"
            
            lim_str = f"{limit:.0f}"
            
            if is_active:
                status = "✅ Active"
            elif balance > 0:
                status = "⚠️ Has balance"
            else:
                status = "⏳ Pending"
            
            ripple_status = "🔒 Bloccato" if no_ripple else "🔓 Attivo"
            
            print(f"{i:<4} {asset:<{max_asset+2}} {issuer:<{max_issuer+2}} {bal_str:<{max_balance+4}} {lim_str:<{max_limit+4}} {ripple_status:<12} {status}")
        
        print("=" * (max_asset + max_issuer + max_balance + max_limit + 45))
        print(f"Total: {len(trustlines)} trustlines")
        print("=" * (max_asset + max_issuer + max_balance + max_limit + 45))
    
    def _cmd_trustline_create(self):
        """Crea trustline"""
        asset = input(self.t("cmd_trustline_create.asset_es_rlusd")).strip()
        issuer = input("Issuer address: ").strip()
        try:
            limit = float(input(self.t("cmd_trustline_create.limite_0_per_rimuovere")).strip() or "0")
        except ValueError:
            limit = 0
        result = self.backend.create_trustline(asset, issuer, limit)
        if result.get("success"):
            print_green(self.t("cmd_trustline_create.trustline_creata_per_asset", asset=asset))
            print(f"   Hash: {result.get('hash', 'N/A')}")
        else:
            print_red(self.t("cmd_trustline_create.result_get_message_errore", arg1=result.get('message', 'Errore')))
    
    def _cmd_trustline_remove(self):
        """Rimuovi trustline"""
        asset = input("Asset: ").strip()
        issuer = input("Issuer address: ").strip()
        result = self.backend.remove_trustline(asset, issuer)
        if result.get("success"):
            print_green(self.t("cmd_trustline_remove.trustline_rimossa_per_asset", asset=asset))
        else:
            print_red(self.t("cmd_trustline_remove.result_get_message_errore", arg1=result.get('message', 'Errore')))
    
    def _cmd_trustline_info(self):
        """Info trustline - MOSTRA DETTAGLI AGGIUNTIVI CON RIPPLING"""
        asset = input("Asset: ").strip()
        issuer = input(self.t("cmd_trustline_info.issuer_opzionale")).strip() or None
        result = self.backend.get_trustline_info(asset, issuer)
        
        if result.get("success"):
            no_ripple = result.get('no_ripple', False)
            
            print_bold(self.t("cmd_trustline_info.n_info_trustline_asset", asset=asset))
            print("=" * 60)
            print(f"   Asset:        {result.get('asset', 'N/A')}")
            print(f"   Issuer:       {result.get('issuer', 'N/A')}")
            print(f"   Balance:      {result.get('balance', 0):.6f}")
            print(f"   Limit:        {result.get('limit', 0):.6f}")
            print(self.t("cmd_trustline_info.status_attiva_if_result_get_is_active_el", arg1='✅ Attiva' if result.get('is_active') else '⏳ In attesa'))
            
            # ✅ DETTAGLI AGGIUNTIVI
            if result.get('authorized'):
                print(self.t("cmd_trustline_info.authorized_s"))
            else:
                print(f"   Authorized:   ❌ No")
            
            if result.get('peer_authorized'):
                print(self.t("cmd_trustline_info.peer_auth_s"))
            else:
                print(f"   Peer Auth:    ❌ No")
            
            # ✅ STATO RIPPLING
            if no_ripple:
                print(self.t("cmd_trustline_info.ripple_bloccato_no_ripple"))
            else:
                print(self.t("cmd_trustline_info.ripple_attivo_ripple_ok"))
            
            print("=" * 60)
        else:
            print_red(self.t("cmd_trustline_info.result_get_message_errore", arg1=result.get('message', 'Errore')))
    
    def _cmd_trustline_authorize(self):
        """Autorizza emittente"""
        asset = input("Asset: ").strip()
        issuer = input("Issuer: ").strip()
        result = self.backend.authorize_trustline(asset, issuer)
        if result.get("success"):
            print_green(self.t("cmd_trustline_authorize.result_get_message_operazione_completata", arg1=result.get('message', 'Operazione completata')))
            if result.get('hash'):
                print(f"   Hash: {result.get('hash', 'N/A')}")
        else:
            error = result.get('error', result.get('message', 'Errore sconosciuto'))
            print_red(f"❌ {error}")

    def _cmd_trustline_unauthorize(self):
        """Revoca autorizzazione emittente"""
        asset = input("Asset: ").strip()
        issuer = input("Issuer: ").strip()
        result = self.backend.unauthorize_trustline(asset, issuer)
        if result.get("success"):
            print_green(self.t("cmd_trustline_unauthorize.autorizzazione_revocata_per_asset", asset=asset))
            if result.get('hash'):
                print(f"   Hash: {result.get('hash', 'N/A')}")
        else:
            print_red(self.t("cmd_trustline_unauthorize.result_get_message_errore", arg1=result.get('message', 'Errore')))

    def _cmd_trustline_no_ripple(self):
        """Blocca rippling - CON SELEZIONE INTERATTIVA"""
        result = self.backend.get_trustlines()
        if not result.get("success") or not result.get("trustlines"):
            print_red(self.t("cmd_trustline_no_ripple.nessuna_trustline_trovata"))
            return
        
        trustlines = result.get("trustlines")
        print(self.t("cmd_trustline_no_ripple.n_seleziona_trustline"))
        for i, tl in enumerate(trustlines, 1):
            print(f"  {i}. {tl.get('currency', '???')} - {tl.get('issuer', 'N/A')}")
        
        choice = input(self.t("cmd_trustline_no_ripple.n_numero")).strip()
        if not choice.isdigit():
            print_red(self.t("cmd_trustline_no_ripple.numero_non_valido"))
            return
        
        idx = int(choice) - 1
        if idx < 0 or idx >= len(trustlines):
            print_red(self.t("cmd_trustline_no_ripple.indice_non_valido"))
            return
        
        tl = trustlines[idx]
        asset = tl.get('currency', '')
        issuer = tl.get('issuer', '')
        
        if tl.get('no_ripple', False):
            print_yellow(self.t("cmd_trustline_no_ripple.ripple_gi_bloccato_per_asset", asset=asset))
            return
        
        result = self.backend.set_no_ripple(asset, issuer)
        if result.get("success"):
            print_green(self.t("cmd_trustline_no_ripple.ripple_bloccato_per_asset", asset=asset))
            print(f"   Hash: {result.get('hash', 'N/A')}")
        else:
            print_red(self.t("cmd_trustline_no_ripple.result_get_message_errore", arg1=result.get('message', 'Errore')))

    def _cmd_trustline_clear_no_ripple(self):
        """Permetti rippling - CON SELEZIONE INTERATTIVA"""
        result = self.backend.get_trustlines()
        if not result.get("success") or not result.get("trustlines"):
            print_red(self.t("cmd_trustline_clear_no_ripple.nessuna_trustline_trovata"))
            return
        
        trustlines = result.get("trustlines")
        print(self.t("cmd_trustline_clear_no_ripple.n_seleziona_trustline"))
        for i, tl in enumerate(trustlines, 1):
            print(f"  {i}. {tl.get('currency', '???')} - {tl.get('issuer', 'N/A')}")
        
        choice = input(self.t("cmd_trustline_clear_no_ripple.n_numero")).strip()
        if not choice.isdigit():
            print_red(self.t("cmd_trustline_clear_no_ripple.numero_non_valido"))
            return
        
        idx = int(choice) - 1
        if idx < 0 or idx >= len(trustlines):
            print_red(self.t("cmd_trustline_clear_no_ripple.indice_non_valido"))
            return
        
        tl = trustlines[idx]
        asset = tl.get('currency', '')
        issuer = tl.get('issuer', '')
        
        if not tl.get('no_ripple', False):
            print_yellow(self.t("cmd_trustline_clear_no_ripple.ripple_gi_attivo_per_asset", asset=asset))
            return
        
        result = self.backend.clear_no_ripple(asset, issuer)
        if result.get("success"):
            print_green(self.t("cmd_trustline_clear_no_ripple.ripple_permesso_per_asset", asset=asset))
            print(f"   Hash: {result.get('hash', 'N/A')}")
        else:
            print_red(self.t("cmd_trustline_clear_no_ripple.result_get_message_errore", arg1=result.get('message', 'Errore')))

    def _cmd_trustline_modify_limit(self):
        """Modifica limite"""
        asset = input("Asset: ").strip()
        issuer = input("Issuer: ").strip()
        try:
            new_limit = float(input(self.t("cmd_trustline_modify_limit.nuovo_limite")).strip())
        except:
            print_red(self.t("cmd_trustline_modify_limit.limite_non_valido"))
            return
        result = self.backend.modify_trustline_limit(asset, issuer, new_limit)
        if result.get("success"):
            print_green(self.t("cmd_trustline_modify_limit.limite_modificato_per_asset", asset=asset))
            print(f"   Hash: {result.get('hash', 'N/A')}")
        else:
            print_red(self.t("cmd_trustline_modify_limit.result_get_message_errore", arg1=result.get('message', 'Errore')))

    def _cmd_trustline_check_status(self):
        """Verifica stato - CON RIPPLING"""
        asset = input("Asset: ").strip()
        issuer = input("Issuer: ").strip()
        result = self.backend.check_trustline_status(asset, issuer)
        if result.get("success"):
            print_bold(self.t("cmd_trustline_check_status.n_stato_trustline_asset", asset=asset))
            print("=" * 60)
            print(f"   Balance:      {result.get('balance', 0):.6f}")
            print(f"   Limit:        {result.get('limit', 0):.6f}")
            print(self.t("cmd_trustline_check_status.disponibile_result_get_available_0_6f", arg1=result.get('available', 0)))
            print(f"   Authorized:   {'✅' if result.get('authorized') else '❌'}")
            print(f"   Peer Auth:    {'✅' if result.get('peer_authorized') else '❌'}")
            print(self.t("cmd_trustline_check_status.ripple_result_get_rippling_status_attivo", arg1=result.get('rippling_status', '🔓 Attivo')))
            print(self.t("cmd_trustline_check_status.stato_result_get_message_n_a", arg1=result.get('message', 'N/A')))
            print("=" * 60)
        else:
            print_red(self.t("cmd_trustline_check_status.result_get_message_errore", arg1=result.get('message', 'Errore')))

    def _cmd_trustline_freeze(self):
        """❄Congela trustline (solo XRP)"""
        if not self.backend.has_manager():
            print_red(self.t("cmd_trustline_freeze.wallet_non_caricato"))
            return
        
        if self.backend.get_crypto_type() != "XRP":
            print_red(self.t("cmd_trustline_freeze.operazione_disponibile_solo_per_xrp"))
            return
        
        # Mostra trustline disponibili
        result = self.backend.get_trustlines()
        if not result.get("success") or not result.get("trustlines"):
            print_red(self.t("cmd_trustline_freeze.nessuna_trustline_trovata"))
            return
        
        trustlines = result.get("trustlines")
        print(self.t("cmd_trustline_freeze.n_seleziona_trustline_da_congelare"))
        for i, tl in enumerate(trustlines, 1):
            print(f"  {i}. {tl.get('currency', '???')} - {tl.get('issuer', 'N/A')}")
        
        choice = input(self.t("cmd_trustline_freeze.n_numero")).strip()
        if not choice.isdigit():
            print_red(self.t("cmd_trustline_freeze.numero_non_valido"))
            return
        
        idx = int(choice) - 1
        if idx < 0 or idx >= len(trustlines):
            print_red(self.t("cmd_trustline_freeze.indice_non_valido"))
            return
        
        tl = trustlines[idx]
        asset = tl.get('currency', '')
        issuer = tl.get('issuer', '')
        
        result = self.backend.freeze_trustline(asset, issuer)
        if result.get("success"):
            print_green(self.t("cmd_trustline_freeze.trustline_asset_congelata", asset=asset))
            if result.get('hash'):
                print(f"   Hash: {result.get('hash', 'N/A')}")
        else:
            print_red(self.t("cmd_trustline_freeze.result_get_message_errore", arg1=result.get('message', 'Errore')))

    def _cmd_trustline_unfreeze(self):
        """Scongela trustline (solo XRP)"""
        if not self.backend.has_manager():
            print_red(self.t("cmd_trustline_unfreeze.wallet_non_caricato"))
            return
        
        if self.backend.get_crypto_type() != "XRP":
            print_red(self.t("cmd_trustline_unfreeze.operazione_disponibile_solo_per_xrp"))
            return
        
        result = self.backend.get_trustlines()
        if not result.get("success") or not result.get("trustlines"):
            print_red(self.t("cmd_trustline_unfreeze.nessuna_trustline_trovata"))
            return
        
        trustlines = result.get("trustlines")
        print(self.t("cmd_trustline_unfreeze.n_seleziona_trustline_da_scongelare"))
        for i, tl in enumerate(trustlines, 1):
            print(f"  {i}. {tl.get('currency', '???')} - {tl.get('issuer', 'N/A')}")
        
        choice = input(self.t("cmd_trustline_unfreeze.n_numero")).strip()
        if not choice.isdigit():
            print_red(self.t("cmd_trustline_unfreeze.numero_non_valido"))
            return
        
        idx = int(choice) - 1
        if idx < 0 or idx >= len(trustlines):
            print_red(self.t("cmd_trustline_unfreeze.indice_non_valido"))
            return
        
        tl = trustlines[idx]
        asset = tl.get('currency', '')
        issuer = tl.get('issuer', '')
        
        result = self.backend.unfreeze_trustline(asset, issuer)
        if result.get("success"):
            print_green(self.t("cmd_trustline_unfreeze.trustline_asset_scongelata", asset=asset))
            if result.get('hash'):
                print(f"   Hash: {result.get('hash', 'N/A')}")
        else:
            print_red(self.t("cmd_trustline_unfreeze.result_get_message_errore", arg1=result.get('message', 'Errore')))

    def _cmd_trustline_allow_trustor(self):
        """Issuer: autorizza un trustor"""
        if not self.backend.has_manager():
            print_red(self.t("cmd_trustline_allow_trustor.wallet_non_caricato"))
            return
        
        print("\nALLOW TRUSTOR (Issuer)")
        print(self.t("cmd_trustline_allow_trustor.nota_devi_essere_l_emittente_del_token"))
        print("")
        
        asset = input("Asset code: ").strip()
        if not asset:
            print_red(self.t("cmd_trustline_allow_trustor.asset_richiesto"))
            return
        
        issuer = input(self.t("cmd_trustline_allow_trustor.issuer_il_tuo_indirizzo")).strip()
        if not issuer:
            print_red(self.t("cmd_trustline_allow_trustor.indirizzo_issuer_richiesto"))
            return
        
        trustor = input(self.t("cmd_trustline_allow_trustor.trustor_address_indirizzo_del_detentore")).strip()
        if not trustor:
            print_red(self.t("cmd_trustline_allow_trustor.indirizzo_trustor_richiesto"))
            return
        
        result = self.backend.allow_trust_issuer(asset, issuer, trustor)
        if result.get("success"):
            print_green(self.t("cmd_trustline_allow_trustor.trustor_autorizzato_per_asset", asset=asset))
            if result.get('hash'):
                print(f"   Hash: {result.get('hash', 'N/A')}")
        else:
            print_red(self.t("cmd_trustline_allow_trustor.result_get_message_errore", arg1=result.get('message', 'Errore')))

    def _cmd_trustline_revoke_trustor(self):
        """❌ Issuer: revoca autorizzazione"""
        if not self.backend.has_manager():
            print_red(self.t("cmd_trustline_revoke_trustor.wallet_non_caricato"))
            return
        
        print("\n❌ REVOKE TRUSTOR (Issuer)")
        print(self.t("cmd_trustline_revoke_trustor.nota_su_xrp_la_revoca_diretta_non_suppor"))
        print(self.t("cmd_trustline_revoke_trustor.il_trustor_deve_rimuovere_la_trustline"))
        print(self.t("cmd_trustline_revoke_trustor.su_xlm_la_revoca_possibile"))
        print("")
        
        asset = input("Asset code: ").strip()
        if not asset:
            print_red(self.t("cmd_trustline_revoke_trustor.asset_richiesto"))
            return
        
        issuer = input(self.t("cmd_trustline_revoke_trustor.issuer_il_tuo_indirizzo")).strip()
        if not issuer:
            print_red(self.t("cmd_trustline_revoke_trustor.indirizzo_issuer_richiesto"))
            return
        
        trustor = input("Trustor address: ").strip()
        if not trustor:
            print_red(self.t("cmd_trustline_revoke_trustor.indirizzo_trustor_richiesto"))
            return
        
        result = self.backend.revoke_trust_issuer(asset, issuer, trustor)
        if result.get("success"):
            print_green(self.t("cmd_trustline_revoke_trustor.autorizzazione_revocata_per_asset", asset=asset))
            if result.get('hash'):
                print(f"   Hash: {result.get('hash', 'N/A')}")
        else:
            print_red(self.t("cmd_trustline_revoke_trustor.result_get_message_errore", arg1=result.get('message', 'Errore')))

    def _cmd_trustline_set_issuer_flag(self):
        """🏳️ Imposta/rimuove flag per diventare issuer"""
        if not self.backend.has_manager():
            print_red(self.t("cmd_trustline_set_issuer_flag.wallet_non_caricato"))
            return
        
        
        print(self.t("cmd_trustline_set_issuer_flag.n_imposta_flag_issuer"))
        print("=" * 50)
        
        if self.backend.get_crypto_type() == "XRP":
            print(self.t("cmd_trustline_set_issuer_flag.flag_disponibili"))
            print(self.t("cmd_trustline_set_issuer_flag.1_requireauth_richiedi_autorizzazione_pe"))
            print(self.t("cmd_trustline_set_issuer_flag.2_requiredest_richiedi_destination_tag_p"))
            print(self.t("cmd_trustline_set_issuer_flag.3_disallowxrp_non_permettere_invio_xrp_a"))
            print("")
            choice = input(self.t("cmd_trustline_set_issuer_flag.scegli_flag_1_3")).strip()
            
            flag_map = {
                "1": "RequireAuth",
                "2": "RequireDest",
                "3": "DisallowXRP"
            }
            
            if choice not in flag_map:
                print_red(self.t("cmd_trustline_set_issuer_flag.scelta_non_valida"))
                return
            
            flag_name = flag_map[choice]
        else:
            print(self.t("cmd_trustline_set_issuer_flag.flag_disponibili_2"))
            print(self.t("cmd_trustline_set_issuer_flag.1_auth_required_richiedi_autorizzazione_"))
            print(self.t("cmd_trustline_set_issuer_flag.2_auth_revocable_permetti_revoca_autoriz"))
            print(self.t("cmd_trustline_set_issuer_flag.3_auth_clawback_enabled_permetti_clawbac"))
            print("")
            choice = input(self.t("cmd_trustline_set_issuer_flag.scegli_flag_1_3_2")).strip()
            
            flag_map = {
                "1": "auth_required",
                "2": "auth_revocable",
                "3": "auth_clawback_enabled"
            }
            
            if choice not in flag_map:
                print_red(self.t("cmd_trustline_set_issuer_flag.scelta_non_valida_2"))
                return
            
            flag_name = flag_map[choice]
        
        enable_str = input(self.t("cmd_trustline_set_issuer_flag.attivare_flag_name_s_n", flag_name=flag_name)).strip().lower()
        enable = enable_str == 's'
        
        result = self.backend.set_issuer_flag(flag_name, enable)
        if result.get("success"):
            print_green(self.t("cmd_trustline_set_issuer_flag.flag_flag_name_attivato_if_enable_else_d", flag_name=flag_name, arg2='attivato' if enable else 'disattivato'))
            if result.get('hash'):
                print(f"   Hash: {result.get('hash', 'N/A')}")
        else:
            print_red(self.t("cmd_trustline_set_issuer_flag.result_get_message_errore", arg1=result.get('message', 'Errore')))

    def _cmd_trustline_get_issuer_flags(self):
        """📊 Mostra stato flag issuer"""
        if not self.backend.has_manager():
            print_red(self.t("cmd_trustline_get_issuer_flags.wallet_non_caricato"))
            return
        
        result = self.backend.get_issuer_flags()
        if result.get("success"):
            flags = result.get("flags", {})
            
            print_bold(self.t("cmd_trustline_get_issuer_flags.n_stato_flag_issuer"))
            print("=" * 50)
            for flag_name, is_enabled in flags.items():
                status = "✅ ON" if is_enabled else "❌ OFF"
                print(f"   {flag_name:<25} {status}")
            print("=" * 50)
        else:
            print_red(self.t("cmd_trustline_get_issuer_flags.result_get_message_errore", arg1=result.get('message', 'Errore')))

    def _cmd_trustline_issuer_info(self):
        """Mostra informazioni sull'issuer di una trustline o su un indirizzo specifico"""
        result = self.backend.get_trustlines()
        if not result.get("success") or not result.get("trustlines"):
            print_red(self.t("cmd_trustline_issuer_info.nessuna_trustline_trovata"))
            return
        
        trustlines = result.get("trustlines")
        print(self.t("cmd_trustline_issuer_info.n_seleziona_trustline_per_vedere_info_is"))
        for i, tl in enumerate(trustlines, 1):
            asset = tl.get('currency', tl.get('asset_code', '???'))
            issuer = tl.get('issuer', tl.get('asset_issuer', 'N/A'))
            print(f"  {i}. {asset} - {issuer}")
        
        print(self.t("cmd_trustline_issuer_info.0_inserisci_indirizzo_manualmente"))
        choice = input(self.t("cmd_trustline_issuer_info.n_numero")).strip()
        
        if choice == '0':
            issuer_address = input(self.t("cmd_trustline_issuer_info.indirizzo_issuer")).strip()
            if not issuer_address:
                return
        elif choice.isdigit():
            idx = int(choice) - 1
            if idx < 0 or idx >= len(trustlines):
                print_red(self.t("cmd_trustline_issuer_info.indice_non_valido"))
                return
            issuer_address = trustlines[idx].get('issuer', trustlines[idx].get('asset_issuer', ''))
        else:
            print_red(self.t("cmd_trustline_issuer_info.scelta_non_valida"))
            return
        
        # Chiama il backend per le info issuer
        info = self.backend.get_issuer_info(issuer_address)
        if info.get("success"):
            print_bold(self.t("cmd_trustline_issuer_info.n_info_issuer_issuer_address", issuer_address=issuer_address))
            print("=" * 60)
            print(f"   Balance XRP: {info.get('balance_xrp', 0):.6f}")
            print(f"   Sequence:    {info.get('sequence', 'N/A')}")
            print(f"   Flags:")
            for flag, enabled in info.get("flags", {}).items():
                print(f"      {flag:<20} {'✅ ON' if enabled else '❌ OFF'}")
            print("=" * 60)
        else:
            print_red(self.t("cmd_trustline_issuer_info.info_get_message_errore", arg1=info.get('message', 'Errore')))

    

    # ============================================================
    # TOKEN
    # ============================================================
    
    def _cmd_send(self):
        """Invia pagamento XRP/XLM con memo e destination tag"""
        to_addr = input(self.t("cmd_send.indirizzo_destinatario_2")).strip()
        if not to_addr:
            print_red(self.t("cmd_send.indirizzo_destinatario_obbligatorio_2"))
            return

        try:
            amount = float(input(self.t("cmd_send.ammontare_2")).strip())
            if amount <= 0:
                print_red(self.t("cmd_send.l_ammontare_deve_essere_maggiore_di_zero_2"))
                return
        except ValueError:
            print_red(self.t("cmd_send.ammontare_non_valido_usa_il_punto_come_s_2"))
            return

        memo = input(self.t("cmd_send.memo_opzionale_2")).strip()
        
        # ✅ NUOVO: Chiedi Destination Tag (solo per XRP)
        destination_tag = None
        if self.backend.get_crypto_type() == "XRP":
            tag_input = input(self.t("cmd_send.destination_tag_opzionale_numero")).strip()
            if tag_input:
                try:
                    destination_tag = int(tag_input)
                except:
                    print_red(self.t("cmd_send.destination_tag_non_valido_deve_essere_u"))
                    return

        # --- Anteprima fee prima dell'invio ---
        est = {}
        try:
            est = self.backend.get_fee_estimate() or {}
        except Exception as e:
            est = {"success": False, "message": str(e)}
        unit = est.get("fee_unit") or "XRP"
        if est.get("success") and est.get("fee") is not None:
            try:
                fee_val = float(est.get("fee"))
            except Exception:
                fee_val = 0.0
            fee_str = f"{fee_val:.6f} {unit}"
            total_str = f"{(amount + fee_val):.6f} {unit}"
        else:
            fee_str = f"{self.t('cmd_send.fee_non_stimabile')} ({str(est.get('message', ''))[:40]})"
            total_str = "-"
        print()
        print(f"  {self.t('cmd_send.riepilogo_destinatario')}: {to_addr}")
        print(f"  {self.t('cmd_send.riepilogo_importo')}: {amount} {unit}")
        print(f"  {self.t('cmd_send.riepilogo_fee')}: {fee_str}")
        print(f"  {self.t('cmd_send.riepilogo_totale')}: {total_str}")
        if destination_tag is not None:
            print(f"  Destination tag: {destination_tag}")
        if memo:
            print(f"  Memo: {memo}")
        if input(self.t("cmd_send.conferma_invio_s_n")).strip().lower() not in ("s", "y"):
            print_red(self.t("cmd_send.invio_annullato"))
            return

        result = self.backend.send_payment(to_addr, amount, memo, encrypt_memo=False, destination_tag=destination_tag)

        if result.get("success"):
            print_green(self.t("cmd_send.pagamento_inviato_2"))
            print(f"   Hash: {result.get('tx_hash', 'N/A')}")
            if result.get("tx_hash"):
                network = self.backend.get_network()
                if network == "mainnet":
                    explorer = f"https://xrpscan.com/tx/{result['tx_hash']}"
                else:
                    explorer = f"https://testnet.xrpl.org/transactions/{result['tx_hash']}"
                print(f"   🔗 {explorer}")
        else:
            print_red(self.t("cmd_send.result_get_message_errore_sconosciuto_2", arg1=result.get('message', 'Errore sconosciuto')))
    
    # ============================================================
    # RETICULUM
    # ============================================================
    
    def _menu_reticulum(self):
        while True:
            gateway_result = self.backend.get_gateway_status()
            gateway_status = gateway_result.get("status", {}) if gateway_result.get("success") else {}
            
            status = self.backend.get_status()
            internet_status = "🌐 ON" if self.backend.use_internet else "📡 OFF (Reticulum)"
            
            tor_status = "🧅 ON" if self.backend.use_tor else "🧅 OFF"
            tor_reachable = "✅" if self.backend._test_tor() else "❌"
            
            if self.backend.use_internet:
                ip_info = self.backend.get_ip_status()
                ip = ip_info.get("ip", "N/A")
                ip_display = f"{ip} ({tor_status})"
            else:
                ip_display = "⛔ N/A (Reticulum)"
            
            print("\n" + "=" * 50)
            print("  📡 RETICULUM")
            print("=" * 50)
            print(f"  Gateway Name:   {gateway_status.get('name') or 'UNKNOWN'}")
            print(f"  Gateway:        {'✅ Active' if status.get('gateway_active') else '❌ Stopped'}")
            print(f"  Known peers:    {status.get('wallet_count', 0)}")
            print(f"  Internet mode:  {internet_status}")
            print(f"  TOR:            {tor_status} {tor_reachable}")
            print(f"  Public IP:      {ip_display}")

            print("\n" + "-" * 50)
            print("  1) Gateway status")
            print("  2) Start gateway")
            print("  3) Stop gateway")
            print("  4) Discover gateways")
            print("  5) Discover wallets")
            print("  6) Peer metrics")
            print("  7) Best gateway")
            print("  8) Request gateway info")
            print("  9) Test all gateways")
            print(" 10) 🌐 Toggle internet (use Reticulum)")
            print(" 11) 🧅 Toggle TOR (use anonymous network)")
            print(" 12) 🗑️ Remove gateway manually")
            print("  0) Return to main menu")
            print("-" * 50)
            
            sub = input("\nChoice: ").strip()
            
            if sub == '0':
                break
            elif sub == '1':
                self._cmd_gateway_status()
            elif sub == '2':
                self._cmd_gateway_start()
            elif sub == '3':
                self._cmd_gateway_stop()
            elif sub == '4':
                self._cmd_discover_gateways()
            elif sub == '5':
                self._cmd_discover_wallets()
            elif sub == '6':
                self._cmd_peer_metrics()
            elif sub == '7':
                self._cmd_best_gateway()
            elif sub == '8':
                self._cmd_request_info()
            elif sub == '9':
                self._cmd_test_gateways()
            elif sub == '10':
                self._cmd_toggle_internet()
            elif sub == '11':
                self._cmd_toggle_tor()
            elif sub == '12':
                self._cmd_remove_gateway()
            else:
                print_red("❌ Invalid choice")
    
    def _cmd_gateway_status(self):
        """Gateway status with IP and TOR status"""
        result = self.backend.get_gateway_status()
        if result.get("success"):
            status = result.get("status", {})
            
            tor_reachable = "✅" if self.backend._test_tor() else "❌"
            
            print_bold("\n📊 GATEWAY STATUS")
            print("=" * 60)
            print(f"   Name:           {(status.get('name') or 'UNKNOWN')}")
            print(f"   Running:        {status.get('running', False)}")
            print(f"   Gateway:        {status.get('is_gateway', False)}")
            print(f"   PID:            {status.get('pid', 'N/A')}")
            if status.get('started_at'):
                print(f"   Started:        {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(status['started_at']))}")
            print(f"   Gateway Address: {status.get('gateway_address', 'N/A')}")
            print(f"   Wallet Address:  {status.get('wallet_address', 'N/A')}")
            print(f"   Gateway Count:   {status.get('gateway_count', 0)}")
            print(f"   Wallet Count:    {status.get('wallet_count', 0)}")
            
            public_ip = status.get('public_ip', 'N/A')
            use_tor = status.get('use_tor', False)
            internet_on = status.get('internet_on', True)
            
            tor_status = "🧅 TOR ON" if use_tor else "🌐 Direct"
            internet_status = "🌐 ON" if internet_on else "📡 OFF (Reticulum)"
            
            print(f"   TOR:            {tor_status} {tor_reachable}")
            print(self.t("cmd_gateway_status.ip_pubblico_public_ip_tor_status", public_ip=public_ip, tor_status=tor_status))
            print(f"   Internet:       {internet_status}")
            print("=" * 60)
        else:
            print_red(f"❌ {result.get('message', 'Error')}")
    
    def _cmd_gateway_start(self):
        """Avvia gateway"""
        result = self.backend.start_gateway()
        if result.get("success"):
            print_green(self.t("cmd_gateway_start.gateway_avviato"))
        else:
            print_red(self.t("cmd_gateway_start.result_get_message_errore", arg1=result.get('message', 'Errore')))
    
    def _cmd_gateway_stop(self):
        """Ferma gateway"""
        result = self.backend.stop_gateway()
        if result.get("success"):
            print_green(self.t("cmd_gateway_stop.gateway_fermato"))
        else:
            print_red(self.t("cmd_gateway_stop.result_get_message_errore", arg1=result.get('message', 'Errore')))
    
    def _cmd_discover_gateways(self):
        """Scopri gateway - FORMATTATO COME PRIMA"""
        result = self.backend.discover_gateways()
        
        if not result.get("success"):
            print_red(self.t("cmd_discover_gateways.result_get_message_errore", arg1=result.get('message', 'Errore')))
            return
        
        gateways = result.get("gateways", [])
        
        print_bold(self.t("cmd_discover_gateways.n_gateway_trovati_len_gateways", arg1=len(gateways)))
        print("=" * 100)
        print(self.t("cmd_discover_gateways.nome_20_hash_36_first_seen_20_last_seen_", arg1='Nome', arg2='Hash', arg3='First Seen', arg4='Last Seen', arg5='Hops'))
        print("-" * 100)
        
        for gw in gateways:
            name = (gw.get('name') or 'Sconosciuto')[:18]
            gw_id = gw.get('gateway_id', '?')
            first_seen = gw.get('first_seen')
            last_seen = gw.get('last_seen')
            
            first_str = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(first_seen)) if first_seen else 'Mai'
            last_str = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(last_seen)) if last_seen else 'Mai'
            hops = gw.get('hops', '?')
            
            print(f"{name:<20} {gw_id:<36} {first_str:<20} {last_str:<20} {hops:<6}")
        
        print("=" * 100)
        print(self.t("cmd_discover_gateways.totale_len_gateways_gateway_in_cache", arg1=len(gateways)))
        print("=" * 100)

    def _cmd_discover_wallets(self):
        """Scopri wallet - FORMATTATO COME PRIMA"""
        result = self.backend.discover_wallets()
        
        if not result.get("success"):
            print_red(self.t("cmd_discover_wallets.result_get_message_errore", arg1=result.get('message', 'Errore')))
            return
        
        wallets = result.get("wallets", [])
        
        print_bold(self.t("cmd_discover_wallets.n_wallet_trovati_len_wallets", arg1=len(wallets)))
        print("=" * 100)
        print(self.t("cmd_discover_wallets.nome_20_hash_36_first_seen_20_last_seen_", arg1='Nome', arg2='Hash', arg3='First Seen', arg4='Last Seen', arg5='Hops'))
        print("-" * 100)
        
        for w in wallets:
            name = (w.get('name') or 'Sconosciuto')[:18]
            w_id = w.get('wallet_id', '?')
            first_seen = w.get('first_seen')
            last_seen = w.get('last_seen')
            
            first_str = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(first_seen)) if first_seen else 'Mai'
            last_str = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(last_seen)) if last_seen else 'Mai'
            hops = w.get('hops', '?')
            
            print(f"{name:<20} {w_id:<36} {first_str:<20} {last_str:<20} {hops:<6}")
        
        print("=" * 100)
        print(self.t("cmd_discover_wallets.totale_len_wallets_wallet_in_cache", arg1=len(wallets)))
        print("=" * 100)
    
    def _cmd_peer_metrics(self):
        """Mostra metriche peer - VERSIONE CLI"""
        result = self.backend.get_peer_metrics()
        
        if not result.get("success"):
            print_red(self.t("cmd_peer_metrics.result_get_message_errore", arg1=result.get('message', 'Errore')))
            return
        
        peers = result.get("peers", [])
        stats = result.get("stats", {})
        
        if not peers:
            print_yellow(self.t("cmd_peer_metrics.nessun_peer_trovato"))
            return
        
        if self.backend.use_tor:
            print_blue(self.t("cmd_peer_metrics.tor_on_gateway_filtrati_per_tor_internet"))
        else:
            print_green(self.t("cmd_peer_metrics.tor_off_gateway_filtrati_per_internet"))
        
        print_bold(self.t("cmd_peer_metrics.n_peer_metriche_len_peers_peer", arg1=len(peers)))
        print("=" * 280)
        print(self.t("cmd_peer_metrics.3_nome_22_score_6_rel_6_rep_4_hops_5_rtt", arg1='#', arg2='Nome', arg3='Score', arg4='Rel', arg5='Rep', arg6='Hops', arg7='RTT', arg8='XRP', arg9='Stellar', arg10='Internet', arg11='TOR', arg12='Ultimo visto', arg13='ID', arg14='Assets'))
        print("-" * 280)
        
        for idx, p in enumerate(peers, 1):
            name = str((p.get('name') or 'UNKNOWN'))[:18]
            sc = round(p.get('_score', 0))
            rel = round(p.get('reliability', 0), 2)
            rep = p.get('reputation', 50)
            hops = str(p.get('hops', '?'))
            rtt = p.get('latency_ms')
            rtt_str = f"{rtt:.0f}ms" if rtt is not None else "?ms"
            
            if p.get('xrp_reachable'):
                xrp_lat = p.get('xrp_latency_ms')
                xrp_str = f"✅{xrp_lat:.0f}ms" if xrp_lat is not None else "✅ OK"
            else:
                xrp_str = "❌"
            
            if p.get('stellar_reachable'):
                stellar_lat = p.get('stellar_latency_ms')
                stellar_str = f"✅{stellar_lat:.0f}ms" if stellar_lat is not None else "✅ OK"
            else:
                stellar_str = "❌"
            
            internet = "🌐" if p.get('has_internet') else "📡"
            
            tor_enabled = p.get('tor_enabled', False)
            tor_reachable = p.get('tor_reachable', False)
            if tor_enabled and tor_reachable:
                tor_str = "🧅✅"
            elif tor_enabled:
                tor_str = "🧅❌"
            else:
                tor_str = "—"
            
            last_seen = format_time_ago(p.get('last_seen'))
            gw_id = p.get('gateway_id', 'N/A')[:36]
            
            assets = p.get('assets', [])
            if isinstance(assets, list):
                assets_str = ', '.join(assets[:3])
                if len(assets) > 3:
                    assets_str += f" +{len(assets)-3}"
            else:
                assets_str = str(assets)[:20]
            
            print(f"{idx:<3} {name:<20} {sc:<6} {rel:<6} {rep:<4} {hops:<5} {rtt_str:<8} {xrp_str:<14} {stellar_str:<14} {internet:<9} {tor_str:<6} {last_seen:<15} {gw_id:<36} {assets_str}")
        
        print("=" * 280)
        
        if stats:
            print(self.t("cmd_peer_metrics.n_statistiche"))
            print(self.t("cmd_peer_metrics.totale_peer_stats_get_total_peers_0", arg1=stats.get('total_peers', 0)))
            if stats.get('online_peers', 0) > 0:
                print(f"   Online: {stats.get('online_peers', 0)}")
            if stats.get('tor_peers', 0) > 0:
                print(self.t("cmd_peer_metrics.gateway_con_tor_stats_get_tor_peers", arg1=stats.get('tor_peers')))
            if stats.get('xrp_peers', 0) > 0:
                print(self.t("cmd_peer_metrics.gateway_con_xrp_stats_get_xrp_peers", arg1=stats.get('xrp_peers')))
            if stats.get('stellar_peers', 0) > 0:
                print(self.t("cmd_peer_metrics.gateway_con_stellar_stats_get_stellar_pe", arg1=stats.get('stellar_peers')))
            if stats.get('avg_latency_ms', 0) > 0:
                print(self.t("cmd_peer_metrics.latenza_media_round_stats_get_avg_latenc", arg1=round(stats.get('avg_latency_ms'), 0)))
        
        if peers:
            b = peers[0]
            print_bold(self.t("cmd_peer_metrics.n_miglior_peer_b_get_name_unknown", arg1=(b.get('name') or 'UNKNOWN')))
            print(f"   Hops: {b.get('hops', '?')} | RTT: {b.get('latency_ms', '?')}ms")
            print(f"   XRP: {'✅' if b.get('xrp_reachable') else '❌'} ({b.get('xrp_latency_ms', '?')}ms)")
            print(f"   Stellar: {'✅' if b.get('stellar_reachable') else '❌'} ({b.get('stellar_latency_ms', '?')}ms)")
            print(f"   Internet: {'✅' if b.get('has_internet') else '❌'}")
            tor_enabled = b.get('tor_enabled', False)
            tor_reachable = b.get('tor_reachable', False)
            if tor_enabled and tor_reachable:
                print(self.t("cmd_peer_metrics.tor_attivo_e_raggiungibile"))
            elif tor_enabled:
                print(self.t("cmd_peer_metrics.tor_attivo_ma_non_raggiungibile"))
            else:
                print(self.t("cmd_peer_metrics.tor_non_attivo"))
            if b.get('assets'):
                print(f"   Assets: {', '.join(b.get('assets', []))}")
    
    def _cmd_best_gateway(self):
        """Miglior gateway - MOSTRA TUTTE LE INFO"""
        asset = input(self.t("cmd_best_gateway.asset_es_rlusd")).strip()
        if not asset:
            print_red(self.t("cmd_best_gateway.specifica_un_asset"))
            return
        result = self.backend.get_best_gateway(asset)
        if result.get("success"):
            gw = result.get("gateway", {})
            if not gw:
                print_yellow(self.t("cmd_best_gateway.nessun_gateway_trovato_per_asset", asset=asset))
                return
            
            print_bold(self.t("cmd_best_gateway.n_miglior_gateway_per_asset_upper", arg1=asset.upper()))
            print("=" * 70)
            print(self.t("cmd_best_gateway.nome_gw_get_name_unknown", arg1=(gw.get('name') or 'UNKNOWN')))
            print(f"   Gateway ID:     {gw.get('gateway_id', 'N/A')}")
            print(f"   Hops:           {gw.get('hops', '?')}")
            print(f"   RTT Reticulum:  {gw.get('latency_ms', '?')}ms")
            print(self.t("cmd_best_gateway.reputazione_gw_get_reputation_50", arg1=gw.get('reputation', 50)))
            print(self.t("cmd_best_gateway.affidabilit_gw_get_reliability_0_2f", arg1=gw.get('reliability', 0)))
            print(f"   Internet:       {'✅' if gw.get('has_internet') else '❌'}")
            print(f"   Status:         {'✅ ONLINE' if gw.get('is_online') else '❌ OFFLINE'}")
            print("-" * 70)
            
            if gw.get('xrp_reachable'):
                print(self.t("cmd_best_gateway.xrp_raggiungibile_gw_get_xrp_latency_ms_", arg1=gw.get('xrp_latency_ms', '?')))
            else:
                print(self.t("cmd_best_gateway.xrp_non_raggiungibile"))
            
            if gw.get('stellar_reachable'):
                print(self.t("cmd_best_gateway.stellar_raggiungibile_gw_get_stellar_lat", arg1=gw.get('stellar_latency_ms', '?')))
            else:
                print(self.t("cmd_best_gateway.stellar_non_raggiungibile"))
            
            assets = gw.get('assets', [])
            if isinstance(assets, list) and assets:
                print(f"   Assets:         {', '.join(assets)}")
            
            networks = gw.get('networks', [])
            if isinstance(networks, list) and networks:
                print(f"   Networks:       {', '.join(networks)}")
            
            fee = gw.get('fee', 'N/A')
            fee_asset = gw.get('fee_asset', '')
            if fee != 'N/A':
                print(f"   Fee:            {fee} {fee_asset}")
            
            if gw.get('rssi') is not None:
                print(f"   RSSI:           {gw.get('rssi')}dBm")
            if gw.get('snr') is not None:
                print(f"   SNR:            {gw.get('snr')}dB")
            
            print("=" * 70)
        else:
            print_red(self.t("cmd_best_gateway.result_get_message_errore", arg1=result.get('message', 'Errore')))
    
    def _cmd_request_info(self):
        """Richiedi info a un gateway specifico - USA discover_gateways()"""
        if not self.backend.metrics:
            print_red(self.t("cmd_request_info.metriche_non_disponibili"))
            return
        
        result = self.backend.discover_gateways(active_only=False)
        
        if not result.get("success"):
            print_red(self.t("cmd_request_info.result_get_message_errore", arg1=result.get('message', 'Errore')))
            return
        
        gateways = result.get("gateways", [])
        
        my_id = self.backend.reticulum.gateway_address if hasattr(self.backend.reticulum, 'gateway_address') else None
        if my_id:
            gateways = [g for g in gateways if g.get('gateway_id') != my_id]
        
        if not gateways:
            print_yellow(self.t("cmd_request_info.solo_il_proprio_gateway_trovato_nessun_p"))
            return
        
        print_blue(self.t("cmd_request_info.gateway_disponibili"))
        print(self.t("cmd_request_info.trovati_len_gateways_gateway_escluso_se_", arg1=len(gateways)))
        for i, gw in enumerate(gateways, 1):
            name = (gw.get('name') or 'UNKNOWN')
            gw_id = gw.get('gateway_id', '?')
            hops = gw.get('hops', '?')
            rssi = gw.get('rssi')
            rssi_str = f" RSSI:{rssi:.1f}dBm" if rssi is not None else ""
            print(f"   {i}) {name} ({gw_id}) Hops:{hops}{rssi_str}")
        
        try:
            choice = input(self.t("cmd_request_info.nscegli_gateway_numero")).strip()
            if not choice:
                return
            
            idx = int(choice) - 1
            if 0 <= idx < len(gateways):
                gateway_id = gateways[idx].get('gateway_id')
                if gateway_id:
                    print_blue(self.t("cmd_request_info.richiedo_info_a_gateway_id", gateway_id=gateway_id))
                    result = self.backend.request_gateway_info(gateway_id)
                    
                    if result.get("success"):
                        peer = result.get("peer")
                        if peer:
                            self.backend._show_single_peer(peer)
                        else:
                            print_green(self.t("cmd_request_info.richiesta_inviata_e_risposta_ricevuta"))
                    else:
                        print_red(self.t("cmd_request_info.result_get_message_errore_2", arg1=result.get('message', 'Errore')))
                else:
                    print_red(self.t("cmd_request_info.gateway_id_non_valido"))
            else:
                print_red(self.t("cmd_request_info.scelta_non_valida"))
        except ValueError:
            print_red(self.t("cmd_request_info.inserisci_un_numero_valido"))
    
    def _cmd_test_gateways(self):
        """Testa tutti i gateway attivi"""
        print(self.t("cmd_test_gateways.n_test_di_tutti_i_gateway_attivi_in_cors"))
        print(self.t("cmd_test_gateways.questo_aggiorner_i_dati_dei_peer_nel_dat"))
        print(self.t("cmd_test_gateways.per_vedere_la_classifica_usa_6_peer_metr"))
        
        result = self.backend.test_all_gateways()
        
        if not result.get("success"):
            print_red(self.t("cmd_test_gateways.result_get_message_errore", arg1=result.get('message', 'Errore')))
            return
        
        results = result.get("results", [])
        
        if not results:
            print_yellow(self.t("cmd_test_gateways.nessun_gateway_attivo_trovato"))
            return
        
        print_bold(self.t("cmd_test_gateways.n_test_completato"))
        print("=" * 80)
        print(self.t("cmd_test_gateways.gateway_testati_result_get_count_0", arg1=result.get('count', 0)))
        print(self.t("cmd_test_gateways.risposte_ricevute_result_get_successful_", arg1=result.get('successful', 0)))
        print("=" * 80)
        
        print(self.t("cmd_test_gateways.n_risultati"))
        print("-" * 100)
        print(self.t("cmd_test_gateways.3_nome_20_reticulum_12_internet_10_tor_8", arg1='#', arg2='Nome', arg3='Reticulum', arg4='Internet', arg5='TOR', arg6='Hops'))
        print("-" * 100)
        
        for idx, r in enumerate(results, 1):
            reticulum_status = "✅ ONLINE" if r.get('status') == "✅ ONLINE" else "❌ OFFLINE"
            internet_status = "🌐 SI" if r.get('has_internet', False) else "📡 NO"
            tor_status = r.get('tor_status', '—')
            hops = r.get('hops', '?')
            
            print(f"{idx:<3} {(r.get('name') or 'UNKNOWN'):<20} {reticulum_status:<12} {internet_status:<10} {tor_status:<8} {hops:<6}")
        
        print("-" * 100)
        print(self.t("cmd_test_gateways.n_legenda"))
        print(self.t("cmd_test_gateways.reticulum_online_raggiungibile_via_rete_"))
        print(self.t("cmd_test_gateways.internet_si_gateway_ha_accesso_a_interne"))
        print(self.t("cmd_test_gateways.internet_no_gateway_non_ha_accesso_a_int"))
        print(self.t("cmd_test_gateways.tor_tor_attivo_e_raggiungibile"))
        print(self.t("cmd_test_gateways.tor_tor_attivo_ma_non_raggiungibile"))
        print(self.t("cmd_test_gateways.tor_tor_non_attivo"))
        
        print_green(self.t("cmd_test_gateways.n_dati_aggiornati_usa_6_peer_metriche_pe"))

    def _cmd_remove_gateway(self):
        """Rimuovi un gateway manualmente da announce_cache e gateway_peers"""
        print(self.t("cmd_remove_gateway.n_rimuovi_gateway_manualmente"))
        print("=" * 60)
        print(self.t("cmd_remove_gateway.questa_operazione_rimuove_il_gateway_da"))
        print(self.t("cmd_remove_gateway.announce_cache_db_annunci"))
        print(self.t("cmd_remove_gateway.gateway_peers_db_metriche"))
        print("")
        
        result = self.backend.discover_gateways(active_only=False)
        if not result.get("success"):
            print_red(self.t("cmd_remove_gateway.result_get_message_errore", arg1=result.get('message', 'Errore')))
            return
        
        gateways = result.get("gateways", [])
        if not gateways:
            print_yellow(self.t("cmd_remove_gateway.nessun_gateway_trovato"))
            return
        
        print(self.t("cmd_remove_gateway.gateway_disponibili"))
        print("-" * 80)
        print(self.t("cmd_remove_gateway.4_nome_20_id_38_last_seen", arg1='#', arg2='Nome', arg3='ID', arg4='Last Seen'))
        print("-" * 80)
        
        for i, gw in enumerate(gateways, 1):
            name = (gw.get('name') or 'UNKNOWN')[:18]
            gw_id = gw.get('gateway_id', '?')
            last_seen = gw.get('last_seen')
            if last_seen:
                last_str = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(last_seen))
            else:
                last_str = 'Mai'
            print(f"{i:<4} {name:<20} {gw_id:<38} {last_str}")
        
        print("-" * 80)
        print("")
        
        choice = input(self.t("cmd_remove_gateway.numero_gateway_da_rimuovere_o_invio_per_")).strip()
        if not choice:
            print_yellow(self.t("cmd_remove_gateway.operazione_annullata"))
            return
        
        try:
            idx = int(choice) - 1
            if idx < 0 or idx >= len(gateways):
                print_red(self.t("cmd_remove_gateway.numero_non_valido"))
                return
            
            gw = gateways[idx]
            gw_id = gw.get('gateway_id')
            name = (gw.get('name') or 'UNKNOWN')
            
            print(self.t("cmd_remove_gateway.n_stai_per_rimuovere_name_gw_id_16", name=name, arg2=gw_id[:16]))
            confirm = input(self.t("cmd_remove_gateway.confermi_s_n")).strip().lower()
            if confirm != 's':
                print_yellow(self.t("cmd_remove_gateway.operazione_annullata_2"))
                return
            
            result = self.backend.remove_gateway(gw_id)
            if result.get("success"):
                print_green(self.t("cmd_remove_gateway.result_get_message_rimosso_con_successo", arg1=result.get('message', 'Rimosso con successo')))
                if result.get("removed_from_announce"):
                    print(self.t("cmd_remove_gateway.rimosso_da_announce_cache_db"))
                if result.get("removed_from_peers"):
                    print(self.t("cmd_remove_gateway.rimosso_da_gateway_peers_db"))
            else:
                print_red(self.t("cmd_remove_gateway.result_get_message_errore_2", arg1=result.get('message', 'Errore')))
                
        except ValueError:
            print_red(self.t("cmd_remove_gateway.inserisci_un_numero_valido"))

    def _cmd_toggle_internet(self):
        """Toggle uso internet / reticulum"""
        current = self.backend.use_internet
        self.backend.set_use_internet(not current)
        if current:
            print_green(self.t("cmd_toggle_internet.modalit_internet_disattivata"))
            print_yellow(self.t("cmd_toggle_internet.le_operazioni_useranno_reticulum_se_disp"))
        else:
            print_green(self.t("cmd_toggle_internet.modalit_internet_attivata"))
            print_yellow(self.t("cmd_toggle_internet.le_operazioni_useranno_connessione_diret"))

    def _cmd_toggle_tor(self):
        """Toggle TOR (rete anonima)"""
        current = self.backend.use_tor
        
        if not current:
            print_blue(self.t("cmd_toggle_tor.verifica_connessione_tor"))
            if not self.backend._test_tor():
                print_yellow(self.t("cmd_toggle_tor.tor_non_risponde_su_localhost_9050"))
                print_yellow(self.t("cmd_toggle_tor.assicurati_che_tor_sia_in_esecuzione"))
                print_yellow(self.t("cmd_toggle_tor.per_avviarlo_tor_in_un_terminale_separat"))
                confirm = input(self.t("cmd_toggle_tor.attivare_comunque_s_n")).strip().lower()
                if confirm != 's':
                    print_yellow(self.t("cmd_toggle_tor.tor_non_attivato"))
                    return
        
        self.backend.set_use_tor(not current)
        
        if current:
            print_green(self.t("cmd_toggle_tor.tor_disattivato"))
            print_yellow(self.t("cmd_toggle_tor.le_connessioni_al_ledger_useranno_intern"))
        else:
            print_green(self.t("cmd_toggle_tor.tor_attivato"))
            print_yellow(self.t("cmd_toggle_tor.le_connessioni_al_ledger_useranno_rete_t"))
            if self.backend._test_tor():
                print_green(self.t("cmd_toggle_tor.tor_raggiungibile_e_funzionante"))
            else:
                print_yellow(self.t("cmd_toggle_tor.tor_non_risponde_controlla_il_demone"))

    # ============================================================
    # RUBRICA
    # ============================================================
    
    def _menu_address_book(self):
        """Sottomenu rubrica"""
        while True:
            # Mostra statistiche
            stats_result = self.backend.get_contact_stats()
            stats = stats_result.get("stats", {}) if stats_result.get("success") else {}
            
            print("\n" + "=" * 50)
            print(self.t("menu_address_book.rubrica_indirizzi"))
            print("=" * 50)
            print(self.t("menu_address_book.totale_contatti_stats_get_total_0", arg1=stats.get('total', 0)))
            print(self.t("menu_address_book.manuali_stats_get_manual_0_automatici_st", arg1=stats.get('manual', 0), arg2=stats.get('auto', 0)))
            print(self.t("menu_address_book.preferiti_stats_get_favorites_0", arg1=stats.get('favorites', 0)))
            print(f"  XRP: {stats.get('xrp', 0)} | XLM: {stats.get('xlm', 0)}")
            print("")
            
            print(self.t("menu_address_book.1_lista_contatti"))
            print(self.t("menu_address_book.2_cerca_contatto"))
            print(self.t("menu_address_book.3_aggiungi_contatto"))
            print(self.t("menu_address_book.4_modifica_contatto"))
            print(self.t("menu_address_book.5_elimina_contatto"))
            print(self.t("menu_address_book.6_toggle_preferito"))
            print(self.t("menu_address_book.0_torna_al_menu_principale"))
            print("-" * 50)
            
            sub = input(self.t("menu_address_book.nscelta")).strip()
            
            if sub == '0':
                break
            elif sub == '1':
                self._cmd_list_contacts()
            elif sub == '2':
                self._cmd_search_contacts()
            elif sub == '3':
                self._cmd_add_contact()
            elif sub == '4':
                self._cmd_edit_contact()
            elif sub == '5':
                self._cmd_delete_contact()
            elif sub == '6':
                self._cmd_toggle_favorite()
            else:
                print_red(self.t("menu_address_book.scelta_non_valida"))
    
    def _cmd_list_contacts(self):
        """Lista tutti i contatti"""
        sort_by = input(self.t("cmd_list_contacts.ordina_per_name_last_used_tx_count_name")).strip() or "name"
        
        result = self.backend.get_contacts(sort_by=sort_by)
        
        if not result.get("success"):
            print_red(self.t("cmd_list_contacts.result_get_message_errore", arg1=result.get('message', 'Errore')))
            return
        
        contacts = result.get("contacts", [])
        
        if not contacts:
            print_yellow(self.t("cmd_list_contacts.nessun_contatto_in_rubrica"))
            return
        
        print_bold(self.t("cmd_list_contacts.n_rubrica_len_contacts_contatti", arg1=len(contacts)))
        print("=" * 140)
        print(self.t("cmd_list_contacts.4_3_nome_22_indirizzo_40_crypto_6_tipo_8", arg1='#', arg2='⭐', arg3='Nome', arg4='Indirizzo', arg5='Crypto', arg6='Tipo', arg7='TX', arg8='Ultimo uso'))
        print("-" * 140)
        
        for i, c in enumerate(contacts, 1):
            star = "⭐" if c.get("is_favorite") else " "
            name = c.get("name", "N/A")[:20]
            address = c.get("address", "N/A")[:38]
            crypto = c.get("crypto", "XRP")
            source = c.get("source", "auto")[:6]
            tx_count = c.get("tx_count", 0)
            last_used = c.get("last_used", 0)
            last_str = format_time_ago(last_used) if last_used else "Mai"
            
            print(f"{i:<4} {star:<3} {name:<22} {address:<40} {crypto:<6} {source:<8} {tx_count:<6} {last_str}")
        
        print("=" * 140)
        print(self.t("cmd_list_contacts.totale_len_contacts_contatti", arg1=len(contacts)))
    
    def _cmd_search_contacts(self):
        """Cerca contatti"""
        query = input(self.t("cmd_search_contacts.cerca_nome_o_indirizzo")).strip()
        if not query:
            print_yellow(self.t("cmd_search_contacts.inserisci_un_termine_di_ricerca"))
            return
        
        result = self.backend.get_contacts(search=query)
        
        if not result.get("success"):
            print_red(self.t("cmd_search_contacts.result_get_message_errore", arg1=result.get('message', 'Errore')))
            return
        
        contacts = result.get("contacts", [])
        
        if not contacts:
            print_yellow(self.t("cmd_search_contacts.nessun_contatto_trovato_per_query", query=query))
            return
        
        print_bold(self.t("cmd_search_contacts.n_risultati_per_query_len_contacts_conta", query=query, arg2=len(contacts)))
        print("=" * 140)
        print(self.t("cmd_search_contacts.4_3_nome_22_indirizzo_40_crypto_6_tipo_8", arg1='#', arg2='⭐', arg3='Nome', arg4='Indirizzo', arg5='Crypto', arg6='Tipo', arg7='TX', arg8='Ultimo uso'))
        print("-" * 140)
        
        for i, c in enumerate(contacts, 1):
            star = "⭐" if c.get("is_favorite") else " "
            name = c.get("name", "N/A")[:20]
            address = c.get("address", "N/A")[:38]
            crypto = c.get("crypto", "XRP")
            source = c.get("source", "auto")[:6]
            tx_count = c.get("tx_count", 0)
            last_used = c.get("last_used", 0)
            last_str = format_time_ago(last_used) if last_used else "Mai"
            
            print(f"{i:<4} {star:<3} {name:<22} {address:<40} {crypto:<6} {source:<8} {tx_count:<6} {last_str}")
        
        print("=" * 140)
    
    def _cmd_add_contact(self):
        """Aggiungi contatto manuale"""
        address = input(self.t("cmd_add_contact.indirizzo")).strip()
        if not address:
            print_red(self.t("cmd_add_contact.indirizzo_obbligatorio"))
            return
        
        # Verifica se esiste già
        existing = self.backend.get_contact(address)
        if existing.get("success") and existing.get("contact"):
            print_yellow(self.t("cmd_add_contact.contatto_gi_esistente_existing_contact_g", arg1=existing['contact'].get('name')))
            overwrite = input(self.t("cmd_add_contact.sovrascrivere_s_n")).strip().lower()
            if overwrite != 's':
                return
        
        name = input(self.t("cmd_add_contact.nome")).strip()
        if not name:
            name = address[:12]
        
        crypto = input("Crypto (XRP/XLM) [XRP]: ").strip().upper() or "XRP"
        network = input("Network (mainnet/testnet) [mainnet]: ").strip().lower() or "mainnet"
        tags = input(self.t("cmd_add_contact.tags_separati_da_virgola")).strip()
        tags_list = [t.strip() for t in tags.split(",")] if tags else []
        notes = input(self.t("cmd_add_contact.note")).strip()
        is_favorite = input(self.t("cmd_add_contact.preferito_s_n")).strip().lower() == 's'
        
        result = self.backend.add_contact(address, name, crypto, network, tags_list, notes, is_favorite)
        
        if result.get("success"):
            print_green(self.t("cmd_add_contact.contatto_name_aggiunto", name=name))
        else:
            print_red(self.t("cmd_add_contact.result_get_message_errore", arg1=result.get('message', 'Errore')))
    
    def _cmd_edit_contact(self):
        """Modifica contatto"""
        # Prima lista contatti
        result = self.backend.get_contacts()
        if not result.get("success"):
            print_red(self.t("cmd_edit_contact.result_get_message_errore", arg1=result.get('message', 'Errore')))
            return
        
        contacts = result.get("contacts", [])
        if not contacts:
            print_yellow(self.t("cmd_edit_contact.nessun_contatto_in_rubrica"))
            return
        
        print_bold(self.t("cmd_edit_contact.n_seleziona_contatto_da_modificare"))
        print("=" * 120)
        print(self.t("cmd_edit_contact.4_nome_22_indirizzo_40_crypto_6_tipo_8", arg1='#', arg2='Nome', arg3='Indirizzo', arg4='Crypto', arg5='Tipo'))
        print("-" * 120)
        
        for i, c in enumerate(contacts, 1):
            name = c.get("name", "N/A")[:20]
            address = c.get("address", "N/A")[:38]
            crypto = c.get("crypto", "XRP")
            source = c.get("source", "auto")[:6]
            print(f"{i:<4} {name:<22} {address:<40} {crypto:<6} {source:<8}")
        
        print("=" * 120)
        
        choice = input(self.t("cmd_edit_contact.nnumero_contatto_o_invio")).strip()
        if not choice or not choice.isdigit():
            return
        
        idx = int(choice) - 1
        if idx < 0 or idx >= len(contacts):
            print_red(self.t("cmd_edit_contact.numero_non_valido"))
            return
        
        contact = contacts[idx]
        address = contact.get("address")
        
        print(self.t("cmd_edit_contact.n_modifica_contatto_contact_get_name", arg1=contact.get('name')))
        print("-" * 40)
        
        name = input(self.t("cmd_edit_contact.nome_contact_get_name", arg1=contact.get('name'))).strip()
        if not name:
            name = contact.get('name')
        
        crypto = input(f"Crypto (XRP/XLM) [{contact.get('crypto')}]: ").strip().upper()
        if not crypto:
            crypto = contact.get('crypto')
        
        tags_input = input(f"Tags [{', '.join(contact.get('tags', []))}]: ").strip()
        tags_list = [t.strip() for t in tags_input.split(",")] if tags_input else contact.get('tags', [])
        
        notes = input(self.t("cmd_edit_contact.note_contact_get_notes", arg1=contact.get('notes', ''))).strip()
        if not notes:
            notes = contact.get('notes', '')
        
        is_favorite = contact.get('is_favorite', False)
        fav_input = input(self.t("cmd_edit_contact.preferito_s_n_s_if_is_favorite_else_n", arg1='S' if is_favorite else 'N')).strip().lower()
        if fav_input == 's':
            is_favorite = True
        elif fav_input == 'n':
            is_favorite = False
        
        result = self.backend.add_contact(address, name, crypto, None, tags_list, notes, is_favorite)
        
        if result.get("success"):
            print_green(self.t("cmd_edit_contact.contatto_name_aggiornato", name=name))
        else:
            print_red(self.t("cmd_edit_contact.result_get_message_errore_2", arg1=result.get('message', 'Errore')))
    
    def _cmd_delete_contact(self):
        """Elimina contatto"""
        # Prima lista contatti
        result = self.backend.get_contacts()
        if not result.get("success"):
            print_red(self.t("cmd_delete_contact.result_get_message_errore", arg1=result.get('message', 'Errore')))
            return
        
        contacts = result.get("contacts", [])
        if not contacts:
            print_yellow(self.t("cmd_delete_contact.nessun_contatto_in_rubrica"))
            return
        
        print_bold(self.t("cmd_delete_contact.n_seleziona_contatto_da_eliminare"))
        print("=" * 120)
        print(self.t("cmd_delete_contact.4_nome_22_indirizzo_40_crypto_6_tipo_8", arg1='#', arg2='Nome', arg3='Indirizzo', arg4='Crypto', arg5='Tipo'))
        print("-" * 120)
        
        for i, c in enumerate(contacts, 1):
            name = c.get("name", "N/A")[:20]
            address = c.get("address", "N/A")[:38]
            crypto = c.get("crypto", "XRP")
            source = c.get("source", "auto")[:6]
            print(f"{i:<4} {name:<22} {address:<40} {crypto:<6} {source:<8}")
        
        print("=" * 120)
        
        choice = input(self.t("cmd_delete_contact.nnumero_contatto_da_eliminare_o_invio")).strip()
        if not choice or not choice.isdigit():
            return
        
        idx = int(choice) - 1
        if idx < 0 or idx >= len(contacts):
            print_red(self.t("cmd_delete_contact.numero_non_valido"))
            return
        
        contact = contacts[idx]
        address = contact.get("address")
        name = contact.get("name")
        
        print(self.t("cmd_delete_contact.n_stai_per_eliminare_name_address_16", name=name, arg2=address[:16]))
        confirm = input(self.t("cmd_delete_contact.confermi_s_n")).strip().lower()
        if confirm != 's':
            print_yellow(self.t("cmd_delete_contact.operazione_annullata"))
            return
        
        result = self.backend.delete_contact(address)
        
        if result.get("success"):
            print_green(self.t("cmd_delete_contact.contatto_name_eliminato", name=name))
        else:
            print_red(self.t("cmd_delete_contact.result_get_message_errore_2", arg1=result.get('message', 'Errore')))
    
    def _cmd_toggle_favorite(self):
        """Toggle preferito per un contatto"""
        # Prima lista contatti
        result = self.backend.get_contacts()
        if not result.get("success"):
            print_red(self.t("cmd_toggle_favorite.result_get_message_errore", arg1=result.get('message', 'Errore')))
            return
        
        contacts = result.get("contacts", [])
        if not contacts:
            print_yellow(self.t("cmd_toggle_favorite.nessun_contatto_in_rubrica"))
            return
        
        print_bold(self.t("cmd_toggle_favorite.n_toggle_preferito"))
        print("=" * 120)
        print(self.t("cmd_toggle_favorite.4_3_nome_22_indirizzo_40_crypto_6", arg1='#', arg2='⭐', arg3='Nome', arg4='Indirizzo', arg5='Crypto'))
        print("-" * 120)
        
        for i, c in enumerate(contacts, 1):
            star = "⭐" if c.get("is_favorite") else " "
            name = c.get("name", "N/A")[:20]
            address = c.get("address", "N/A")[:38]
            crypto = c.get("crypto", "XRP")
            print(f"{i:<4} {star:<3} {name:<22} {address:<40} {crypto:<6}")
        
        print("=" * 120)
        
        choice = input(self.t("cmd_toggle_favorite.nnumero_contatto_o_invio")).strip()
        if not choice or not choice.isdigit():
            return
        
        idx = int(choice) - 1
        if idx < 0 or idx >= len(contacts):
            print_red(self.t("cmd_toggle_favorite.numero_non_valido"))
            return
        
        contact = contacts[idx]
        address = contact.get("address")
        name = contact.get("name")
        
        result = self.backend.toggle_favorite(address)
        
        if result.get("success"):
            new_status = not contact.get("is_favorite", False)
            if new_status:
                print_green(self.t("cmd_toggle_favorite.name_aggiunto_ai_preferiti", name=name))
            else:
                print_yellow(self.t("cmd_toggle_favorite.name_rimosso_dai_preferiti", name=name))
        else:
            print_red(self.t("cmd_toggle_favorite.result_get_message_errore_2", arg1=result.get('message', 'Errore')))

# ============================================================
# MAIN
# ============================================================

def main():
    """Entry point"""
    import argparse
    parser = argparse.ArgumentParser(description="PAX Wallet CLI")
    parser.add_argument("--lang", default=None, help="Lingua: it, en")
    parser.add_argument("--gateway", action="store_true",
                        help="Avvia il gateway Reticulum senza menu (server/systemd)")
    args, _ = parser.parse_known_args()
    if args.lang:
        os.environ["PAX_WALLET_LANG"] = args.lang
    cli = PaxWalletCLI(lang=args.lang)
    if args.gateway:
        cli.run_gateway()
    else:
        cli.run()


if __name__ == "__main__":
    main()
