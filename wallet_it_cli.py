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
from pathlib import Path
from typing import Optional, Dict, Any, List

# ============================================================
# IMPORTA IL BACKEND E LE UTILITY CONDIVISE
# ============================================================

from wallet_backend import WalletBackend, create_backend, Colors, format_time_ago, parse_tx_date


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
    
    def __init__(self):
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
        
        temp_backend = create_backend()
        has_encrypted = temp_backend._has_encrypted_files()
        
        if has_encrypted:
            print("   Inserisci la password per sbloccare il wallet.")
            print("")
            max_attempts = 3
            attempts = 0
            
            while attempts < max_attempts:
                password = getpass.getpass("🔐 Password: ")
                if not password:
                    print_red("❌ La password non può essere vuota")
                    attempts += 1
                    continue
                
                self.backend = create_backend(password)
                result = self.backend.init()
                
                active = self.backend.get_active_wallet()
                if active.get("name") and active.get("loaded"):
                    self._password = password
                    print_green("✅ Password verificata")
                    return True
                
                attempts += 1
                remaining = max_attempts - attempts
                print_red(f"❌ Password errata. Tentativi rimasti: {remaining}")
                
                if remaining == 0:
                    print_red("❌ Troppi tentativi falliti.")
                    return False
        else:
            print("   🔑 Nessun wallet cifrato trovato.")
            print("   Crea una nuova password per proteggere i tuoi wallet.")
            print("")
            while True:
                password = getpass.getpass("🔐 Nuova password: ")
                if not password:
                    print_red("❌ La password non può essere vuota")
                    continue
                confirm = getpass.getpass("   Conferma password: ")
                if confirm == password:
                    break
                print_red("❌ Le password non corrispondono")
            
            self._password = password
            self.backend = create_backend(password)
            self.backend.init()
            print_green("✅ Password creata")
            return True
        
        return False
    
    # ============================================================
    # MAIN LOOP
    # ============================================================
    
    def run(self):
        """Avvia il loop principale"""
        if not self._unlock():
            print_red("❌ Impossibile avviare PAX Wallet")
            return
        
        print_bold("\n" + "=" * 60)
        print_bold("    💰 PAX WALLET")
        print_bold("=" * 60)
        print("")
        print_green("🔐 Wallet cifrato con AES-256-GCM")
        print_green(f"📡 Reticulum: {'Attivo' if self.backend.reticulum else 'Non disponibile'}")
        
        while self._running:
            try:
                self._show_main_menu()
                choice = input("\nScelta: ").strip()
                self._handle_main_choice(choice)
            except KeyboardInterrupt:
                print("\n")
                print_yellow("⚠️ Interrotto")
                break
            except Exception as e:
                print_red(f"❌ Errore: {e}")
        
        self._cleanup()
        print_green("👋 Arrivederci!")
    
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
        print("  2) Mostra saldo")
        print("  3) Mostra indirizzo")
        print("  4) Deriva indirizzi")
        print("  5) Invia pagamento")
        print("  6) Info wallet")
        print("  7) Storico")
        print("  8) Fund testnet (XLM)")
        print("  9) Esporta")
        print(" 10) Trustline")
        print(" 11) Invia token")
        print(" 12) Reticulum")
        print(" 13) Rubrica")
        print(" 14) Cambia password")
        print("  0) Esci")
        
        if active.get("name"):
            print_yellow(f"  📂 Wallet: {active['name']} ({active['network'].upper()} - {active['crypto']})")
        else:
            print_red("  📂 Nessun wallet caricato")
        
        if status.get('gateway_active'):
            print_yellow("  📡 Gateway attivo")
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
        else:
            print_red("❌ Scelta non valida")
    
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
            print(f"  Wallet attivo: {active.get('name') or 'NESSUNO'}")
            print("\n  📋 Lista wallet:")
            if wallets:
                for i, w in enumerate(wallets, 1):
                    marker = "▶" if w.get("is_active") else " "
                    address = w.get("address", "unknown")
                    print(f"    {i}. {marker} {w['name']:<15} ({w['crypto']} - {w['network']}) {address}")
            else:
                print("    ❌ Nessun wallet salvato")
            
            print("\n" + "-" * 50)
            print("  1) Crea wallet")
            print("  2) Importa wallet")
            print("  3) Rimuovi wallet")
            print("  4) Cambia wallet")
            print("  0) Torna al menu principale")
            print("-" * 50)
            
            sub = input("\nScelta: ").strip()
            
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
                print_red("❌ Scelta non valida")
    
    # ============================================================
    # COMANDI WALLET
    # ============================================================
    
    def _cmd_create(self):
        """Crea un nuovo wallet con supporto per strength e passphrase"""
        name = input("Nome (default): ").strip() or "default"
        crypto = input("Crypto (XRP/XLM): ").strip().upper() or "XRP"
        network = input("Rete (testnet/mainnet): ").strip().lower() or "testnet"
        
        print("\n   🔐 Scegli il numero di parole:")
        print("      1) 12 parole (standard)")
        print("      2) 24 parole (massima sicurezza)")
        choice = input("   Scelta (1 o 2, default 2): ").strip()
        strength = 128 if choice == "1" else 256
        
        print("\n   🔐 Passphrase (opzionale, Invio per saltare):")
        print("      Se la dimentichi, il wallet è irrecuperabile.")
        passphrase = getpass.getpass("   Passphrase: ").strip()
        if passphrase:
            confirm = getpass.getpass("   Conferma passphrase: ").strip()
            if confirm != passphrase:
                print_red("❌ Le passphrase non corrispondono!")
                return
            print_cyan(f"   🔐 Passphrase impostata")
        else:
            print_yellow("   ⚠️ Nessuna passphrase")
        
        result = self.backend.create_wallet(name, crypto, network, strength=strength, passphrase=passphrase)
        
        if result.get("success"):
            print_green(f"\n✅ Wallet creato su {network.upper()}!")
            print(f"   Address: {result.get('address', 'N/A')}")
            print(f"   Mnemonic: {result.get('mnemonic', 'N/A')}")
            print(f"   Word Count: {result.get('word_count', 0)}")
            if passphrase:
                print(f"   Passphrase: {'*' * len(passphrase)}")
                print_yellow("\n   ⚠️ ATTENZIONE: La passphrase NON è memorizzata nel wallet!")
                print_yellow("   Conservala in un luogo sicuro, SEPARATO dal seed.")
                print_yellow("   Senza la passphrase NON puoi recuperare il wallet.")
            print(f"   Seed: {result.get('seed', 'N/A')}")
        else:
            print_red(f"❌ Errore: {result.get('error', 'Unknown error')}")
    
    def _cmd_import(self):
        """Importa un wallet con supporto per passphrase"""
        seed = input("Inserisci seed/mnemonic/numeri: ").strip()
        if not seed:
            return
        
        words = seed.strip().split()
        is_mnemonic = len(words) in [12, 24] and all(w.isalpha() for w in words)
        
        passphrase = ""
        if is_mnemonic:
            print("\n   🔐 Passphrase (opzionale, Invio per saltare):")
            print("      Inserisci la passphrase se il wallet è stato creato con una.")
            passphrase = getpass.getpass("   Passphrase: ").strip()
            if passphrase:
                print_cyan(f"   🔐 Passphrase usata")
            else:
                print_yellow("   ⚠️ Nessuna passphrase")
        
        name = input("Nome (imported): ").strip() or "imported"
        crypto = input("Crypto (auto/XRP/XLM): ").strip().upper() or "auto"
        network = input("Rete (testnet/mainnet): ").strip().lower() or "testnet"
        
        result = self.backend.import_wallet(seed, name, crypto, network, passphrase=passphrase)
        if result.get("success"):
            print_green(f"\n✅ Wallet importato!")
            print(f"   Address: {result.get('address', 'N/A')}")
            print(f"   Type: {result.get('seed_type', 'N/A')}")
            if passphrase:
                print(f"   Passphrase: {'*' * len(passphrase)}")
        else:
            print_red(f"❌ Errore: {result.get('error', 'Unknown error')}")
    
    def _cmd_remove(self):
        """Rimuove un wallet"""
        wallets = self.backend.list_wallets()
        if not wallets:
            print_red("❌ Nessun wallet salvato")
            return
        
        print("\n🗑️  RIMUOVI WALLET")
        for i, w in enumerate(wallets, 1):
            marker = "▶" if w.get("is_active") else " "
            print(f"  {i}. {marker} {w['name']} ({w['crypto']} - {w['network']})")
        
        choice = input("\nNumero wallet da rimuovere (o Invio): ").strip()
        if not choice or not choice.isdigit():
            return
        
        idx = int(choice) - 1
        if 0 <= idx < len(wallets):
            name = wallets[idx]["name"]
            if wallets[idx].get("is_active"):
                print_red("❌ Non puoi rimuovere il wallet attivo")
                return
            confirm = input(f"   Rimuovere '{name}'? (s/N): ").strip().lower()
            if confirm == 's':
                result = self.backend.remove_wallet(name)
                if result.get("success"):
                    print_green(f"✅ {result.get('message', '')}")
                else:
                    print_red(f"❌ {result.get('message', 'Errore')}")
    
    def _cmd_switch(self):
        """Cambia wallet attivo"""
        wallets = self.backend.list_wallets()
        if not wallets:
            print_red("❌ Nessun wallet salvato")
            return
        
        print("\n🔄 CAMBIA WALLET")
        for i, w in enumerate(wallets, 1):
            marker = "▶" if w.get("is_active") else " "
            address = w.get("address", "unknown")
            print(f"  {i}. {marker} {w['name']} ({w['crypto']} - {w['network']}) {address}")
        
        choice = input("\nNumero wallet (o Invio): ").strip()
        if not choice or not choice.isdigit():
            return
        
        idx = int(choice) - 1
        if 0 <= idx < len(wallets):
            name = wallets[idx]["name"]
            result = self.backend.switch_wallet(name)
            if result.get("success"):
                print_green(f"✅ Wallet cambiato a: {name}")
                print_yellow(f"   Rete: {result.get('network', 'testnet').upper()} | Crypto: {result.get('crypto', 'XRP')}")
            else:
                print_red(f"❌ {result.get('message', 'Errore')}")
    
    # ============================================================
    # COMANDI PRINCIPALI
    # ============================================================
    
    def _cmd_balance(self):
        """Mostra saldo"""
        result = self.backend.get_balance()
        if result.get("success"):
            print_green(f"💰 Saldo: {result.get('balance', 0):.6f} {result.get('crypto', 'XRP')}")
        else:
            print_red(f"❌ {result.get('message', 'Errore')}")
    
    def _cmd_address(self):
        """Mostra indirizzo"""
        result = self.backend.get_address()
        if result.get("success"):
            print_green(f"📤 Address: {result.get('address', 'N/A')}")
        else:
            print_red(f"❌ {result.get('message', 'Errore')}")
    
    def _cmd_derive(self):
        """Deriva indirizzi - FORMATTATO IN TABELLA"""
        keyword = input("Keyword (default): ").strip() or "default"
        count = int(input("Numero (5): ").strip() or "5")
        
        result = self.backend.derive_addresses(keyword, count)
        
        if not result.get("success"):
            print_red(f"❌ {result.get('message', 'Errore')}")
            return
        
        addresses = result.get("addresses", [])
        
        if not addresses:
            print_yellow("❌ Nessun indirizzo derivato.")
            return
        
        print_bold(f"\n📤 INDIRIZZI DERIVATI ({keyword}: 0-{len(addresses)-1})")
        print("=" * 120)
        
        print(f"{'#':<6} {'Indirizzo':<40} {'Private Key':<35} {'Public Key'}")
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
        print(f"Totale: {len(addresses)} indirizzi derivati")
        print("=" * 120)
    
    def _cmd_send(self):
        """Invia pagamento XRP/XLM con memo in chiaro"""
        to_addr = input("Indirizzo destinatario: ").strip()
        if not to_addr:
            print_red("❌ Indirizzo destinatario obbligatorio")
            return

        try:
            amount = float(input("Ammontare: ").strip())
            if amount <= 0:
                print_red("❌ L'ammontare deve essere maggiore di zero")
                return
        except ValueError:
            print_red("❌ Ammontare non valido (usa il punto come separatore decimale)")
            return

        memo = input("Memo (opzionale): ").strip()
        encrypt = False

        if memo:
            print_yellow("ℹ️ Memo inviato in chiaro (non cifrato)")

        if memo and len(memo) > 700 and self.backend.wallet._xrp_manager.crypto_type == "XRP":
            print_yellow("⚠️ Memo molto lungo (oltre 700 caratteri). Assicurati che sia sotto 1KB.")
            if not input("   Continuare? (s/N): ").strip().lower() == 's':
                return

        result = self.backend.send_payment(to_addr, amount, memo, encrypt_memo=encrypt)

        if result.get("via_reticulum", False):
            print_blue(f"📡 Richiesta transazione via Reticulum")

        if result.get("success"):
            print_green(f"✅ Pagamento inviato!")
            print(f"   Hash: {result.get('tx_hash', 'N/A')}")
            if result.get("tx_hash"):
                network = self.backend.wallet._xrp_manager.network
                if network == "mainnet":
                    explorer = f"https://xrpscan.com/tx/{result['tx_hash']}"
                else:
                    explorer = f"https://testnet.xrpl.org/transactions/{result['tx_hash']}"
                print(f"   🔗 {explorer}")
        else:
            print_red(f"❌ {result.get('message', 'Errore sconosciuto')}")
    
    def _cmd_info(self):
        """Info wallet - SOLO DATI PUBBLICI"""
        result = self.backend.get_wallet_info()
        if result.get("success"):
            print_bold("\n📊 INFO WALLET")
            print("=" * 60)
            print(f"   Nome:       {self.backend._get_active_wallet_name() or 'N/A'}")
            print(f"   Crypto:     {result.get('crypto', 'N/A')}")
            print(f"   Network:    {result.get('network', 'N/A').upper()}")
            print(f"   Address:    {result.get('address', 'N/A')}")
            print(f"   Seed Type:  {result.get('seed_type', 'N/A')}")
            if result.get('balance') is not None:
                print(f"   Balance:    {result.get('balance', 0):.6f} {result.get('crypto', 'XRP')}")
            
            if result.get('derived_wallets'):
                print(f"\n   📂 Wallet derivati: {len(result.get('derived_wallets', []))}")
                for w in result.get('derived_wallets', [])[:5]:
                    print(f"      - {w.get('address', 'N/A')} ({w.get('keyword', 'default')}:{w.get('index', 0)})")
            
            print("=" * 60)
        else:
            print_red(f"❌ {result.get('message', 'Errore')}")
    
    def _cmd_history(self, args=None):
        """Mostra storico transazioni - supporta XRP e XLM"""
        if not self.backend:
            print("❌ Backend non inizializzato")
            return
        
        limit = 10
        if args and len(args) > 0:
            try:
                limit = int(args[0])
            except:
                pass
        
        result = self.backend.get_history(limit)
        
        if not result.get("success"):
            print(f"❌ {result.get('message', 'Errore')}")
            return
        
        transactions = result.get("transactions", [])
        crypto = result.get("crypto", "XRP")
        address = result.get("address", "")
        
        if not transactions:
            print("📭 Nessuna transazione trovata.")
            return
        
        print(f"\n📜 STORICO TRANSAZIONI ({crypto})")
        print("=" * 170)
        print(f"{'#':<4} {'Data/Ora':<20} {'Tipo':<12} {'Importo':<22} {'Fee':<12} {'Da/A':<70} {'Memo':<28}")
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
        print(f"📊 Totale: {len(transactions)} transazioni mostrate")
        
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
        print(f"│ #  │ Data/Ora            │ Tipo       │ Importo          │ Fee        │ Da/A                                              │ Memo               │")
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
        print(f"Totale: {len(transactions)} transazioni mostrate")

    def _cmd_fund_testnet(self):
        """Fund testnet"""
        result = self.backend.fund_testnet()
        if result.get("success"):
            print_green(f"✅ {result.get('message', '')}")
        else:
            print_red(f"❌ {result.get('message', 'Errore')}")
    
    def _cmd_export(self):
        """Esporta wallet"""
        include_private = input("Includi chiave privata? (s/N): ").strip().lower() == 's'
        result = self.backend.export_wallet(include_private)
        if result.get("success"):
            print(json.dumps(result.get("data", {}), indent=2, default=str))
        else:
            print_red(f"❌ {result.get('message', 'Errore')}")
    
    def _cmd_change_password(self):
        """Cambia password"""
        old = getpass.getpass("Password attuale: ")
        if old != self._password:
            print_red("❌ Password errata")
            return
        new = getpass.getpass("Nuova password: ")
        confirm = getpass.getpass("Conferma password: ")
        if new != confirm:
            print_red("❌ Le password non corrispondono")
            return
        result = self.backend.change_password(old, new)
        if result.get("success"):
            self._password = new
            print_green("✅ Password cambiata con successo!")
        else:
            print_red(f"❌ {result.get('message', 'Errore')}")
    
    # ============================================================
    # TRUSTLINE
    # ============================================================
    
    def _menu_trustline(self):
        """Sottomenu trustline - CON FUNZIONI ISSUER AVANZATE"""
        while True:
            print("\n GESTIONE TRUSTLINE")
            print("  1) Mostra trustline")
            print("  2) Crea trustline")
            print("  3) Rimuovi trustline")
            print("  4) Info trustline")
            print("  5) Autorizza emittente")
            print("  6) Revoca autorizzazione emittente")
            print("  7) Blocca rippling")
            print("  8) Permetti rippling")
            print("  9) Modifica limite")
            print(" 10) Verifica stato")
            print(" 11) Freeze trustline (XRP)")
            print(" 12) Unfreeze trustline (XRP)")
            print(" 13) Allow Trustor (Issuer)")
            print(" 14) Revoke Trustor (Issuer)")
            print(" 15) Set Issuer Flag")
            print(" 16) Get Issuer Flags")
            print(" 17) Info Issuer")
            print("  0) Torna al menu principale")
            
            sub = input("\nScelta: ").strip()
            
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
                print_red("❌ Scelta non valida")
    
    def _cmd_trustlines(self):
        """Mostra trustline - CON INDIRIZZI COMPLETI E STATO RIPPLING"""
        result = self.backend.get_trustlines()
        if not result.get("success"):
            print_red(f"❌ {result.get('message', 'Errore')}")
            return
        
        trustlines = result.get("trustlines", [])
        if not trustlines:
            print_yellow("❌ Nessuna trustline trovata")
            return
        
        network = "MAINNET" if self.backend.wallet._xrp_manager.network == "mainnet" else "TESTNET"
        crypto = self.backend.wallet._xrp_manager.crypto_type
        
        # Calcola larghezze DINAMICHE - NON TRONCA NULLA!
        max_asset = max(len(tl.get('currency', tl.get('asset_code', '???'))) for tl in trustlines)
        max_issuer = max(len(tl.get('issuer', tl.get('asset_issuer', 'N/A'))) for tl in trustlines)
        max_balance = max(len(f"{tl.get('balance', 0):.6f}".rstrip('0').rstrip('.')) for tl in trustlines)
        max_limit = max(len(f"{tl.get('limit', 0):.0f}") for tl in trustlines)
        
        max_asset = max(max_asset, 10)
        max_issuer = max(max_issuer, 35)
        max_balance = max(max_balance, 10)
        max_limit = max(max_limit, 10)
        
        print_bold(f"\n🔗 TRUSTLINES ({crypto}) su {network}")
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
        asset = input("Asset (es. RLUSD): ").strip()
        issuer = input("Issuer address: ").strip()
        try:
            limit = float(input("Limite (0 per rimuovere): ").strip() or "0")
        except ValueError:
            limit = 0
        result = self.backend.create_trustline(asset, issuer, limit)
        if result.get("success"):
            print_green(f"✅ Trustline creata per {asset}!")
            print(f"   Hash: {result.get('hash', 'N/A')}")
        else:
            print_red(f"❌ {result.get('message', 'Errore')}")
    
    def _cmd_trustline_remove(self):
        """Rimuovi trustline"""
        asset = input("Asset: ").strip()
        issuer = input("Issuer address: ").strip()
        result = self.backend.remove_trustline(asset, issuer)
        if result.get("success"):
            print_green(f"✅ Trustline rimossa per {asset}!")
        else:
            print_red(f"❌ {result.get('message', 'Errore')}")
    
    def _cmd_trustline_info(self):
        """Info trustline - MOSTRA DETTAGLI AGGIUNTIVI CON RIPPLING"""
        asset = input("Asset: ").strip()
        issuer = input("Issuer (opzionale): ").strip() or None
        result = self.backend.get_trustline_info(asset, issuer)
        
        if result.get("success"):
            no_ripple = result.get('no_ripple', False)
            
            print_bold(f"\n📊 INFO TRUSTLINE {asset}")
            print("=" * 60)
            print(f"   Asset:        {result.get('asset', 'N/A')}")
            print(f"   Issuer:       {result.get('issuer', 'N/A')}")
            print(f"   Balance:      {result.get('balance', 0):.6f}")
            print(f"   Limit:        {result.get('limit', 0):.6f}")
            print(f"   Status:       {'✅ Attiva' if result.get('is_active') else '⏳ In attesa'}")
            
            # ✅ DETTAGLI AGGIUNTIVI
            if result.get('authorized'):
                print(f"   Authorized:   ✅ Sì")
            else:
                print(f"   Authorized:   ❌ No")
            
            if result.get('peer_authorized'):
                print(f"   Peer Auth:    ✅ Sì")
            else:
                print(f"   Peer Auth:    ❌ No")
            
            # ✅ STATO RIPPLING
            if no_ripple:
                print(f"   Ripple:       🔒 Bloccato (No Ripple)")
            else:
                print(f"   Ripple:       🔓 Attivo (Ripple OK)")
            
            print("=" * 60)
        else:
            print_red(f"❌ {result.get('message', 'Errore')}")
    
    def _cmd_trustline_authorize(self):
        """Autorizza emittente"""
        asset = input("Asset: ").strip()
        issuer = input("Issuer: ").strip()
        result = self.backend.authorize_trustline(asset, issuer)
        if result.get("success"):
            print_green(f"✅ {result.get('message', 'Operazione completata')}")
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
            print_green(f"✅ Autorizzazione revocata per {asset}!")
            if result.get('hash'):
                print(f"   Hash: {result.get('hash', 'N/A')}")
        else:
            print_red(f"❌ {result.get('message', 'Errore')}")

    def _cmd_trustline_no_ripple(self):
        """Blocca rippling - CON SELEZIONE INTERATTIVA"""
        result = self.backend.get_trustlines()
        if not result.get("success") or not result.get("trustlines"):
            print_red("❌ Nessuna trustline trovata")
            return
        
        trustlines = result.get("trustlines")
        print("\n📋 Seleziona trustline:")
        for i, tl in enumerate(trustlines, 1):
            print(f"  {i}. {tl.get('currency', '???')} - {tl.get('issuer', 'N/A')}")
        
        choice = input("\n👉 Numero: ").strip()
        if not choice.isdigit():
            print_red("❌ Numero non valido")
            return
        
        idx = int(choice) - 1
        if idx < 0 or idx >= len(trustlines):
            print_red("❌ Indice non valido")
            return
        
        tl = trustlines[idx]
        asset = tl.get('currency', '')
        issuer = tl.get('issuer', '')
        
        if tl.get('no_ripple', False):
            print_yellow(f"⚠️ Ripple già bloccato per {asset}")
            return
        
        result = self.backend.set_no_ripple(asset, issuer)
        if result.get("success"):
            print_green(f"✅ Ripple bloccato per {asset}!")
            print(f"   Hash: {result.get('hash', 'N/A')}")
        else:
            print_red(f"❌ {result.get('message', 'Errore')}")

    def _cmd_trustline_clear_no_ripple(self):
        """Permetti rippling - CON SELEZIONE INTERATTIVA"""
        result = self.backend.get_trustlines()
        if not result.get("success") or not result.get("trustlines"):
            print_red("❌ Nessuna trustline trovata")
            return
        
        trustlines = result.get("trustlines")
        print("\n📋 Seleziona trustline:")
        for i, tl in enumerate(trustlines, 1):
            print(f"  {i}. {tl.get('currency', '???')} - {tl.get('issuer', 'N/A')}")
        
        choice = input("\n👉 Numero: ").strip()
        if not choice.isdigit():
            print_red("❌ Numero non valido")
            return
        
        idx = int(choice) - 1
        if idx < 0 or idx >= len(trustlines):
            print_red("❌ Indice non valido")
            return
        
        tl = trustlines[idx]
        asset = tl.get('currency', '')
        issuer = tl.get('issuer', '')
        
        if not tl.get('no_ripple', False):
            print_yellow(f"⚠️ Ripple già attivo per {asset}")
            return
        
        result = self.backend.clear_no_ripple(asset, issuer)
        if result.get("success"):
            print_green(f"✅ Ripple permesso per {asset}!")
            print(f"   Hash: {result.get('hash', 'N/A')}")
        else:
            print_red(f"❌ {result.get('message', 'Errore')}")

    def _cmd_trustline_modify_limit(self):
        """Modifica limite"""
        asset = input("Asset: ").strip()
        issuer = input("Issuer: ").strip()
        try:
            new_limit = float(input("Nuovo limite: ").strip())
        except:
            print_red("❌ Limite non valido")
            return
        result = self.backend.modify_trustline_limit(asset, issuer, new_limit)
        if result.get("success"):
            print_green(f"✅ Limite modificato per {asset}!")
            print(f"   Hash: {result.get('hash', 'N/A')}")
        else:
            print_red(f"❌ {result.get('message', 'Errore')}")

    def _cmd_trustline_check_status(self):
        """Verifica stato - CON RIPPLING"""
        asset = input("Asset: ").strip()
        issuer = input("Issuer: ").strip()
        result = self.backend.check_trustline_status(asset, issuer)
        if result.get("success"):
            print_bold(f"\n📊 STATO TRUSTLINE {asset}")
            print("=" * 60)
            print(f"   Balance:      {result.get('balance', 0):.6f}")
            print(f"   Limit:        {result.get('limit', 0):.6f}")
            print(f"   Disponibile:  {result.get('available', 0):.6f}")
            print(f"   Authorized:   {'✅' if result.get('authorized') else '❌'}")
            print(f"   Peer Auth:    {'✅' if result.get('peer_authorized') else '❌'}")
            print(f"   Ripple:       {result.get('rippling_status', '🔓 Attivo')}")
            print(f"   Stato:        {result.get('message', 'N/A')}")
            print("=" * 60)
        else:
            print_red(f"❌ {result.get('message', 'Errore')}")

    def _cmd_trustline_freeze(self):
        """❄Congela trustline (solo XRP)"""
        if not self.backend.wallet._xrp_manager:
            print_red("❌ Wallet non caricato")
            return
        
        if self.backend.wallet._xrp_manager.crypto_type != "XRP":
            print_red("❌ Operazione disponibile solo per XRP")
            return
        
        # Mostra trustline disponibili
        result = self.backend.get_trustlines()
        if not result.get("success") or not result.get("trustlines"):
            print_red("❌ Nessuna trustline trovata")
            return
        
        trustlines = result.get("trustlines")
        print("\n📋 Seleziona trustline da congelare:")
        for i, tl in enumerate(trustlines, 1):
            print(f"  {i}. {tl.get('currency', '???')} - {tl.get('issuer', 'N/A')}")
        
        choice = input("\n👉 Numero: ").strip()
        if not choice.isdigit():
            print_red("❌ Numero non valido")
            return
        
        idx = int(choice) - 1
        if idx < 0 or idx >= len(trustlines):
            print_red("❌ Indice non valido")
            return
        
        tl = trustlines[idx]
        asset = tl.get('currency', '')
        issuer = tl.get('issuer', '')
        
        result = self.backend.freeze_trustline(asset, issuer)
        if result.get("success"):
            print_green(f"✅ Trustline {asset} congelata!")
            if result.get('hash'):
                print(f"   Hash: {result.get('hash', 'N/A')}")
        else:
            print_red(f"❌ {result.get('message', 'Errore')}")

    def _cmd_trustline_unfreeze(self):
        """Scongela trustline (solo XRP)"""
        if not self.backend.wallet._xrp_manager:
            print_red("❌ Wallet non caricato")
            return
        
        if self.backend.wallet._xrp_manager.crypto_type != "XRP":
            print_red("❌ Operazione disponibile solo per XRP")
            return
        
        result = self.backend.get_trustlines()
        if not result.get("success") or not result.get("trustlines"):
            print_red("❌ Nessuna trustline trovata")
            return
        
        trustlines = result.get("trustlines")
        print("\n📋 Seleziona trustline da scongelare:")
        for i, tl in enumerate(trustlines, 1):
            print(f"  {i}. {tl.get('currency', '???')} - {tl.get('issuer', 'N/A')}")
        
        choice = input("\n👉 Numero: ").strip()
        if not choice.isdigit():
            print_red("❌ Numero non valido")
            return
        
        idx = int(choice) - 1
        if idx < 0 or idx >= len(trustlines):
            print_red("❌ Indice non valido")
            return
        
        tl = trustlines[idx]
        asset = tl.get('currency', '')
        issuer = tl.get('issuer', '')
        
        result = self.backend.unfreeze_trustline(asset, issuer)
        if result.get("success"):
            print_green(f"Trustline {asset} scongelata!")
            if result.get('hash'):
                print(f"   Hash: {result.get('hash', 'N/A')}")
        else:
            print_red(f"❌ {result.get('message', 'Errore')}")

    def _cmd_trustline_allow_trustor(self):
        """Issuer: autorizza un trustor"""
        if not self.backend.wallet._xrp_manager:
            print_red("❌ Wallet non caricato")
            return
        
        print("\nALLOW TRUSTOR (Issuer)")
        print("   Nota: devi essere l'emittente del token!")
        print("")
        
        asset = input("Asset code: ").strip()
        if not asset:
            print_red("❌ Asset richiesto")
            return
        
        issuer = input("Issuer (il tuo indirizzo): ").strip()
        if not issuer:
            print_red("❌ Indirizzo issuer richiesto")
            return
        
        trustor = input("Trustor address (indirizzo del detentore): ").strip()
        if not trustor:
            print_red("❌ Indirizzo trustor richiesto")
            return
        
        result = self.backend.allow_trust_issuer(asset, issuer, trustor)
        if result.get("success"):
            print_green(f"Trustor autorizzato per {asset}!")
            if result.get('hash'):
                print(f"   Hash: {result.get('hash', 'N/A')}")
        else:
            print_red(f"❌ {result.get('message', 'Errore')}")

    def _cmd_trustline_revoke_trustor(self):
        """❌ Issuer: revoca autorizzazione"""
        if not self.backend.wallet._xrp_manager:
            print_red("❌ Wallet non caricato")
            return
        
        print("\n❌ REVOKE TRUSTOR (Issuer)")
        print("   Nota: su XRP la revoca diretta non è supportata,")
        print("   il trustor deve rimuovere la trustline.")
        print("   Su XLM la revoca è possibile.")
        print("")
        
        asset = input("Asset code: ").strip()
        if not asset:
            print_red("❌ Asset richiesto")
            return
        
        issuer = input("Issuer (il tuo indirizzo): ").strip()
        if not issuer:
            print_red("❌ Indirizzo issuer richiesto")
            return
        
        trustor = input("Trustor address: ").strip()
        if not trustor:
            print_red("❌ Indirizzo trustor richiesto")
            return
        
        result = self.backend.revoke_trust_issuer(asset, issuer, trustor)
        if result.get("success"):
            print_green(f"✅ Autorizzazione revocata per {asset}!")
            if result.get('hash'):
                print(f"   Hash: {result.get('hash', 'N/A')}")
        else:
            print_red(f"❌ {result.get('message', 'Errore')}")

    def _cmd_trustline_set_issuer_flag(self):
        """🏳️ Imposta/rimuove flag per diventare issuer"""
        if not self.backend.wallet._xrp_manager:
            print_red("❌ Wallet non caricato")
            return
        
        manager = self.backend.wallet._xrp_manager
        
        print("\n🏳️ IMPOSTA FLAG ISSUER")
        print("=" * 50)
        
        if manager.crypto_type == "XRP":
            print("   Flag disponibili:")
            print("   1. RequireAuth - Richiedi autorizzazione per trustline")
            print("   2. RequireDest - Richiedi destination tag per pagamenti")
            print("   3. DisallowXRP - Non permettere invio XRP al tuo account")
            print("")
            choice = input("   Scegli flag (1-3): ").strip()
            
            flag_map = {
                "1": "RequireAuth",
                "2": "RequireDest",
                "3": "DisallowXRP"
            }
            
            if choice not in flag_map:
                print_red("❌ Scelta non valida")
                return
            
            flag_name = flag_map[choice]
        else:
            print("   Flag disponibili:")
            print("   1. auth_required - Richiedi autorizzazione per trustline")
            print("   2. auth_revocable - Permetti revoca autorizzazione")
            print("   3. auth_clawback_enabled - Permetti clawback")
            print("")
            choice = input("   Scegli flag (1-3): ").strip()
            
            flag_map = {
                "1": "auth_required",
                "2": "auth_revocable",
                "3": "auth_clawback_enabled"
            }
            
            if choice not in flag_map:
                print_red("❌ Scelta non valida")
                return
            
            flag_name = flag_map[choice]
        
        enable_str = input(f"   Attivare {flag_name}? (s/N): ").strip().lower()
        enable = enable_str == 's'
        
        result = self.backend.set_issuer_flag(flag_name, enable)
        if result.get("success"):
            print_green(f"✅ Flag {flag_name} {'attivato' if enable else 'disattivato'}!")
            if result.get('hash'):
                print(f"   Hash: {result.get('hash', 'N/A')}")
        else:
            print_red(f"❌ {result.get('message', 'Errore')}")

    def _cmd_trustline_get_issuer_flags(self):
        """📊 Mostra stato flag issuer"""
        if not self.backend.wallet._xrp_manager:
            print_red("❌ Wallet non caricato")
            return
        
        result = self.backend.get_issuer_flags()
        if result.get("success"):
            flags = result.get("flags", {})
            
            print_bold("\n📊 STATO FLAG ISSUER")
            print("=" * 50)
            for flag_name, is_enabled in flags.items():
                status = "✅ ON" if is_enabled else "❌ OFF"
                print(f"   {flag_name:<25} {status}")
            print("=" * 50)
        else:
            print_red(f"❌ {result.get('message', 'Errore')}")

    def _cmd_trustline_issuer_info(self):
        """Mostra informazioni sull'issuer di una trustline o su un indirizzo specifico"""
        result = self.backend.get_trustlines()
        if not result.get("success") or not result.get("trustlines"):
            print_red("❌ Nessuna trustline trovata")
            return
        
        trustlines = result.get("trustlines")
        print("\n📋 Seleziona trustline per vedere info issuer:")
        for i, tl in enumerate(trustlines, 1):
            asset = tl.get('currency', tl.get('asset_code', '???'))
            issuer = tl.get('issuer', tl.get('asset_issuer', 'N/A'))
            print(f"  {i}. {asset} - {issuer}")
        
        print("  0. Inserisci indirizzo manualmente")
        choice = input("\n👉 Numero: ").strip()
        
        if choice == '0':
            issuer_address = input("Indirizzo issuer: ").strip()
            if not issuer_address:
                return
        elif choice.isdigit():
            idx = int(choice) - 1
            if idx < 0 or idx >= len(trustlines):
                print_red("❌ Indice non valido")
                return
            issuer_address = trustlines[idx].get('issuer', trustlines[idx].get('asset_issuer', ''))
        else:
            print_red("❌ Scelta non valida")
            return
        
        # Chiama il backend per le info issuer
        info = self.backend.get_issuer_info(issuer_address)
        if info.get("success"):
            print_bold(f"\nℹ️ INFO ISSUER: {issuer_address}")
            print("=" * 60)
            print(f"   Balance XRP: {info.get('balance_xrp', 0):.6f}")
            print(f"   Sequence:    {info.get('sequence', 'N/A')}")
            print(f"   Flags:")
            for flag, enabled in info.get("flags", {}).items():
                print(f"      {flag:<20} {'✅ ON' if enabled else '❌ OFF'}")
            print("=" * 60)
        else:
            print_red(f"❌ {info.get('message', 'Errore')}")

    

    # ============================================================
    # TOKEN
    # ============================================================
    
    def _cmd_send(self):
        """Invia pagamento XRP/XLM con memo e destination tag"""
        to_addr = input("Indirizzo destinatario: ").strip()
        if not to_addr:
            print_red("❌ Indirizzo destinatario obbligatorio")
            return

        try:
            amount = float(input("Ammontare: ").strip())
            if amount <= 0:
                print_red("❌ L'ammontare deve essere maggiore di zero")
                return
        except ValueError:
            print_red("❌ Ammontare non valido (usa il punto come separatore decimale)")
            return

        memo = input("Memo (opzionale): ").strip()
        
        # ✅ NUOVO: Chiedi Destination Tag (solo per XRP)
        destination_tag = None
        if self.backend.wallet._xrp_manager.crypto_type == "XRP":
            tag_input = input("Destination Tag (opzionale, numero): ").strip()
            if tag_input:
                try:
                    destination_tag = int(tag_input)
                except:
                    print_red("❌ Destination Tag non valido (deve essere un numero intero)")
                    return

        result = self.backend.send_payment(to_addr, amount, memo, encrypt_memo=False, destination_tag=destination_tag)

        if result.get("success"):
            print_green(f"✅ Pagamento inviato!")
            print(f"   Hash: {result.get('tx_hash', 'N/A')}")
            if result.get("tx_hash"):
                network = self.backend.wallet._xrp_manager.network
                if network == "mainnet":
                    explorer = f"https://xrpscan.com/tx/{result['tx_hash']}"
                else:
                    explorer = f"https://testnet.xrpl.org/transactions/{result['tx_hash']}"
                print(f"   🔗 {explorer}")
        else:
            print_red(f"❌ {result.get('message', 'Errore sconosciuto')}")
    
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
            print(f"  Gateway Name:   {gateway_status.get('name', 'UNKNOWN')}")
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
            print(f"   Name:           {status.get('name', 'UNKNOWN')}")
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
            print(f"   IP Pubblico:    {public_ip} ({tor_status})")
            print(f"   Internet:       {internet_status}")
            print("=" * 60)
        else:
            print_red(f"❌ {result.get('message', 'Error')}")
    
    def _cmd_gateway_start(self):
        """Avvia gateway"""
        result = self.backend.start_gateway()
        if result.get("success"):
            print_green("✅ Gateway avviato")
        else:
            print_red(f"❌ {result.get('message', 'Errore')}")
    
    def _cmd_gateway_stop(self):
        """Ferma gateway"""
        result = self.backend.stop_gateway()
        if result.get("success"):
            print_green("✅ Gateway fermato")
        else:
            print_red(f"❌ {result.get('message', 'Errore')}")
    
    def _cmd_discover_gateways(self):
        """Scopri gateway - FORMATTATO COME PRIMA"""
        result = self.backend.discover_gateways()
        
        if not result.get("success"):
            print_red(f"❌ {result.get('message', 'Errore')}")
            return
        
        gateways = result.get("gateways", [])
        
        print_bold(f"\n🔍 GATEWAY TROVATI ({len(gateways)})")
        print("=" * 100)
        print(f"{'Nome':<20} {'Hash':<36} {'First Seen':<20} {'Last Seen':<20} {'Hops':<6}")
        print("-" * 100)
        
        for gw in gateways:
            name = gw.get('name', 'Sconosciuto')[:18]
            gw_id = gw.get('gateway_id', '?')
            first_seen = gw.get('first_seen')
            last_seen = gw.get('last_seen')
            
            first_str = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(first_seen)) if first_seen else 'Mai'
            last_str = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(last_seen)) if last_seen else 'Mai'
            hops = gw.get('hops', '?')
            
            print(f"{name:<20} {gw_id:<36} {first_str:<20} {last_str:<20} {hops:<6}")
        
        print("=" * 100)
        print(f"Totale: {len(gateways)} gateway in cache")
        print("=" * 100)

    def _cmd_discover_wallets(self):
        """Scopri wallet - FORMATTATO COME PRIMA"""
        result = self.backend.discover_wallets()
        
        if not result.get("success"):
            print_red(f"❌ {result.get('message', 'Errore')}")
            return
        
        wallets = result.get("wallets", [])
        
        print_bold(f"\n🔍 WALLET TROVATI ({len(wallets)})")
        print("=" * 100)
        print(f"{'Nome':<20} {'Hash':<36} {'First Seen':<20} {'Last Seen':<20} {'Hops':<6}")
        print("-" * 100)
        
        for w in wallets:
            name = w.get('name', 'Sconosciuto')[:18]
            w_id = w.get('wallet_id', '?')
            first_seen = w.get('first_seen')
            last_seen = w.get('last_seen')
            
            first_str = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(first_seen)) if first_seen else 'Mai'
            last_str = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(last_seen)) if last_seen else 'Mai'
            hops = w.get('hops', '?')
            
            print(f"{name:<20} {w_id:<36} {first_str:<20} {last_str:<20} {hops:<6}")
        
        print("=" * 100)
        print(f"Totale: {len(wallets)} wallet in cache")
        print("=" * 100)
    
    def _cmd_peer_metrics(self):
        """Mostra metriche peer - VERSIONE CLI"""
        result = self.backend.get_peer_metrics()
        
        if not result.get("success"):
            print_red(f"❌ {result.get('message', 'Errore')}")
            return
        
        peers = result.get("peers", [])
        stats = result.get("stats", {})
        
        if not peers:
            print_yellow("❌ Nessun peer trovato")
            return
        
        if self.backend.use_tor:
            print_blue("🧅 TOR ON: gateway filtrati per TOR + Internet")
        else:
            print_green("🌐 TOR OFF: gateway filtrati per Internet")
        
        print_bold(f"\n📊 PEER METRICHE ({len(peers)} peer)")
        print("=" * 280)
        print(f"{'#':<3} {'Nome':<22} {'Score':<6} {'Rel':<6} {'Rep':<4} {'Hops':<5} {'RTT':<8} {'XRP':<14} {'Stellar':<14} {'Internet':<9} {'TOR':<6} {'Ultimo visto':<15} {'ID':<36} {'Assets'}")
        print("-" * 280)
        
        for idx, p in enumerate(peers, 1):
            name = str(p.get('name', 'UNKNOWN'))[:18]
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
            print(f"\n📊 Statistiche:")
            print(f"   Totale peer: {stats.get('total_peers', 0)}")
            if stats.get('online_peers', 0) > 0:
                print(f"   Online: {stats.get('online_peers', 0)}")
            if stats.get('tor_peers', 0) > 0:
                print(f"   Gateway con TOR: {stats.get('tor_peers')}")
            if stats.get('xrp_peers', 0) > 0:
                print(f"   Gateway con XRP: {stats.get('xrp_peers')}")
            if stats.get('stellar_peers', 0) > 0:
                print(f"   Gateway con Stellar: {stats.get('stellar_peers')}")
            if stats.get('avg_latency_ms', 0) > 0:
                print(f"   Latenza media: {round(stats.get('avg_latency_ms'), 0)}ms")
        
        if peers:
            b = peers[0]
            print_bold(f"\n🏆 MIGLIOR PEER: {b.get('name', 'UNKNOWN')}")
            print(f"   Hops: {b.get('hops', '?')} | RTT: {b.get('latency_ms', '?')}ms")
            print(f"   XRP: {'✅' if b.get('xrp_reachable') else '❌'} ({b.get('xrp_latency_ms', '?')}ms)")
            print(f"   Stellar: {'✅' if b.get('stellar_reachable') else '❌'} ({b.get('stellar_latency_ms', '?')}ms)")
            print(f"   Internet: {'✅' if b.get('has_internet') else '❌'}")
            tor_enabled = b.get('tor_enabled', False)
            tor_reachable = b.get('tor_reachable', False)
            if tor_enabled and tor_reachable:
                print(f"   TOR: ✅ Attivo e raggiungibile")
            elif tor_enabled:
                print(f"   TOR: ⚠️ Attivo ma non raggiungibile")
            else:
                print(f"   TOR: ❌ Non attivo")
            if b.get('assets'):
                print(f"   Assets: {', '.join(b.get('assets', []))}")
    
    def _cmd_best_gateway(self):
        """Miglior gateway - MOSTRA TUTTE LE INFO"""
        asset = input("Asset (es. RLUSD): ").strip()
        if not asset:
            print_red("❌ Specifica un asset")
            return
        result = self.backend.get_best_gateway(asset)
        if result.get("success"):
            gw = result.get("gateway", {})
            if not gw:
                print_yellow(f"⚠️ Nessun gateway trovato per {asset}")
                return
            
            print_bold(f"\n🏆 MIGLIOR GATEWAY PER {asset.upper()}")
            print("=" * 70)
            print(f"   Nome:           {gw.get('name', 'UNKNOWN')}")
            print(f"   Gateway ID:     {gw.get('gateway_id', 'N/A')}")
            print(f"   Hops:           {gw.get('hops', '?')}")
            print(f"   RTT Reticulum:  {gw.get('latency_ms', '?')}ms")
            print(f"   Reputazione:    {gw.get('reputation', 50)}")
            print(f"   Affidabilità:   {gw.get('reliability', 0):.2f}")
            print(f"   Internet:       {'✅' if gw.get('has_internet') else '❌'}")
            print(f"   Status:         {'✅ ONLINE' if gw.get('is_online') else '❌ OFFLINE'}")
            print("-" * 70)
            
            if gw.get('xrp_reachable'):
                print(f"   XRP:            ✅ Raggiungibile ({gw.get('xrp_latency_ms', '?')}ms)")
            else:
                print(f"   XRP:            ❌ Non raggiungibile")
            
            if gw.get('stellar_reachable'):
                print(f"   Stellar:        ✅ Raggiungibile ({gw.get('stellar_latency_ms', '?')}ms)")
            else:
                print(f"   Stellar:        ❌ Non raggiungibile")
            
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
            print_red(f"❌ {result.get('message', 'Errore')}")
    
    def _cmd_request_info(self):
        """Richiedi info a un gateway specifico - USA discover_gateways()"""
        if not self.backend.metrics:
            print_red("❌ Metriche non disponibili")
            return
        
        result = self.backend.discover_gateways(active_only=False)
        
        if not result.get("success"):
            print_red(f"❌ {result.get('message', 'Errore')}")
            return
        
        gateways = result.get("gateways", [])
        
        my_id = self.backend.reticulum.gateway_address if hasattr(self.backend.reticulum, 'gateway_address') else None
        if my_id:
            gateways = [g for g in gateways if g.get('gateway_id') != my_id]
        
        if not gateways:
            print_yellow("⚠️ Solo il proprio gateway trovato, nessun peer disponibile")
            return
        
        print_blue("🔍 Gateway disponibili:")
        print(f"   Trovati {len(gateways)} gateway (escluso se stesso)")
        for i, gw in enumerate(gateways, 1):
            name = gw.get('name', 'UNKNOWN')
            gw_id = gw.get('gateway_id', '?')
            hops = gw.get('hops', '?')
            rssi = gw.get('rssi')
            rssi_str = f" RSSI:{rssi:.1f}dBm" if rssi is not None else ""
            print(f"   {i}) {name} ({gw_id}) Hops:{hops}{rssi_str}")
        
        try:
            choice = input("\nScegli gateway (numero): ").strip()
            if not choice:
                return
            
            idx = int(choice) - 1
            if 0 <= idx < len(gateways):
                gateway_id = gateways[idx].get('gateway_id')
                if gateway_id:
                    print_blue(f"📡 Richiedo info a {gateway_id}")
                    result = self.backend.request_gateway_info(gateway_id)
                    
                    if result.get("success"):
                        peer = result.get("peer")
                        if peer:
                            self.backend._show_single_peer(peer)
                        else:
                            print_green("✅ Richiesta inviata e risposta ricevuta!")
                    else:
                        print_red(f"❌ {result.get('message', 'Errore')}")
                else:
                    print_red("❌ Gateway ID non valido")
            else:
                print_red("❌ Scelta non valida")
        except ValueError:
            print_red("❌ Inserisci un numero valido")
    
    def _cmd_test_gateways(self):
        """Testa tutti i gateway attivi"""
        print("\n📡 Test di tutti i gateway attivi in corso...")
        print("   Questo aggiornerà i dati dei peer nel database.")
        print("   Per vedere la classifica, usa '6) Peer metriche'.\n")
        
        result = self.backend.test_all_gateways()
        
        if not result.get("success"):
            print_red(f"❌ {result.get('message', 'Errore')}")
            return
        
        results = result.get("results", [])
        
        if not results:
            print_yellow("⚠️ Nessun gateway attivo trovato")
            return
        
        print_bold(f"\n📊 TEST COMPLETATO")
        print("=" * 80)
        print(f"   Gateway testati: {result.get('count', 0)}")
        print(f"   Risposte ricevute: {result.get('successful', 0)}")
        print("=" * 80)
        
        print("\n📋 RISULTATI:")
        print("-" * 100)
        print(f"{'#':<3} {'Nome':<20} {'Reticulum':<12} {'Internet':<10} {'TOR':<8} {'Hops':<6}")
        print("-" * 100)
        
        for idx, r in enumerate(results, 1):
            reticulum_status = "✅ ONLINE" if r.get('status') == "✅ ONLINE" else "❌ OFFLINE"
            internet_status = "🌐 SI" if r.get('has_internet', False) else "📡 NO"
            tor_status = r.get('tor_status', '—')
            hops = r.get('hops', '?')
            
            print(f"{idx:<3} {r.get('name', 'UNKNOWN'):<20} {reticulum_status:<12} {internet_status:<10} {tor_status:<8} {hops:<6}")
        
        print("-" * 100)
        print("\n📌 Legenda:")
        print("   Reticulum: ✅ ONLINE = raggiungibile via rete Reticulum")
        print("   Internet:  🌐 SI  = gateway ha accesso a internet")
        print("   Internet:  📡 NO  = gateway NON ha accesso a internet")
        print("   TOR:       🧅✅  = TOR attivo e raggiungibile")
        print("   TOR:       🧅❌  = TOR attivo ma non raggiungibile")
        print("   TOR:       —      = TOR non attivo")
        
        print_green("\n✅ Dati aggiornati! Usa '6) Peer metriche' per vedere la classifica completa.")

    def _cmd_remove_gateway(self):
        """Rimuovi un gateway manualmente da announce_cache e gateway_peers"""
        print("\n🗑️ RIMUOVI GATEWAY MANUALMENTE")
        print("=" * 60)
        print("   Questa operazione rimuove il gateway da:")
        print("   - announce_cache.db (annunci)")
        print("   - gateway_peers.db (metriche)")
        print("")
        
        result = self.backend.discover_gateways(active_only=False)
        if not result.get("success"):
            print_red(f"❌ {result.get('message', 'Errore')}")
            return
        
        gateways = result.get("gateways", [])
        if not gateways:
            print_yellow("⚠️ Nessun gateway trovato")
            return
        
        print("📋 GATEWAY DISPONIBILI:")
        print("-" * 80)
        print(f"{'#':<4} {'Nome':<20} {'ID':<38} {'Last Seen'}")
        print("-" * 80)
        
        for i, gw in enumerate(gateways, 1):
            name = gw.get('name', 'UNKNOWN')[:18]
            gw_id = gw.get('gateway_id', '?')
            last_seen = gw.get('last_seen')
            if last_seen:
                last_str = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(last_seen))
            else:
                last_str = 'Mai'
            print(f"{i:<4} {name:<20} {gw_id:<38} {last_str}")
        
        print("-" * 80)
        print("")
        
        choice = input("Numero gateway da rimuovere (o Invio per annullare): ").strip()
        if not choice:
            print_yellow("❌ Operazione annullata")
            return
        
        try:
            idx = int(choice) - 1
            if idx < 0 or idx >= len(gateways):
                print_red("❌ Numero non valido")
                return
            
            gw = gateways[idx]
            gw_id = gw.get('gateway_id')
            name = gw.get('name', 'UNKNOWN')
            
            print(f"\n⚠️ Stai per rimuovere: {name} ({gw_id[:16]}...)")
            confirm = input("   Confermi? (s/N): ").strip().lower()
            if confirm != 's':
                print_yellow("❌ Operazione annullata")
                return
            
            result = self.backend.remove_gateway(gw_id)
            if result.get("success"):
                print_green(f"✅ {result.get('message', 'Rimosso con successo')}")
                if result.get("removed_from_announce"):
                    print("   ✅ Rimosso da announce_cache.db")
                if result.get("removed_from_peers"):
                    print("   ✅ Rimosso da gateway_peers.db")
            else:
                print_red(f"❌ {result.get('message', 'Errore')}")
                
        except ValueError:
            print_red("❌ Inserisci un numero valido")

    def _cmd_toggle_internet(self):
        """Toggle uso internet / reticulum"""
        current = self.backend.use_internet
        self.backend.set_use_internet(not current)
        if current:
            print_green("🌐 Modalità Internet disattivata")
            print_yellow("   Le operazioni useranno Reticulum (se disponibile)")
        else:
            print_green("🌐 Modalità Internet attivata")
            print_yellow("   Le operazioni useranno connessione diretta")

    def _cmd_toggle_tor(self):
        """Toggle TOR (rete anonima)"""
        current = self.backend.use_tor
        
        if not current:
            print_blue("🧅 Verifica connessione TOR...")
            if not self.backend._test_tor():
                print_yellow("⚠️ TOR non risponde su localhost:9050")
                print_yellow("   Assicurati che TOR sia in esecuzione.")
                print_yellow("   Per avviarlo: tor (in un terminale separato)")
                confirm = input("   Attivare comunque? (s/N): ").strip().lower()
                if confirm != 's':
                    print_yellow("❌ TOR non attivato")
                    return
        
        self.backend.set_use_tor(not current)
        
        if current:
            print_green("🧅 TOR disattivato")
            print_yellow("   Le connessioni al ledger useranno internet diretto")
        else:
            print_green("🧅 TOR attivato")
            print_yellow("   Le connessioni al ledger useranno rete TOR (più lento)")
            if self.backend._test_tor():
                print_green("✅ TOR raggiungibile e funzionante")
            else:
                print_yellow("⚠️ TOR non risponde. Controlla il demone.")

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
            print("  📇 RUBRICA INDIRIZZI")
            print("=" * 50)
            print(f"  Totale contatti: {stats.get('total', 0)}")
            print(f"  Manuali: {stats.get('manual', 0)} | Automatici: {stats.get('auto', 0)}")
            print(f"  Preferiti: {stats.get('favorites', 0)}")
            print(f"  XRP: {stats.get('xrp', 0)} | XLM: {stats.get('xlm', 0)}")
            print("")
            
            print("  1) Lista contatti")
            print("  2) Cerca contatto")
            print("  3) Aggiungi contatto")
            print("  4) Modifica contatto")
            print("  5) Elimina contatto")
            print("  6) Toggle preferito")
            print("  0) Torna al menu principale")
            print("-" * 50)
            
            sub = input("\nScelta: ").strip()
            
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
                print_red("❌ Scelta non valida")
    
    def _cmd_list_contacts(self):
        """Lista tutti i contatti"""
        sort_by = input("Ordina per (name/last_used/tx_count) [name]: ").strip() or "name"
        
        result = self.backend.get_contacts(sort_by=sort_by)
        
        if not result.get("success"):
            print_red(f"❌ {result.get('message', 'Errore')}")
            return
        
        contacts = result.get("contacts", [])
        
        if not contacts:
            print_yellow("📭 Nessun contatto in rubrica")
            return
        
        print_bold(f"\n📇 RUBRICA ({len(contacts)} contatti)")
        print("=" * 140)
        print(f"{'#':<4} {'⭐':<3} {'Nome':<22} {'Indirizzo':<40} {'Crypto':<6} {'Tipo':<8} {'TX':<6} {'Ultimo uso'}")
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
        print(f"Totale: {len(contacts)} contatti")
    
    def _cmd_search_contacts(self):
        """Cerca contatti"""
        query = input("Cerca (nome o indirizzo): ").strip()
        if not query:
            print_yellow("❌ Inserisci un termine di ricerca")
            return
        
        result = self.backend.get_contacts(search=query)
        
        if not result.get("success"):
            print_red(f"❌ {result.get('message', 'Errore')}")
            return
        
        contacts = result.get("contacts", [])
        
        if not contacts:
            print_yellow(f"📭 Nessun contatto trovato per '{query}'")
            return
        
        print_bold(f"\n🔍 RISULTATI PER '{query}' ({len(contacts)} contatti)")
        print("=" * 140)
        print(f"{'#':<4} {'⭐':<3} {'Nome':<22} {'Indirizzo':<40} {'Crypto':<6} {'Tipo':<8} {'TX':<6} {'Ultimo uso'}")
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
        address = input("Indirizzo: ").strip()
        if not address:
            print_red("❌ Indirizzo obbligatorio")
            return
        
        # Verifica se esiste già
        existing = self.backend.get_contact(address)
        if existing.get("success") and existing.get("contact"):
            print_yellow(f"⚠️ Contatto già esistente: {existing['contact'].get('name')}")
            overwrite = input("   Sovrascrivere? (s/N): ").strip().lower()
            if overwrite != 's':
                return
        
        name = input("Nome: ").strip()
        if not name:
            name = address[:12]
        
        crypto = input("Crypto (XRP/XLM) [XRP]: ").strip().upper() or "XRP"
        network = input("Network (mainnet/testnet) [mainnet]: ").strip().lower() or "mainnet"
        tags = input("Tags (separati da virgola): ").strip()
        tags_list = [t.strip() for t in tags.split(",")] if tags else []
        notes = input("Note: ").strip()
        is_favorite = input("Preferito? (s/N): ").strip().lower() == 's'
        
        result = self.backend.add_contact(address, name, crypto, network, tags_list, notes, is_favorite)
        
        if result.get("success"):
            print_green(f"✅ Contatto '{name}' aggiunto!")
        else:
            print_red(f"❌ {result.get('message', 'Errore')}")
    
    def _cmd_edit_contact(self):
        """Modifica contatto"""
        # Prima lista contatti
        result = self.backend.get_contacts()
        if not result.get("success"):
            print_red(f"❌ {result.get('message', 'Errore')}")
            return
        
        contacts = result.get("contacts", [])
        if not contacts:
            print_yellow("📭 Nessun contatto in rubrica")
            return
        
        print_bold("\n📇 SELEZIONA CONTATTO DA MODIFICARE")
        print("=" * 120)
        print(f"{'#':<4} {'Nome':<22} {'Indirizzo':<40} {'Crypto':<6} {'Tipo':<8}")
        print("-" * 120)
        
        for i, c in enumerate(contacts, 1):
            name = c.get("name", "N/A")[:20]
            address = c.get("address", "N/A")[:38]
            crypto = c.get("crypto", "XRP")
            source = c.get("source", "auto")[:6]
            print(f"{i:<4} {name:<22} {address:<40} {crypto:<6} {source:<8}")
        
        print("=" * 120)
        
        choice = input("\nNumero contatto (o Invio): ").strip()
        if not choice or not choice.isdigit():
            return
        
        idx = int(choice) - 1
        if idx < 0 or idx >= len(contacts):
            print_red("❌ Numero non valido")
            return
        
        contact = contacts[idx]
        address = contact.get("address")
        
        print(f"\n📝 MODIFICA CONTATTO: {contact.get('name')}")
        print("-" * 40)
        
        name = input(f"Nome [{contact.get('name')}]: ").strip()
        if not name:
            name = contact.get('name')
        
        crypto = input(f"Crypto (XRP/XLM) [{contact.get('crypto')}]: ").strip().upper()
        if not crypto:
            crypto = contact.get('crypto')
        
        tags_input = input(f"Tags [{', '.join(contact.get('tags', []))}]: ").strip()
        tags_list = [t.strip() for t in tags_input.split(",")] if tags_input else contact.get('tags', [])
        
        notes = input(f"Note [{contact.get('notes', '')}]: ").strip()
        if not notes:
            notes = contact.get('notes', '')
        
        is_favorite = contact.get('is_favorite', False)
        fav_input = input(f"Preferito? (s/N) [{ 'S' if is_favorite else 'N'}]: ").strip().lower()
        if fav_input == 's':
            is_favorite = True
        elif fav_input == 'n':
            is_favorite = False
        
        result = self.backend.add_contact(address, name, crypto, None, tags_list, notes, is_favorite)
        
        if result.get("success"):
            print_green(f"✅ Contatto '{name}' aggiornato!")
        else:
            print_red(f"❌ {result.get('message', 'Errore')}")
    
    def _cmd_delete_contact(self):
        """Elimina contatto"""
        # Prima lista contatti
        result = self.backend.get_contacts()
        if not result.get("success"):
            print_red(f"❌ {result.get('message', 'Errore')}")
            return
        
        contacts = result.get("contacts", [])
        if not contacts:
            print_yellow("📭 Nessun contatto in rubrica")
            return
        
        print_bold("\n🗑️ SELEZIONA CONTATTO DA ELIMINARE")
        print("=" * 120)
        print(f"{'#':<4} {'Nome':<22} {'Indirizzo':<40} {'Crypto':<6} {'Tipo':<8}")
        print("-" * 120)
        
        for i, c in enumerate(contacts, 1):
            name = c.get("name", "N/A")[:20]
            address = c.get("address", "N/A")[:38]
            crypto = c.get("crypto", "XRP")
            source = c.get("source", "auto")[:6]
            print(f"{i:<4} {name:<22} {address:<40} {crypto:<6} {source:<8}")
        
        print("=" * 120)
        
        choice = input("\nNumero contatto da eliminare (o Invio): ").strip()
        if not choice or not choice.isdigit():
            return
        
        idx = int(choice) - 1
        if idx < 0 or idx >= len(contacts):
            print_red("❌ Numero non valido")
            return
        
        contact = contacts[idx]
        address = contact.get("address")
        name = contact.get("name")
        
        print(f"\n⚠️ Stai per eliminare: {name} ({address[:16]}...)")
        confirm = input("   Confermi? (s/N): ").strip().lower()
        if confirm != 's':
            print_yellow("❌ Operazione annullata")
            return
        
        result = self.backend.delete_contact(address)
        
        if result.get("success"):
            print_green(f"✅ Contatto '{name}' eliminato!")
        else:
            print_red(f"❌ {result.get('message', 'Errore')}")
    
    def _cmd_toggle_favorite(self):
        """Toggle preferito per un contatto"""
        # Prima lista contatti
        result = self.backend.get_contacts()
        if not result.get("success"):
            print_red(f"❌ {result.get('message', 'Errore')}")
            return
        
        contacts = result.get("contacts", [])
        if not contacts:
            print_yellow("📭 Nessun contatto in rubrica")
            return
        
        print_bold("\n⭐ TOGGLE PREFERITO")
        print("=" * 120)
        print(f"{'#':<4} {'⭐':<3} {'Nome':<22} {'Indirizzo':<40} {'Crypto':<6}")
        print("-" * 120)
        
        for i, c in enumerate(contacts, 1):
            star = "⭐" if c.get("is_favorite") else " "
            name = c.get("name", "N/A")[:20]
            address = c.get("address", "N/A")[:38]
            crypto = c.get("crypto", "XRP")
            print(f"{i:<4} {star:<3} {name:<22} {address:<40} {crypto:<6}")
        
        print("=" * 120)
        
        choice = input("\nNumero contatto (o Invio): ").strip()
        if not choice or not choice.isdigit():
            return
        
        idx = int(choice) - 1
        if idx < 0 or idx >= len(contacts):
            print_red("❌ Numero non valido")
            return
        
        contact = contacts[idx]
        address = contact.get("address")
        name = contact.get("name")
        
        result = self.backend.toggle_favorite(address)
        
        if result.get("success"):
            new_status = not contact.get("is_favorite", False)
            if new_status:
                print_green(f"⭐ '{name}' aggiunto ai preferiti!")
            else:
                print_yellow(f"⭐ '{name}' rimosso dai preferiti")
        else:
            print_red(f"❌ {result.get('message', 'Errore')}")

# ============================================================
# MAIN
# ============================================================

def main():
    """Entry point"""
    cli = PaxWalletCLI()
    cli.run()


if __name__ == "__main__":
    main()