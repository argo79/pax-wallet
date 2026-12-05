#!/usr/bin/env python3
"""
wallet_backend.py - Backend API per PAX Wallet
"""

import sys
import json
import re
import logging
import time
import os
import io
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, Any, List, Union, Tuple
import threading

from i18n import N_
from paths import (config_path as app_config_path,
                   data_file as persistent_file,
                   data_path as persistent_path)
from utils.constants import DROPS_PER_XRP, STELLAR_BASE_FEE, STELLAR_NODE_URLS, XRP_NODE_URLS


def _t(key: str, **params) -> str:
    """Traduzione lazy per messaggi a livello modulo (import-time)."""
    return N_().t(key, **params)

# ============================================================
# VERSIONE
# ============================================================
VERSION = "1.1.1"
__version__ = VERSION

# ============================================================
# COLORI PER OUTPUT (indipendenti)
# ============================================================

class Colors:
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    RED = '\033[91m'
    CYAN = '\033[96m'
    BOLD = '\033[1m'
    RESET = '\033[0m'

def print_green(msg): print(f"{Colors.GREEN}{msg}{Colors.RESET}")
def print_yellow(msg): print(f"{Colors.YELLOW}{msg}{Colors.RESET}")
def print_blue(msg): print(f"{Colors.BLUE}{msg}{Colors.RESET}")
def print_red(msg): print(f"{Colors.RED}{msg}{Colors.RESET}")
def print_cyan(msg): print(f"{Colors.CYAN}{msg}{Colors.RESET}")
def print_bold(msg): print(f"{Colors.BOLD}{msg}{Colors.RESET}")

# ============================================================
# PATCH PER RETICULUM
# ============================================================
import RNS
try:
    from RNS.Interfaces import Interface
except ImportError:
    class Interface:
        pass
    setattr(RNS, 'Interface', Interface)
    if not hasattr(RNS, 'Interfaces'):
        class Interfaces:
            pass
        RNS.Interfaces = Interfaces
    setattr(RNS.Interfaces, 'Interface', Interface)

# ============================================================
# IMPORTA I MODULI CORE
# ============================================================

from core_wrapper import create_core, CoreWallet, get_core_path
from wallet_api import create_wallet, UnifiedWallet
from wallet_manager import HybridXRPManager, WalletInfo, CoreTrustlineInfo

# ============================================================
# IMPORT ADDRESS BOOK
# ============================================================

try:
    from address_book import AddressBook
    ADDRESS_BOOK_AVAILABLE = True
except ImportError as e:
    ADDRESS_BOOK_AVAILABLE = False
    print(_t("backend.module.address_book_unavailable", e=e))

# ============================================================
# IMPORT COMANDI XLM
# ============================================================

try:
    from commands.xlm_commands import send_xlm, history_xlm, info_xlm, faucet_xlm
    XLM_AVAILABLE = True
except ImportError as e:
    XLM_AVAILABLE = False
    print(_t("backend.module.xlm_unavailable", e=e))
    def send_xlm(cli, args):
        print(_t("backend.module.xlm_command_missing"))
    def history_xlm(cli, args):
        print(_t("backend.module.xlm_command_missing"))
    def info_xlm(cli, args):
        print(_t("backend.module.xlm_command_missing"))
    def faucet_xlm(cli):
        print(_t("backend.module.xlm_command_missing"))

# ============================================================
# IMPORT RETICULUM MANAGER
# ============================================================

try:
    from reticulum.reticulum_manager import ReticulumManager, ReticulumConfig
    RETICULUM_AVAILABLE = True
except ImportError as e:
    RETICULUM_AVAILABLE = False
    print(_t("backend.module.reticulum_unavailable", e=e))

try:
    from reticulum.gateway_metrics import GatewayMetrics
    METRICS_AVAILABLE = True
except ImportError as e:
    METRICS_AVAILABLE = False
    print(_t("backend.module.metrics_unavailable", e=e))

import colorama
colorama.init()

# ============================================================
# IMPORT UTILITY CONDIVISE
# ============================================================

from utils.helpers import (
    format_time_ago,
    parse_tx_date,
    decode_currency_hex,
    validate_wallet_name,
    format_address,
    get_network_display,
    get_active_wallet_name,
    get_wallet_display,
)

# ============================================================
# CLASSE BACKEND
# ============================================================

class WalletBackend:
    """
    Backend per PAX Wallet - INDIPENDENTE e COMPLETO
    Contiene TUTTA la logica che era in WalletCLI
    """
    
    def __init__(self, password: str = None, lang: Optional[str] = None):
        self.i18n = N_(lang)
        self.t = self.i18n.t
        # Wallet state
        self.wallet: Optional[UnifiedWallet] = None
        # Dati persistenti (su Android ``files/``, non ``files/app``)
        self.data_file = str(persistent_file("wallet_cli.db"))
        self.wallets_dir = persistent_path("wallets")
        self.active_wallet_name_file = persistent_file("active_wallet.txt")
        self.rubrica_file = persistent_file("rubrica.json")
        self._interactive_mode = False
        
        # Password
        self._wallet_password = password
        self._password_verified = bool(password)

        # Migrazione una-tantum: vecchio file singolo -> wallets/<nome>.json
        try:
            self._migrate_legacy_wallet_file()
        except Exception as _exc:  # pragma: no cover - difensivo
            print_yellow(f"[wallet] migrazione legacy saltata: {_exc}")
        
        # Address Book
        self.address_book = None
        if password and ADDRESS_BOOK_AVAILABLE:
            try:
                self.address_book = AddressBook(password)
            except Exception as e:
                print_yellow(self.t("backend.init__.errore_inizializzazione_rubrica_e", e=e))
        
        # Reticulum
        self.reticulum: Optional[ReticulumManager] = None
        self.reticulum_initialized = False
        self.reticulum_config = ReticulumConfig()
        
        # LEGGI IL FLAG INTERNET DAL CONFIG
        self.use_internet = getattr(self.reticulum_config, 'use_internet', True)
        print_green(self.t("backend.init__.modalit_internet_on_if_self_use_internet", arg1='ON' if self.use_internet else 'OFF (Reticulum)'))

        # LEGGI IL FLAG TOR DAL CONFIG
        self.use_tor = getattr(self.reticulum_config, 'use_tor', False)
        self.tor_socks_port = getattr(self.reticulum_config, 'tor_socks_port', 9050)
        self.tor_timeout_seconds = getattr(self.reticulum_config, 'tor_timeout_seconds', 30)

        if self.use_tor:
            print_blue(self.t("backend.init__.tor_attivo_su_localhost_self_tor_socks_p", arg1=self.tor_socks_port))
        else:
            print_green(self.t("backend.init__.tor_off"))
        
        self._update_proxy()

        # PATCH PER COMPATIBILITÀ - USA IL VALORE DAL CONFIG!
        discover_since = getattr(self.reticulum_config, 'discover_since_seconds', 86400)
        
        if not hasattr(self.reticulum_config, 'gateway'):
            self.reticulum_config.gateway = type('obj', (object,), {'discover_since_seconds': discover_since})()
        if not hasattr(self.reticulum_config, 'wallet'):
            self.reticulum_config.wallet = type('obj', (object,), {'discover_since_seconds': discover_since})()
        
        self.metrics = None
        self._public_ip = None
        self._public_ip_ts = 0.0
        
        self._cached_wallet_list = None
        self._cached_wallet_list_time = 0
        self._cache_ttl = 2
        
        # Inizializza Reticulum
        if RETICULUM_AVAILABLE:
            self._init_reticulum()
    
    # ============================================================
    # RETICULUM - INIZIALIZZAZIONE
    # ============================================================
    
    def _init_reticulum(self):
        """Inizializza Reticulum UNA SOLA VOLTA"""
        if not RETICULUM_AVAILABLE:
            return
        
        if not self.reticulum_initialized:
            self.reticulum = ReticulumManager()
            
            if METRICS_AVAILABLE:
                try:
                    gateway_name = self.reticulum.config.gateway_name if hasattr(self.reticulum, 'config') else "Gateway"
                    self.metrics = GatewayMetrics(self.reticulum.identity, gateway_name=gateway_name)
                    self.metrics.set_my_gateway_id(self.reticulum.gateway_address)
                    
                    if hasattr(self.reticulum, 'config'):
                        self.metrics.set_use_internet(self.reticulum.config.use_internet)
                        self.metrics.set_ledger_timeout(self.reticulum.config.ledger_timeout_seconds)
                        self.metrics.set_ledger_check_interval(self.reticulum.config.ledger_check_interval)
                    
                    self.reticulum.set_metrics(self.metrics)
                    print_green(self.t("backend.init_reticulum.metrics_create_e_collegate_nome_gateway_", gateway_name=gateway_name))
                except Exception as e:
                    print_yellow(self.t("backend.init_reticulum.errore_avvio_metriche_e", e=e))
                    self.metrics = None
            
            self.reticulum.init()
            self.reticulum_initialized = True
            
            if METRICS_AVAILABLE and self.metrics:
                try:
                    self.metrics.start_query_loop(interval=3600, max_peers=10, max_hops=3)
                    print_green(self.t("backend.init_reticulum.metriche_gateway_avviate"))
                except Exception as e:
                    print_yellow(self.t("backend.init_reticulum.errore_avvio_query_loop_e", e=e))
            else:
                print_yellow(self.t("backend.init_reticulum.metrics_non_disponibili"))
            
            status = self.reticulum.get_status()
            print_green(self.t("backend.init_reticulum.reticulum_attivo_per_tutta_la_sessione"))
            print_yellow(self.t("backend.init_reticulum.gateway_hash_status_get_gateway_address_", arg1=status.get('gateway_address', 'N/A')))
            print_yellow(self.t("backend.init_reticulum.wallet_hash_status_get_wallet_address_n_", arg1=status.get('wallet_address', 'N/A')))
            if self.metrics:
                print_green(self.t("backend.init_reticulum.metrics_disponibili"))
            else:
                print_red(self.t("backend.init_reticulum.metrics_non_disponibili_2"))
    
    def set_use_internet(self, enabled: bool) -> bool:
        """Imposta modalità internet e salva nel config"""
        self.use_internet = enabled
        
        try:
            import json
            config_path = app_config_path()
            if config_path.exists():
                with open(config_path, 'r') as f:
                    config = json.load(f)
                config["gateway"]["internet"] = "on" if enabled else "off"
                with open(config_path, 'w') as f:
                    json.dump(config, f, indent=4)
                print_green(self.t("backend.set_use_internet.config_aggiornato_internet_on_if_enabled", arg1='on' if enabled else 'off'))
            else:
                config = {
                    "gateway": {"internet": "on" if enabled else "off"},
                    "wallet": {},
                    "sync": {},
                    "background": False
                }
                with open(config_path, 'w') as f:
                    json.dump(config, f, indent=4)
        except Exception as e:
            print_yellow(self.t("backend.set_use_internet.errore_salvataggio_config_e", e=e))
            return False
        
        if self.metrics:
            self.metrics.set_use_internet(enabled)
        
        if enabled:
            print_green(self.t("backend.set_use_internet.internet_on"))
        else:
            print_green(self.t("backend.set_use_internet.internet_off_usa_reticulum"))
        return True

    def _update_proxy(self):
        if self.use_tor:
            proxy = f"socks5h://127.0.0.1:{self.tor_socks_port}"
            os.environ['HTTP_PROXY'] = proxy
            os.environ['HTTPS_PROXY'] = proxy
            os.environ['ALL_PROXY'] = proxy
            print_blue(self.t("backend.update_proxy.tor_attivo_proxy_su_proxy", proxy=proxy))
        else:
            os.environ.pop('HTTP_PROXY', None)
            os.environ.pop('HTTPS_PROXY', None)
            os.environ.pop('ALL_PROXY', None)
            print_green(self.t("backend.update_proxy.tor_disattivato_connessione_diretta"))
        self._client = None

    def _test_tor(self) -> bool:
        if not self.use_tor:
            return False
        try:
            import socket
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(3)
            sock.connect(('127.0.0.1', self.tor_socks_port))
            sock.close()
            return True
        except Exception:
            try:
                import socket
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(3)
                sock.connect(('localhost', self.tor_socks_port))
                sock.close()
                return True
            except:
                return False

    def set_use_tor(self, enabled: bool) -> bool:
        self.use_tor = enabled
        self._update_proxy()
        try:
            import json
            config_path = app_config_path()
            if config_path.exists():
                with open(config_path, 'r') as f:
                    config = json.load(f)
                config["gateway"]["use_tor"] = "on" if enabled else "off"
                with open(config_path, 'w') as f:
                    json.dump(config, f, indent=4)
                print_green(self.t("backend.set_use_tor.config_tor_aggiornato_on_if_enabled_else", arg1='on' if enabled else 'off'))
            return True
        except Exception as e:
            print_red(self.t("backend.set_use_tor.errore_salvataggio_config_tor_e", e=e))
            return False

    def _get_public_ip(self) -> str:
        """Ottiene IP pubblico via TOR o diretto (con cache breve, 300s)."""
        import time as _t
        now = _t.time()
        if self._public_ip and (now - self._public_ip_ts) < 300:
            return self._public_ip
        try:
            import requests
            session = requests.Session()
            
            if self.use_tor:
                proxy = f"socks5h://127.0.0.1:{self.tor_socks_port}"
                session.proxies = {'http': proxy, 'https': proxy}
            else:
                session.trust_env = False
            
            r = session.get("https://api.ipify.org?format=json", timeout=10)
            if r.status_code == 200:
                self._public_ip = r.json().get("ip", "N/A")
                self._public_ip_ts = now
                return self._public_ip
        except Exception as e:
            print_yellow(self.t("backend.get_public_ip.errore_ip_pubblico_e", e=e))
        return self._public_ip or "N/A"

    # ============================================================
    # RETICULUM - RPC PER OPERAZIONI LEDGER
    # ============================================================

    def _select_best_gateway(self, asset: str = None) -> Optional[Dict]:
        if not self.metrics:
            print_red(self.t("backend.select_best_gateway.metrics_non_disponibili"))
            return None
        
        best = self.metrics.get_best_gateway(asset)
        
        # scarta un gateway non visto recentemente (metriche aggiornate ogni ora)
        if best:
            try:
                last_seen = int(best.get('last_seen') or 0)
            except (TypeError, ValueError):
                last_seen = 0
            if last_seen and (int(time.time()) - last_seen) > 3600:
                print_yellow("[reticulum] gateway migliore non visto da oltre 60 minuti: lo ignoro")
                best = None

        if best:
            if self.use_tor:
                if not (best.get('tor_enabled') and best.get('tor_reachable')):
                    peers = self.metrics.get_all_peers()
                    tor_candidates = [
                        p for p in peers 
                        if p.get('is_online') 
                        and p.get('has_internet') 
                        and p.get('tor_enabled') 
                        and p.get('tor_reachable')
                    ]
                    if not tor_candidates:
                        print_red(self.t("backend.select_best_gateway.tor_on_nessun_gateway_con_tor_internet_d"))
                        return None
                    tor_candidates.sort(key=lambda p: (
                        p.get('hops', 999),
                        p.get('latency_ms', 99999),
                        -p.get('reputation', 0),
                        -p.get('reliability', 0)
                    ))
                    best = tor_candidates[0]
                    print_blue(self.t("backend.select_best_gateway.tor_on_usando_gateway_con_tor_best_get_n", arg1=best.get('name', 'UNKNOWN')))
                else:
                    print_blue(self.t("backend.select_best_gateway.tor_on_gateway_con_tor_best_get_name_unk", arg1=best.get('name', 'UNKNOWN')))
            else:
                print_green(self.t("backend.select_best_gateway.gateway_scelto_best_get_name_unknown", arg1=best.get('name', 'UNKNOWN')))
            
            return best
        
        print_red(self.t("backend.select_best_gateway.nessun_gateway_disponibile_con_internet"))
        return None

    def _reticulum_gateway_candidates(self, limit: int = 3, asset: str = None) -> List[Dict]:
        """Migliori gateway disponibili (recenti, escluso se stesso, TOR-aware)."""
        if not self.metrics or not self.reticulum:
            return []
        try:
            peers = self.metrics.get_all_peers() or []
        except Exception:
            peers = []
        if not peers:
            return []

        my_id = getattr(self.reticulum, 'gateway_address', None)
        now = int(time.time())
        max_age = 3600

        candidates = []
        for peer in peers:
            gw_id = peer.get('gateway_id')
            if not gw_id or gw_id == my_id:
                continue
            try:
                last_seen = int(peer.get('last_seen') or 0)
            except (TypeError, ValueError):
                last_seen = 0
            if last_seen and (now - last_seen) > max_age:
                continue
            if self.use_tor and not (peer.get('tor_enabled') and peer.get('tor_reachable')):
                continue
            if asset:
                assets = peer.get('assets') or []
                if isinstance(assets, str):
                    if asset not in assets:
                        continue
                elif asset not in assets:
                    continue
            candidates.append(peer)

        candidates.sort(key=lambda x: (
            x.get('hops') if x.get('hops') is not None else 999,
            x.get('latency_ms') if x.get('latency_ms') is not None else 99999,
            -(x.get('reputation') or 0),
        ))
        return candidates[:limit]

    def _send_reticulum_request(self, gateway_id: str, request: Dict, timeout: int = 90,
                                allow_fallback: bool = True) -> Optional[Dict]:
        """Invia la richiesta al gateway indicato; se fallisce prova gli altri."""
        response = self._send_reticulum_request_once(gateway_id, request, timeout)
        if response or not allow_fallback:
            return response

        for peer in self._reticulum_gateway_candidates(limit=3):
            other = peer.get('gateway_id')
            if not other or other == gateway_id:
                continue
            name = peer.get('name') or str(other)[:16]
            print_yellow(f"[reticulum] fallback sul gateway {name} (hops {peer.get('hops', '?')})")
            response = self._send_reticulum_request_once(other, request, timeout)
            if response:
                return response
        return None

    def _send_reticulum_request_once(self, gateway_id: str, request: Dict, timeout: int = 90) -> Optional[Dict]:
        if not self.reticulum:
            print_red(self.t("backend.send_reticulum_request.reticulum_non_disponibile"))
            return None
        
        try:
            import json
            import threading
            from RNS import Packet, Link, Identity, Destination, Resource
            
            dest_hash = bytes.fromhex(gateway_id)
            server_identity = Identity.recall(dest_hash)
            if not server_identity:
                print_red(self.t("backend.send_reticulum_request.identity_del_gateway_non_trovata"))
                return None
            
            server_destination = Destination(
                server_identity,
                Destination.OUT,
                Destination.SINGLE,
                "rns", "rec", "gateway"
            )
            
            link = Link(server_destination)
            link.set_resource_strategy(RNS.Link.ACCEPT_ALL)
            
            resource_data = None
            resource_received = threading.Event()
            resource_error = None
            
            def on_resource_started(resource):
                print(self.t("backend.send_reticulum_request.ricezione_resource_iniziata_resource_tot", arg1=resource.total_size))
            
            def on_resource_concluded(resource):
                nonlocal resource_data, resource_error
                if resource.status == RNS.Resource.COMPLETE:
                    try:
                        resource_data = resource.data.read()
                        print(self.t("backend.send_reticulum_request.resource_ricevuto_len_resource_data_byte", arg1=len(resource_data)))
                    except Exception as e:
                        resource_error = str(e)
                        print(self.t("backend.send_reticulum_request.errore_lettura_resource_e", e=e))
                else:
                    resource_error = f"Resource fallito: {resource.status}"
                    print(self.t("backend.send_reticulum_request.resource_error", resource_error=resource_error))
                resource_received.set()
            
            link.set_resource_started_callback(on_resource_started)
            link.set_resource_concluded_callback(on_resource_concluded)
            
            link_established = threading.Event()
            def on_link_established(link_obj):
                link_established.set()
            link.set_link_established_callback(on_link_established)
            
            if not link_established.wait(30):
                link.teardown()
                print_red(self.t("backend.send_reticulum_request.timeout_connessione_al_gateway"))
                return None
            
            response_data = None
            response_received = threading.Event()
            
            def on_packet_received(message, packet):
                nonlocal response_data
                try:
                    data = json.loads(message.decode())
                    if data.get("type") == "ledger_relay_response":
                        response_data = data
                        response_received.set()
                    else:
                        print(self.t("backend.send_reticulum_request.pacchetto_ricevuto_data_get_type_unknown", arg1=data.get('type', 'unknown')))
                except Exception as e:
                    print(self.t("backend.send_reticulum_request.errore_parsing_pacchetto_e", e=e))
            
            link.set_packet_callback(on_packet_received)
            
            request_json = json.dumps(request)
            request_bytes = request_json.encode()
            
            if len(request_bytes) > 450:
                print(self.t("backend.send_reticulum_request.richiesta_grande_len_request_bytes_bytes", arg1=len(request_bytes)))
                try:
                    resource = RNS.Resource(request_bytes, link, is_response=False)
                    print(self.t("backend.send_reticulum_request.resource_inviato_len_request_bytes_bytes", arg1=len(request_bytes)))
                except Exception as e:
                    print(self.t("backend.send_reticulum_request.errore_invio_resource_e", e=e))
                    Packet(link, request_bytes).send()
                    print_blue(self.t("backend.send_reticulum_request.richiesta_inviata_a_gateway_id_16_pacche", arg1=gateway_id[:16], arg2=len(request_bytes)))
            else:
                Packet(link, request_bytes).send()
                print_blue(self.t("backend.send_reticulum_request.richiesta_inviata_a_gateway_id_16_len_re", arg1=gateway_id[:16], arg2=len(request_bytes)))
            
            start_time = time.time()
            while time.time() - start_time < timeout:
                if response_received.is_set() or resource_received.is_set():
                    break
                time.sleep(0.1)
            
            if resource_received.is_set() and resource_data and not resource_error:
                try:
                    response_data = json.loads(resource_data.decode())
                except Exception as e:
                    print_red(self.t("backend.send_reticulum_request.errore_decodifica_resource_e", e=e))
                    return None
            elif resource_error:
                print_red(self.t("backend.send_reticulum_request.errore_resource_resource_error", resource_error=resource_error))
                return None
            
            if response_data:
                try:
                    link.teardown()
                    print(self.t("backend.send_reticulum_request.link_chiuso_dopo_risposta"))
                except:
                    pass
                return response_data
            
            link.teardown()
            print_red(self.t("backend.send_reticulum_request.timeout_attesa_risposta_timeout_s", timeout=timeout))
            return None
            
        except Exception as e:
            print_red(self.t("backend.send_reticulum_request.errore_richiesta_reticulum_e", e=e))
            return None

    def _sign_and_submit_trustline_reticulum(self, asset: str, issuer: str, flags: int, limit_value: str = "1000000000") -> Dict[str, Any]:
        """Firma localmente una transazione TrustSet e la invia via Reticulum"""
        if not self.wallet or not self.wallet._xrp_manager:
            return {"success": False, "message": self.t("backend.sign_and_submit_trustline_reticulum.no_wallet")}
        
        try:
            from xrpl.models.transactions import TrustSet
            from crypto_signing import sign as xrpl_sign
            
            manager = self.wallet._xrp_manager
            wallet = manager.get_wallet()
            
            gateway = self._select_best_gateway()
            if not gateway:
                return {"success": False, "message": self.t("backend.sign_and_submit_trustline_reticulum.nessun_gateway_disponibile")}
            
            account_info_request = {
                "type": "ledger_relay",
                "version": "1.0",
                "operation": "get_account_info",
                "payload": {
                    "address": wallet.classic_address,
                    "network": manager.network,
                    "crypto": manager.crypto_type
                },
                "timestamp": int(time.time()),
                "client_gateway_id": self.reticulum.gateway_address
            }
            
            account_info_response = self._send_reticulum_request(gateway['gateway_id'], account_info_request)
            
            if not account_info_response or not account_info_response.get("success"):
                return {"success": False, "message": self.t("backend.sign_and_submit_trustline_reticulum.impossibile_ottenere_info_account_dal_ga")}
            
            account_info = account_info_response.get("result", {})
            sequence = account_info.get("sequence", 0)
            
            if sequence == 0:
                return {"success": False, "message": self.t("backend.sign_and_submit_trustline_reticulum.sequence_non_valida")}
            
            if len(asset) == 3:
                currency = asset
            else:
                currency_hex = asset.encode('utf-8').hex().upper()
                currency = currency_hex.ljust(40, '0')
            
            trust_set = TrustSet(
                account=wallet.classic_address,
                sequence=sequence,
                fee="10",
                flags=flags,
                limit_amount={
                    "currency": currency,
                    "issuer": issuer,
                    "value": limit_value
                }
            )
            
            signed = xrpl_sign(trust_set, wallet)
            
            tx_blob = signed.blob()
            if not tx_blob:
                return {"success": False, "message": self.t("backend.sign_and_submit_trustline_reticulum.errore_tx_blob_vuoto")}
            
            request = {
                "type": "ledger_relay",
                "version": "1.0",
                "operation": "submit_transaction",
                "payload": {
                    "tx_blob": tx_blob,
                    "network": manager.network,
                    "crypto": manager.crypto_type
                },
                "timestamp": int(time.time()),
                "client_gateway_id": self.reticulum.gateway_address
            }
            
            print_blue(self.t("backend.sign_and_submit_trustline_reticulum.invio_trustset_firmata_via_reticulum_a_g", arg1=gateway.get('name', 'UNKNOWN')))
            
            response = self._send_reticulum_request(gateway['gateway_id'], request, timeout=120)
            
            if response and response.get("success"):
                result = response.get("result", {})
                return {
                    "success": True,
                    "tx_hash": result.get("hash", "unknown"),
                    "message": self.t("backend.sign_and_submit_trustline_reticulum.transazione_inviata_via_gateway")
                }
            
            return {
                "success": False,
                "message": response.get("error", self.t("backend.common.send_error")) if response else self.t("backend.common.no_response")
            }
        
        except Exception as e:
            return {"success": False, "message": str(e)}

    def _get_balance_reticulum(self) -> Dict[str, Any]:
        """Ottiene il saldo via Reticulum da un gateway remoto"""
        if not self.reticulum or not self.metrics:
            return {"success": False, "balance": 0, "message": self.t("backend.get_balance_reticulum.reticulum_non_disponibile")}
        
        gateway = self._select_best_gateway()
        if not gateway:
            return {"success": False, "balance": 0, "message": self.t("backend.sign_and_submit_trustline_reticulum.nessun_gateway_disponibile")}
        
        address = self.wallet.get_address()
        crypto = self.wallet.get_crypto_type()
        network = self.wallet._xrp_manager.network
        
        request = {
            "type": "ledger_relay",
            "version": "1.0",
            "operation": "get_balance",
            "payload": {
                "address": address,
                "crypto": crypto,
                "network": network
            },
            "timestamp": int(time.time()),
            "client_gateway_id": self.reticulum.gateway_address
        }
        
        print_blue(self.t("backend.get_balance_reticulum.richiesta_saldo_via_reticulum_a_gateway_", arg1=gateway.get('name', 'UNKNOWN')))
        
        response = self._send_reticulum_request(gateway['gateway_id'], request)
        
        if response and response.get("success"):
            result = response.get("result", {})
            _rates = (response or {}).get("rates", {}) or {}
            if not _rates:
                try:
                    from reticulum.rates import fetch_rates
                    _rates = fetch_rates()
                except Exception:
                    _rates = {}
            return {
                "success": True,
                "balance": result.get("balance", 0),
                "crypto": result.get("crypto", crypto),
                "rates": _rates,
                "message": self.t("backend.get_balance_reticulum.saldo_da_gateway_gateway_get_name_unknow", arg1=gateway.get('name', 'UNKNOWN'))
            }
        
        return {
            "success": False,
            "balance": 0,
            "message": (response or {}).get("error", self.t("backend.common.ret_request_error"))
        }

    def _get_adapter(self):
        """Restituisce l'adapter crypto registrato per il wallet attivo (R7.4)."""
        from commands.base import get_adapter
        manager = self.wallet._xrp_manager if getattr(self, "wallet", None) else None
        crypto = getattr(manager, "crypto_type", None) if manager is not None else None
        if not crypto:
            crypto = getattr(self, "crypto", "XRP") or "XRP"
        return get_adapter(crypto, manager=manager, backend=self)

    def get_manager(self):
        """Accessor pubblico al manager del wallet attivo (puo' essere None)."""
        return self.wallet._xrp_manager if getattr(self, "wallet", None) else None

    def has_manager(self) -> bool:
        """True se il wallet attivo ha un manager inizializzato."""
        return self.get_manager() is not None

    def get_crypto_type(self) -> str:
        """Tipo crypto del wallet attivo ('XRP'/'XLM'/'')."""
        m = self.get_manager()
        return getattr(m, "crypto_type", "") if m is not None else ""

    def get_network(self) -> str:
        """Rete del wallet attivo ('mainnet'/'testnet'/'devnet'/'')."""
        m = self.get_manager()
        return getattr(m, "network", "") if m is not None else ""

    def get_balance(self, refresh: bool = True) -> Dict[str, Any]:
        """Ottiene il saldo (routing via adapter crypto, R7.4)."""
        return self._get_adapter().get_balance(refresh)

    def _impl_get_balance(self, refresh: bool = True) -> Dict[str, Any]:
        """Ottiene il saldo - usa Internet se disponibile, altrimenti Reticulum"""
        if not self.wallet or not self.wallet._xrp_manager:
            return {"success": False, "balance": 0.0, "crypto": "XRP", "message": self.t("backend.sign_and_submit_trustline_reticulum.no_wallet")}
        
        self._ensure_correct_network()
        manager = self.wallet._xrp_manager
        
        if not self.use_internet:
            print_blue(self.t("backend.get_balance.internet_off_uso_reticulum_per_il_saldo"))
            return self._get_balance_reticulum()
        
        try:
            balance = manager.get_balance(refresh)
            res = {"success": True, "balance": balance, "crypto": manager.crypto_type, "message": self.t("backend.get_balance.ok")}
            try:
                from reticulum.rates import fetch_rates
                res["rates"] = fetch_rates()
            except Exception:
                res["rates"] = {}
            return res
        except Exception as e:
            print_yellow(self.t("backend.get_balance.internet_fallito_e_fallback_a_reticulum", e=e))
            return self._get_balance_reticulum()

    def _get_history_reticulum(self, limit: int = 10) -> Dict[str, Any]:
        """Ottiene lo storico transazioni via Reticulum da un gateway"""
        if not self.reticulum or not self.metrics:
            return {"success": False, "transactions": [], "message": self.t("backend.get_balance_reticulum.reticulum_non_disponibile")}
        
        gateway = self._select_best_gateway()
        if not gateway:
            return {"success": False, "transactions": [], "message": self.t("backend.sign_and_submit_trustline_reticulum.nessun_gateway_disponibile")}
        
        address = self.wallet.get_address()
        crypto = self.wallet.get_crypto_type()
        network = self.wallet._xrp_manager.network
        
        request = {
            "type": "ledger_relay",
            "version": "1.0",
            "operation": "get_history",
            "payload": {
                "address": address,
                "crypto": crypto,
                "network": network,
                "limit": limit
            },
            "timestamp": int(time.time()),
            "client_gateway_id": self.reticulum.gateway_address
        }
        
        print_blue(self.t("backend.get_history_reticulum.richiesta_storico_via_reticulum_a_gatewa", arg1=gateway.get('name', 'UNKNOWN')))
        
        response = self._send_reticulum_request(gateway['gateway_id'], request)
        
        if response and response.get("success"):
            result = response.get("result", {})
            transactions = result.get("transactions", [])
            
            normalized = []
            for tx in transactions:
                if "tx_json" in tx:
                    normalized.append(tx)
                    continue
                
                if tx.get('_embedded', {}).get('records'):
                    normalized.append(tx)
                    continue
                
                if crypto == "XLM":
                    tx_data = {
                        "created_at": tx.get('created_at', ''),
                        "type": tx.get('type', ''),
                        "hash": tx.get('hash', ''),
                        "memo": tx.get('memo', ''),
                        "fee_charged": tx.get('fee_charged', 0),
                        "successful": tx.get('successful', True),
                        "_embedded": {
                            "records": [
                                {
                                    "type": "payment",
                                    "amount": str(tx.get('amount', '')) if 'amount' in tx else '',
                                    "asset_type": tx.get('asset_type', '') if 'asset_type' in tx else '',
                                    "asset_code": tx.get('asset_code', '') if 'asset_code' in tx else '',
                                    "from": tx.get('from', '') if 'from' in tx else '',
                                    "to": tx.get('to', '') if 'to' in tx else ''
                                }
                            ]
                        }
                    }
                    normalized.append(tx_data)
                else:
                    if "hash" in tx or "close_time_iso" in tx:
                        normalized.append(tx)
                    else:
                        normalized.append(tx)
            
            return {
                "success": True,
                "transactions": normalized,
                "count": result.get("count", len(normalized)),
                "address": address,
                "network": network,
                "crypto": crypto,
                "message": self.t("backend.get_history_reticulum.storico_da_gateway_gateway_get_name_unkn", arg1=gateway.get('name', 'UNKNOWN'))
            }
        
        return {
            "success": False,
            "transactions": [],
            "count": 0,
            "message": (response or {}).get("error", self.t("backend.common.ret_request_error"))
        }

    # ============================================================
    # UTILITY
    # ============================================================
    
    def _validate_wallet_name(self, name: str) -> bool:
        if not name:
            print_red(self.t("backend.validate_wallet_name.nome_wallet_vuoto"))
            return False
        if not validate_wallet_name(name):
            print_red(self.t("backend.validate_wallet_name.nome_wallet_non_valido_name", name=name))
            print_yellow(self.t("backend.validate_wallet_name.usa_solo_lettere_numeri_underscore_e_tra"))
            return False
        return True
    
    def _get_active_wallet_name(self) -> str:
        return get_active_wallet_name(self.active_wallet_name_file) or ""
    
    def _set_active_wallet_name(self, name: str) -> None:
        if not self._validate_wallet_name(name):
            return
        try:
            Path(self.active_wallet_name_file).parent.mkdir(parents=True, exist_ok=True)
            with open(self.active_wallet_name_file, "w") as f:
                f.write(name)
            print(f"[wallet] wallet attivo: {name}")
        except OSError as exc:
            print_red(f"[wallet] impossibile scrivere il wallet attivo: {exc}")
    
    def _get_wallet_network(self) -> str:
        active = self._get_active_wallet_name()
        if active:
            data = self._read_wallet_file(active)
            if data:
                return data.get("network", "testnet")
        return "testnet"
    
    # ============================================================
    # ENCRYPTION
    # ============================================================
    
    def _encrypt_data(self, data: Dict[str, Any]) -> str:
        from core_wrapper import encrypt_wallet
        if not self._wallet_password:
            raise ValueError("Password required for encryption")
        json_str = json.dumps(data, indent=2, default=str)
        return encrypt_wallet(json_str, self._wallet_password)
    
    def _decrypt_data(self, content: str) -> Optional[Dict[str, Any]]:
        from core_wrapper import decrypt_wallet, is_encrypted_wallet
        if not content:
            return None
        if not self._wallet_password:
            raise ValueError("Password required for decryption")
        if is_encrypted_wallet(content):
            json_str = decrypt_wallet(content, self._wallet_password)
            return json.loads(json_str)
        else:
            return json.loads(content)
    
    def _has_encrypted_files(self) -> bool:
        from core_wrapper import is_encrypted_wallet
        if os.path.exists("xrp_data.json"):
            try:
                with open("xrp_data.json", 'r') as f:
                    if is_encrypted_wallet(f.read().strip()):
                        return True
            except:
                pass
        if os.path.exists("wallet_core.db"):
            try:
                with open("wallet_core.db", 'rb') as f:
                    content = f.read().decode('utf-8', errors='ignore')
                    if content and is_encrypted_wallet(content):
                        return True
            except:
                pass
        if os.path.exists("wallet_cli.db"):
            try:
                with open("wallet_cli.db", 'rb') as f:
                    content = f.read().decode('utf-8', errors='ignore')
                    if content and is_encrypted_wallet(content):
                        return True
            except:
                pass
        if self.wallets_dir.exists():
            for f in self.wallets_dir.glob("*.json"):
                try:
                    with open(f, 'r') as fp:
                        if is_encrypted_wallet(fp.read().strip()):
                            return True
                except:
                    pass
        return False
    
    # ============================================================
    # SAVE / LOAD WALLET
    # ============================================================
    
    def _save_wallet_as(self, name: str) -> bool:
        if not self.wallet or not self.wallet._xrp_manager:
            print_red("[wallet] salvataggio impossibile: manager non inizializzato")
            return False
        if not self._validate_wallet_name(name):
            return False

        manager = self.wallet._xrp_manager
        has_seed = bool(
            getattr(manager, "base_private", None)
            or getattr(manager, "base_seed_xrp", None)
            or getattr(manager, "base_seed_stellar", None)
        )
        if not manager.is_loaded() and not has_seed:
            print_red("[wallet] salvataggio impossibile: nessun seed nel manager")
            return False
        
        dest = self.wallets_dir / f"{name}.json"
        try:
            dest.resolve().relative_to(self.wallets_dir.resolve())
        except ValueError:
            print_red(self.t("backend.save_wallet_as.invalid_path_dest", dest=dest))
            return False
        
        correct_address = manager._correct_address
        if not correct_address:
            try:
                correct_address = manager.get_address("default", 0)
            except:
                correct_address = None
        
        data = {
            "name": name,
            "updated_at": datetime.now().isoformat(),
            "seed_type": manager.seed_type,
            "seed_phrase": manager.seed_phrase,
            "seed_numbers": manager.seed_numbers,
            "passphrase": manager.passphrase,
            "base_private": manager.base_private.hex() if manager.base_private else None,
            "base_seed_xrp": manager.base_seed_xrp,
            "base_seed_stellar": manager.base_seed_stellar,
            "current_address": correct_address,
            "network": manager.network,
            "crypto_type": manager.crypto_type,
            "created_at": datetime.now().isoformat(),
            "derived_wallets": [info.to_dict() for info in manager._derived_wallets.values()]
        }
        
        try:
            from core_wrapper import encrypt_wallet
            json_str = json.dumps(data, indent=2, default=str)
            encrypted = encrypt_wallet(json_str, self._wallet_password)
            with open(dest, 'w') as f:
                f.write(encrypted)
            print_green(f"[wallet] salvato '{name}' -> {dest.name}")
            return True
        except Exception as e:
            print_red(self.t("backend.save_wallet_as.encryption_error_e", e=e))
            return False
    
    def _switch_wallet(self, name: str) -> bool:
        if not self._validate_wallet_name(name):
            return False
        
        source = self.wallets_dir / f"{name}.json"
        try:
            source.resolve().relative_to(self.wallets_dir.resolve())
        except ValueError:
            print_red(self.t("backend.switch_wallet.invalid_path_source", source=source))
            return False
        
        if not source.exists():
            return False
        
        try:
            from core_wrapper import encrypt_wallet, decrypt_wallet, is_encrypted_wallet
            
            with open(source, 'r') as f:
                content = f.read().strip()
            
            if is_encrypted_wallet(content):
                if not self._wallet_password:
                    print_red(self.t("backend.switch_wallet.wallet_encrypted_but_no_password"))
                    return False
                json_str = decrypt_wallet(content, self._wallet_password)
                wallet_data = json.loads(json_str)
            else:
                with open(source, 'r') as f:
                    data = json.load(f)
                encrypted = encrypt_wallet(json.dumps(data, indent=2, default=str), self._wallet_password)
                with open(source, 'w') as f:
                    f.write(encrypted)
                wallet_data = data
            
            manager = self.wallet._xrp_manager
            
            saved_network = wallet_data.get("network", "testnet")
            saved_crypto = wallet_data.get("crypto_type", "XRP")
            
            manager.seed_type = wallet_data.get("seed_type")
            manager.seed_phrase = wallet_data.get("seed_phrase")
            manager.seed_numbers = wallet_data.get("seed_numbers")
            manager.passphrase = wallet_data.get("passphrase", "")
            manager.base_seed_xrp = wallet_data.get("base_seed_xrp")
            manager.base_seed_stellar = wallet_data.get("base_seed_stellar")
            manager._correct_address = wallet_data.get("current_address")
            manager.crypto_type = saved_crypto
            manager.network = saved_network
            
            base_private_hex = wallet_data.get("base_private")
            if base_private_hex:
                manager.base_private = bytes.fromhex(base_private_hex)
            
            manager._derived_wallets = {}
            for w_data in wallet_data.get("derived_wallets", []):
                try:
                    info = WalletInfo.from_dict(w_data)
                    manager._derived_wallets[f"{info.keyword}:{info.index}"] = info
                except:
                    pass
            
            if self.wallet and self.wallet._xrp_manager:
                self.wallet._xrp_manager.network = saved_network
                self.wallet._xrp_manager.crypto_type = saved_crypto
                self.wallet._xrp_manager.save()
            
            self._invalidate_cache()
            
            self._set_active_wallet_name(name)
            
            print_green(self.t("backend.switch_wallet.switched_to_wallet_name", name=name))
            print_yellow(self.t("backend.switch_wallet.network_saved_network_upper", arg1=saved_network.upper()))
            print_yellow(self.t("backend.switch_wallet.crypto_saved_crypto", saved_crypto=saved_crypto))
            return True
        except Exception as e:
            print_red(self.t("backend.switch_wallet.error_switching_wallet_e", e=e))
            return False
    
    def _invalidate_cache(self):
        self._cached_wallet_list = None
        self._cached_wallet_list_time = 0

    def _read_wallet_file(self, name: str) -> Optional[Dict[str, Any]]:
        """Legge e decifra ``wallets/<name>.json``."""
        path = self.wallets_dir / f"{name}.json"
        if not path.exists():
            return None
        try:
            return self._decrypt_data(path.read_text().strip())
        except Exception as exc:
            print_yellow(f"[wallet] impossibile leggere {path.name}: {exc}")
            return None

    def _migrate_legacy_wallet_file(self) -> None:
        """Trasforma il vecchio file singolo ``xrp_data.json`` in un wallet per nome."""
        if not self._wallet_password:
            return
        if any(self.wallets_dir.glob("*.json")):
            return
        source = persistent_file("xrp_data.json", migrate=False)
        if not source.exists():
            return
        data = self._decrypt_data(source.read_text().strip())
        if not isinstance(data, dict):
            return
        name = self._get_active_wallet_name() or str(data.get("name") or "")
        if not self._validate_wallet_name(name):
            crypto = str(data.get("crypto_type", "XRP")).lower()
            name = f"wallet_{crypto}"
            if not self._validate_wallet_name(name):
                name = "default"
        data.setdefault("name", name)
        data.setdefault("updated_at", datetime.now().isoformat())
        dest = self.wallets_dir / f"{name}.json"
        dest.write_text(self._encrypt_data(data))
        self._set_active_wallet_name(name)
        self._invalidate_cache()
        print_green(f"[wallet] migrato wallet esistente -> {dest.name}")
    
    def _ensure_correct_network(self):
        if not self.wallet or not self.wallet._xrp_manager:
            return
        manager = self.wallet._xrp_manager
        active = self._get_active_wallet_name()
        if active:
            data = self._read_wallet_file(active)
            if data:
                saved_network = data.get("network", "testnet")
                saved_crypto = data.get("crypto_type", "XRP")
                if saved_network != manager.network:
                    manager.set_network(saved_network)
                    print_yellow(self.t("backend.ensure_correct_network.rete_impostata_a_saved_network_upper", arg1=saved_network.upper()))
                if saved_crypto != manager.crypto_type:
                    manager.set_crypto(saved_crypto)
                    print_yellow(self.t("backend.ensure_correct_network.crypto_impostata_a_saved_crypto", saved_crypto=saved_crypto))
    
    # ============================================================
    # GET WALLET LIST - CON CACHE
    # ============================================================
    
    def _get_wallet_list(self) -> List[Dict]:
        if self._cached_wallet_list is not None:
            return self._cached_wallet_list
        
        wallets = []
        files = sorted(self.wallets_dir.glob("*.json"))
        print(f"[wallet] scansione {self.wallets_dir} ({len(files)} file)")
        for file in files:
            try:
                with open(file) as f:
                    content = f.read().strip()
                data = self._decrypt_data(content)
                if data is None:
                    continue
                address = data.get("current_address", "unknown")
                if address == "unknown":
                    derived = data.get("derived_wallets", [])
                    if derived:
                        address = derived[0].get("address", "unknown")
                wallets.append({
                    "name": file.stem,
                    "address": address,
                    "address_short": address[:8] + "..." if address != "unknown" else "❌",
                    "crypto": data.get("crypto_type", "XRP"),
                    "network": data.get("network", "testnet"),
                    "is_active": file.stem == self._get_active_wallet_name(),
                    "updated_at": data.get("updated_at", ""),
                })
            except Exception as e:
                pass
        
        wallets.sort(key=lambda w: w.get("updated_at", ""), reverse=True)
        print(f"[wallet] trovati {len(wallets)} wallet")
        self._cached_wallet_list = wallets
        return wallets
    
    # ============================================================
    # INIT - COMPLETO
    # ============================================================
    
    def init(self, network: str = None):
        active = self._get_active_wallet_name()
        
        final_network = "testnet"
        final_crypto = "XRP"
        
        if active:
            if not self._validate_wallet_name(active):
                print_red(self.t("backend.init.nome_wallet_attivo_non_valido_active", active=active))
                active = None
        
        if active:
            wallet_file = self.wallets_dir / f"{active}.json"
            try:
                wallet_file.resolve().relative_to(self.wallets_dir.resolve())
            except ValueError:
                print_red(self.t("backend.init.percorso_non_valido_wallet_file", wallet_file=wallet_file))
                active = None
            
            if active and wallet_file.exists():
                try:
                    with open(wallet_file) as f:
                        content = f.read().strip()
                    
                    data = self._decrypt_data(content)
                    if data:
                        final_network = data.get("network", "testnet")
                        final_crypto = data.get("crypto_type", "XRP")
                    else:
                        print_yellow(self.t("backend.init.impossibile_decifrare_active_uso_valori_", active=active))
                        final_network = "testnet"
                        final_crypto = "XRP"
                except Exception as e:
                    print_yellow(self.t("backend.init.errore_lettura_wallet_e", e=e))
                    final_network = "testnet"
                    final_crypto = "XRP"
            else:
                final_network = "testnet"
                final_crypto = "XRP"
        else:
            final_network = network if network else "testnet"
            final_crypto = "XRP"
        
        self.wallet = create_wallet(
            self.data_file,
            crypto=final_crypto,
            network=final_network,
            password=self._wallet_password
        )
        
        if active and self.wallet and self.wallet._xrp_manager:
            manager = self.wallet._xrp_manager
            wallet_file = self.wallets_dir / f"{active}.json"
            if wallet_file.exists():
                try:
                    with open(wallet_file) as f:
                        content = f.read().strip()
                    data = self._decrypt_data(content)
                    if data:
                        manager.seed_type = data.get("seed_type")
                        manager.seed_phrase = data.get("seed_phrase")
                        manager.seed_numbers = data.get("seed_numbers")
                        manager.passphrase = data.get("passphrase", "")
                        manager.base_seed_xrp = data.get("base_seed_xrp")
                        manager.base_seed_stellar = data.get("base_seed_stellar")
                        manager._correct_address = data.get("current_address")
                        manager.crypto_type = data.get("crypto_type", final_crypto)
                        manager.network = data.get("network", final_network)
                        
                        base_private_hex = data.get("base_private")
                        if base_private_hex:
                            manager.base_private = bytes.fromhex(base_private_hex)
                        
                        manager._derived_wallets = {}
                        for w_data in data.get("derived_wallets", []):
                            try:
                                info = WalletInfo.from_dict(w_data)
                                manager._derived_wallets[f"{info.keyword}:{info.index}"] = info
                            except:
                                pass
                        
                        print_green(self.t("backend.init.wallet_active_caricato", active=active))
                    else:
                        print_yellow(self.t("backend.init.wallet_active_non_caricato_decifratura_f", active=active))
                except Exception as e:
                    print_yellow(self.t("backend.init.errore_caricamento_wallet_active_e", active=active, e=e))
        
        if self.wallet and self.wallet._xrp_manager and hasattr(self.wallet._xrp_manager, 'core'):
            self.wallet.core = self.wallet._xrp_manager.core
        
        final_network = self.wallet._xrp_manager.network if self.wallet and self.wallet._xrp_manager else final_network
        final_crypto = self.wallet._xrp_manager.crypto_type if self.wallet and self.wallet._xrp_manager else final_crypto
        
        print_green(self.t("backend.init.wallet_active_or_nuovo_rete_final_networ", arg1=active or 'nuovo', arg2=final_network.upper(), final_crypto=final_crypto))
        return self.wallet
    
    # ============================================================
    # WALLET MANAGEMENT - PUBBLICHE
    # ============================================================
    
    def create_wallet(self, name: str = "default", crypto: str = "XRP", network: str = "testnet", 
                      strength: int = 256, passphrase: str = "") -> Dict[str, Any]:
        if not self.wallet:
            self.init(network)
        if not self._validate_wallet_name(name):
            return {"success": False, "error": self.t("backend.create_wallet.invalid_wallet_name")}
        
        crypto = crypto.upper()
        if crypto not in ["XRP", "XLM"]:
            return {"success": False, "error": self.t("backend.create_wallet.crypto_non_supportata_crypto", crypto=crypto)}
        
        network = network.lower()
        if network not in ["testnet", "mainnet", "devnet"]:
            return {"success": False, "error": self.t("backend.create_wallet.rete_non_supportata_network", network=network)}
        
        manager = self.wallet._xrp_manager
        if network != manager.network:
            manager.set_network(network)
        
        result = self.wallet.create_wallet(name, crypto, strength=strength, passphrase=passphrase)
        
        self.wallet.save()
        if not self._save_wallet_as(name):
            return {
                "success": False,
                "error": "Impossibile salvare il wallet: archiviazione non disponibile",
            }
        self._set_active_wallet_name(name)
        self._invalidate_cache()
        
        return {
            "success": True,
            "identity_id": result.get("identity_id", ""),
            "address": result.get("address", ""),
            "mnemonic": result.get("mnemonic", ""),
            "word_count": result.get("word_count", 0),
            "seed": result.get("seed", ""),
            "message": self.t("backend.create_wallet.wallet_name_created", name=name)
        }
    
    def import_wallet(self, seed_input: str, name: str = "imported", crypto: str = "auto", 
                      network: str = "testnet", passphrase: str = "") -> Dict[str, Any]:
        if not self.wallet:
            self.init(network)
        if not self._validate_wallet_name(name):
            return {"success": False, "error": self.t("backend.create_wallet.invalid_wallet_name")}
        
        network = network.lower()
        if network not in ["testnet", "mainnet", "devnet"]:
            return {"success": False, "error": self.t("backend.create_wallet.rete_non_supportata_network", network=network)}
        
        try:
            manager = self.wallet._xrp_manager
            if network != manager.network:
                manager.set_network(network)
            
            cleaned = seed_input
            cleaned = re.sub(r'[A-Ha-h]:', '', cleaned)
            cleaned = re.sub(r',', ' ', cleaned)
            cleaned = re.sub(r'\s+', ' ', cleaned).strip()
            numbers_parts = cleaned.split()
            
            crypto_param = None
            if crypto and crypto.lower() != "auto":
                crypto_param = crypto.upper()
                if crypto_param not in ["XRP", "XLM"]:
                    return {"success": False, "error": self.t("backend.import_wallet.crypto_non_supportata_crypto_param", crypto_param=crypto_param)}
            
            if len(numbers_parts) == 8 and all(p.isdigit() and len(p) == 6 for p in numbers_parts):
                result = self.wallet.import_wallet(" ".join(numbers_parts), name, crypto_param)
            else:
                result = self.wallet.import_wallet(seed_input, name, crypto_param, passphrase=passphrase)
            
            if manager.base_private is None and result.get("first_private_key"):
                manager.base_private = bytes.fromhex(result["first_private_key"])
                manager._correct_address = result.get("first_address")
                manager.save()
            
            self.wallet.save()
            if not self._save_wallet_as(name):
                return {
                    "success": False,
                    "error": "Impossibile salvare il wallet: archiviazione non disponibile",
                }
            self._set_active_wallet_name(name)
            self._invalidate_cache()
            
            return {
                "success": True,
                "identity_id": result.get("identity_id", ""),
                "address": result.get("address", result.get("first_address", "")),
                "seed_type": result.get("seed_type", ""),
                "message": self.t("backend.import_wallet.wallet_name_imported", name=name)
            }
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    def switch_wallet(self, name: str) -> Dict[str, Any]:
        if self._switch_wallet(name):
            self._invalidate_cache()
            active = self.get_active_wallet()
            return {
                "success": True, 
                "message": self.t("backend.switch_wallet.switched_to_name", name=name),
                "network": active.get("network", "testnet"),
                "crypto": active.get("crypto", "XRP")
            }
        return {"success": False, "message": self.t("backend.switch_wallet.wallet_name_not_found", name=name)}
    
    def get_active_wallet(self) -> Dict[str, Any]:
        name = self._get_active_wallet_name()
        manager = self.wallet._xrp_manager if self.wallet else None
        if manager and manager.is_loaded():
            return {
                "name": name,
                "address": manager.get_address(),
                "crypto": manager.crypto_type,
                "network": manager.network,
                "loaded": True
            }
        return {"name": name, "address": "", "crypto": "XRP", "network": "testnet", "loaded": False}
    
    def list_wallets(self) -> List[Dict[str, Any]]:
        return self._get_wallet_list()
    
    def remove_wallet(self, name: str) -> Dict[str, Any]:
        active = self._get_active_wallet_name()
        if name == active:
            return {"success": False, "message": self.t("backend.remove_wallet.cannot_remove_active_wallet")}
        wallet_file = self.wallets_dir / f"{name}.json"
        if wallet_file.exists():
            wallet_file.unlink()
            self._invalidate_cache()
            return {"success": True, "message": self.t("backend.remove_wallet.wallet_name_removed", name=name)}
        return {"success": False, "message": self.t("backend.switch_wallet.wallet_name_not_found", name=name)}
    
    def get_wallet_info(self) -> Dict[str, Any]:
        """Info wallet (routing via adapter crypto, R7.4)."""
        return self._get_adapter().get_wallet_info()

    def _impl_get_wallet_info(self) -> Dict[str, Any]:
        manager = self.wallet._xrp_manager if self.wallet else None
        if not manager or not manager.is_loaded():
            return {"success": False, "message": self.t("backend.get_wallet_info.no_wallet_loaded")}
        
        address = manager.get_address()
        
        info = manager.get_seed_info()
        return {
            "success": True,
            "crypto": manager.crypto_type,
            "network": manager.network,
            "address": address,
            "seed_type": manager.seed_type,
            "balance": info.get("balance", 0.0),
            "mnemonic": info.get("seed_phrase"),
            "secret_numbers": info.get("formatted"),
            "xrp_seed": info.get("seed_xrp"),
            "stellar_seed": info.get("seed_stellar"),
            "private_key": info.get("private_key"),
            "derived_wallets": [w.to_dict() for w in manager._derived_wallets.values()],
            "message": self.t("backend.get_wallet_info.ok")
        }

    def derive_addresses(self, keyword: str = "default", count: int = 5) -> Dict[str, Any]:
        if not self.wallet or not self.wallet._xrp_manager:
            return {"success": False, "addresses": [], "message": self.t("backend.sign_and_submit_trustline_reticulum.no_wallet")}
        
        manager = self.wallet._xrp_manager
        crypto_type = manager.crypto_type
        
        if crypto_type == "XLM":
            try:
                address = manager.get_address()
                addresses = [{"address": address, "index": 0, "keyword": keyword}]
                return {"success": True, "addresses": addresses, "message": self.t("backend.get_balance.ok")}
            except Exception as e:
                return {"success": False, "addresses": [], "message": str(e)}
        
        try:
            wallet_infos = manager.derive_addresses(keyword, count)
            addresses = []
            for info in wallet_infos:
                addresses.append({
                    "keyword": info.keyword,
                    "index": info.index,
                    "address": info.address,
                    "private_key": info.private_key,
                    "public_key": info.public_key,
                    "seed_xrp": info.seed_xrp
                })
            return {"success": True, "addresses": addresses, "message": self.t("backend.get_balance.ok")}
        except Exception as e:
            return {"success": False, "addresses": [], "message": str(e)}
    
    def get_address(self) -> Dict[str, Any]:
        """Indirizzo wallet (routing via adapter crypto, R7.4)."""
        return self._get_adapter().get_address()

    def _impl_get_address(self) -> Dict[str, Any]:
        address = self.wallet.get_address() if self.wallet else None
        if address:
            return {"success": True, "address": address, "message": self.t("backend.get_balance.ok")}
        return {"success": False, "address": "", "message": self.t("backend.get_address.no_address")}
    
    def export_wallet(self, include_private: bool = False) -> Dict[str, Any]:
        if not self.wallet or not self.wallet._xrp_manager:
            return {"success": False, "data": {}, "message": self.t("backend.sign_and_submit_trustline_reticulum.no_wallet")}
        data = self.wallet._xrp_manager.export_wallet("dict", include_private)
        return {"success": True, "data": data, "message": self.t("backend.get_balance.ok")}

    # ============================================================
    # TRANSACTIONS - USA I COMANDI XLM
    # ============================================================

    def _run_xlm_command(self, command_func, args=None):
        """Esegue un comando XLM e cattura l'output"""
        if not XLM_AVAILABLE:
            return False, "Comando XLM non disponibile", ""
        
        manager = self.wallet._xrp_manager
        
        class CliWrapper:
            def __init__(self, manager_instance, backend_instance):
                self.wallet = type('obj', (object,), {'_xrp_manager': manager_instance})()
                self.manager = manager_instance
                self.backend = backend_instance
            
            def _get_active_wallet_name(self):
                if hasattr(self.backend, '_get_active_wallet_name'):
                    return self.backend._get_active_wallet_name()
                return "default"
        
        wrapper = CliWrapper(manager, self)
        
        old_stdout = sys.stdout
        sys.stdout = io.StringIO()
        try:
            if args:
                command_func(wrapper, args)
            else:
                command_func(wrapper)
            output = sys.stdout.getvalue()
            
            success = "✅" in output and "❌" not in output
            
            tx_hash = ""
            if success:
                import re
                match = re.search(r'Hash:\s*([a-fA-F0-9]+)', output)
                if match:
                    tx_hash = match.group(1)
                else:
                    match = re.search(r'hash["\']?\s*[:=]\s*["\']?([a-fA-F0-9]+)', output, re.IGNORECASE)
                    if match:
                        tx_hash = match.group(1)
            
            return success, output, tx_hash
        except Exception as e:
            return False, str(e), ""
        finally:
            sys.stdout = old_stdout

    def _send_payment_reticulum(self, to_address: str, amount: float, memo: str = "", destination_tag: int = None) -> Dict[str, Any]:
        """Invia pagamento via Reticulum attraverso un gateway remoto"""
        if not self.reticulum or not self.metrics:
            return {"success": False, "tx_hash": "", "message": self.t("backend.get_balance_reticulum.reticulum_non_disponibile")}

        gateway = self._select_best_gateway()
        if not gateway:
            return {"success": False, "tx_hash": "", "message": self.t("backend.sign_and_submit_trustline_reticulum.nessun_gateway_disponibile")}

        address = self.wallet.get_address()
        crypto = self.wallet.get_crypto_type()
        network = self.wallet._xrp_manager.network

        if crypto == "XRP":
            tx_data, err = self._build_xrp_payment_tx_data(address, to_address, amount, memo, destination_tag, network)
        elif crypto == "XLM":
            tx_data, err = self._build_xlm_payment_tx_data(address, to_address, amount, memo, network)
        else:
            return {"success": False, "tx_hash": "", "message": self.t("backend.create_wallet.crypto_non_supportata_crypto", crypto=crypto)}

        if tx_data is None:
            return {"success": False, "tx_hash": "", "message": err or ""}

        request = {
            "type": "ledger_relay",
            "version": "1.0",
            "operation": "submit_transaction",
            "payload": tx_data,
            "timestamp": int(time.time()),
            "client_gateway_id": self.reticulum.gateway_address
        }

        print_blue(self.t("backend.send_payment_reticulum.invio_transazione_via_reticulum_a_gatewa", arg1=gateway.get('name', 'UNKNOWN')))
        response = self._send_reticulum_request(gateway['gateway_id'], request, timeout=120)

        if response and response.get("success"):
            result = response.get("result", {})
            code = str(result.get("result_code", "") or "")
            if code and not code.startswith("tes"):
                return {
                    "success": False,
                    "tx_hash": result.get("hash", ""),
                    "message": f"{self.t('backend.common.error')}: {code}"
                }
            return {
                "success": True,
                "tx_hash": result.get("hash", "unknown"),
                "message": self.t("backend.send_payment_reticulum.transazione_inviata_via_gateway_gateway_", arg1=gateway.get('name', 'UNKNOWN'))
            }

        return {
            "success": False,
            "tx_hash": "",
            "message": response.get("error", self.t("backend.common.send_error_reticulum")) if response else self.t("backend.common.no_response")
        }

    def _build_xrp_payment_tx_data(self, address: str, to_address: str, amount: float, memo: str, destination_tag, network: str):
        """Costruisce il tx_blob firmato per un pagamento XRP. Ritorna (tx_data|None, errore|None)."""
        from xrpl.models.transactions import Payment, Memo
        from crypto_signing import autofill, sign
        from xrpl.clients import JsonRpcClient

        try:
            amount_drops = str(int(amount * DROPS_PER_XRP))
            # I modelli xrpl sono dataclass frozen: i campi vanno passati al costruttore
            payment_params = {
                "account": address,
                "destination": to_address,
                "amount": amount_drops,
            }
            if destination_tag is not None:
                payment_params["destination_tag"] = int(destination_tag)
            if memo:
                memo_hex = memo.encode('utf-8').hex()
                if len(memo_hex) % 2 != 0:
                    memo_hex = '0' + memo_hex
                payment_params["memos"] = [Memo(memo_data=memo_hex)]

            payment = Payment(**payment_params)

            urls = {"mainnet": XRP_NODE_URLS["mainnet"], "testnet": XRP_NODE_URLS["testnet"], "devnet": XRP_NODE_URLS["devnet"]}
            client = JsonRpcClient(urls.get(network, urls["testnet"]))
            wallet = self.wallet._xrp_manager.get_wallet()
            filled = autofill(payment, client)
            # --- tetto anti-spike sulla fee (default: 4x base fee, minimo 100 drops) ---
            try:
                cur_fee = int(getattr(filled, "fee", "0") or "0")
            except Exception:
                cur_fee = 0
            base_drops = 10
            try:
                from xrpl.models.requests import Fee as _FeeReq
                _fr = client.request(_FeeReq())
                base_drops = int((_fr.result.get("drops", {}) or {}).get("base_fee") or 10)
            except Exception:
                base_drops = 10
            cap_drops = max(base_drops * 4, 100)
            if cur_fee > cap_drops:
                print(f"[fee] cap {cur_fee} -> {cap_drops} drops (base {base_drops})")
                try:
                    filled = filled.model_copy(update={"fee": str(cap_drops)})
                except Exception:
                    pass
            signed_tx = sign(filled, wallet)
            tx_blob = signed_tx.blob()
            if not tx_blob:
                return None, self.t("backend.sign_and_submit_trustline_reticulum.errore_tx_blob_vuoto")
            return {"tx_blob": tx_blob, "network": network}, None
        except Exception as e:
            return None, f"Errore costruzione transazione: {e}"

    def _build_xlm_payment_tx_data(self, address: str, to_address: str, amount: float, memo: str, network: str):
        """Costruisce il tx XDR firmato per un pagamento XLM. Ritorna (tx_data|None, errore|None)."""
        try:
            from stellar_sdk import Server, TransactionBuilder, Network as StellarNetwork
            from stellar_sdk.keypair import Keypair

            horizon_url = STELLAR_NODE_URLS["mainnet"] if network == "mainnet" else STELLAR_NODE_URLS["testnet"]
            server = Server(horizon_url)
            manager = self.wallet._xrp_manager
            seed = manager.base_seed_stellar
            if not seed:
                return None, self.t("backend.send_payment_reticulum.nessuna_seed_stellar_disponibile")

            keypair = Keypair.from_secret(seed)
            account = server.accounts().account_id(address).call()
            stellar_network = StellarNetwork.PUBLIC_NETWORK if network == "mainnet" else StellarNetwork.TESTNET_NETWORK
            builder = TransactionBuilder(source_account=account, network_passphrase=stellar_network, base_fee=STELLAR_BASE_FEE)
            builder.append_payment_op(destination=to_address, amount=str(amount), asset_code="XLM", asset_issuer=None)
            if memo:
                builder.add_text_memo(memo)
            transaction = builder.set_timeout(60).build()
            from crypto_signing import sign_xlm_transaction
            sign_xlm_transaction(transaction, keypair)
            return {"tx_xdr": transaction.to_xdr(), "network": network, "crypto": "XLM"}, None
        except Exception as e:
            return None, self.t("backend.send_payment_reticulum.errore_costruzione_xlm_e", e=e)

    def get_fee_estimate(self) -> Dict[str, Any]:
        """Stima la fee di rete corrente per il wallet attivo (XRP/XLM), senza firmare.

        XRP: RPC ``fee`` → drops.open_ledger_fee/base_fee.
        XLM: Horizon ``/fee_stats`` → fee_charged (stroop).
        """
        if not self.wallet:
            return {"success": False, "message": self.t("backend.common.error")}
        try:
            crypto = self.wallet.get_crypto_type()
            network = self.wallet._xrp_manager.network
        except Exception as exc:
            return {"success": False, "message": str(exc)}
        try:
            if crypto == "XRP":
                from xrpl.clients import JsonRpcClient
                from xrpl.models.requests import Fee as _FeeReq
                client = JsonRpcClient(XRP_NODE_URLS.get(network, XRP_NODE_URLS["testnet"]))
                resp = client.request(_FeeReq())
                drops = resp.result.get("drops", {}) or {}
                fee_drops = int(drops.get("open_ledger_fee") or drops.get("base_fee") or 10)
                return {
                    "success": True, "crypto": "XRP", "network": network,
                    "fee": fee_drops / DROPS_PER_XRP, "fee_unit": "XRP",
                    "fee_drops": fee_drops,
                    "base_fee": drops.get("base_fee"),
                    "open_ledger_fee": drops.get("open_ledger_fee"),
                }
            if crypto == "XLM":
                import requests
                horizon = STELLAR_NODE_URLS["mainnet"] if network == "mainnet" else STELLAR_NODE_URLS["testnet"]
                r = requests.get(horizon.rstrip("/") + "/fee_stats", timeout=10)
                data = r.json() if r.ok else {}
                charged = data.get("fee_charged", {}) or {}
                stroops = int(charged.get("mode") or charged.get("min") or 100)
                return {
                    "success": True, "crypto": "XLM", "network": network,
                    "fee": stroops / 10_000_000, "fee_unit": "XLM",
                    "fee_stroops": stroops,
                }
            return {"success": False, "message": f"crypto non supportata: {crypto}"}
        except Exception as exc:
            return {"success": False, "message": str(exc)}

    def send_payment(self, *args, **kwargs):
        """Routing via adapter crypto (R7.4)."""
        return self._get_adapter().send_payment(*args, **kwargs)

    def _impl_send_payment(self, to_address: str, amount: float, memo: str = "", 
                     encrypt_memo: bool = True, destination_tag: int = None) -> Dict[str, Any]:
        """Invia pagamento - XRP usa manager diretto, XLM usa comando xlm_commands"""
        if not self.wallet or not self.wallet._xrp_manager:
            return {"success": False, "tx_hash": "", "message": self.t("backend.sign_and_submit_trustline_reticulum.no_wallet")}
        
        manager = self.wallet._xrp_manager
        crypto = manager.crypto_type
        
        memo_to_send = memo
        if memo_to_send and len(memo_to_send) > 1024:
            return {"success": False, "tx_hash": "", "message": self.t("backend.send_payment.memo_too_long_max_1024_chars")}
        
        if not self.use_internet:
            print_blue(self.t("backend.send_payment.internet_off_invio_via_reticulum"))
            return self._send_payment_reticulum(to_address, amount, memo_to_send, destination_tag)
        
        if crypto == "XLM":
            args = [to_address, str(amount)]
            if memo_to_send:
                args.append(memo_to_send)
            success, output, tx_hash = self._run_xlm_command(send_xlm, args)
            
            if success:
                return {"success": True, "tx_hash": tx_hash, "message": self.t("backend.send_payment.xlm_sent")}
            else:
                error_msg = output.strip()
                if "op_no_destination" in error_msg:
                    error_msg = "Indirizzo destinazione non valido. Verifica che l'indirizzo XLM sia corretto."
                elif "insufficient" in error_msg.lower():
                    error_msg = "Saldo insufficiente. Verifica il tuo saldo XLM."
                elif "Timeout" in error_msg:
                    error_msg = "Timeout nella connessione a Horizon. Riprova."
                return {"success": False, "tx_hash": "", "message": error_msg}
        
        else:
            return self._send_xrp(to_address, amount, memo_to_send, destination_tag)

    def _send_xrp(self, to_address: str, amount: float, memo: str, destination_tag: int = None) -> Dict[str, Any]:
        """Invia pagamento XRP - DIRETTO"""
        from xrpl.account import get_balance
        from xrpl.models.transactions import Payment
        from crypto_signing import autofill, sign, submit_and_wait
        from xrpl.clients import JsonRpcClient
        from xrpl.models.transactions import Memo
        from xrpl.wallet import Wallet as XRPWallet
        from xrpl.constants import CryptoAlgorithm

        manager = self.wallet._xrp_manager
        seed_type = manager.seed_type

        try:
            if seed_type in ["bip39", "private_key"]:
                private_key_hex = manager.base_private.hex() if manager.base_private else None
                if not private_key_hex:
                    return {"success": False, "tx_hash": "", "message": self.t("backend.send_xrp.nessuna_private_key_disponibile")}

                public_key_hex, address = manager._private_key_to_keypair_standard(private_key_hex)
                wallet = XRPWallet(
                    public_key=public_key_hex,
                    private_key=private_key_hex,
                    algorithm=CryptoAlgorithm.SECP256K1
                )
            else:
                wallet = manager.get_wallet()

            urls = {
                "mainnet": XRP_NODE_URLS["mainnet"],
                "testnet": XRP_NODE_URLS["testnet"],
                "devnet": XRP_NODE_URLS["devnet"]
            }
            client = JsonRpcClient(urls.get(manager.network, urls["testnet"]))
            source_address = wallet.classic_address

            balance_drops = get_balance(source_address, client)
            balance_xrp = int(balance_drops) / DROPS_PER_XRP if isinstance(balance_drops, str) else balance_drops / DROPS_PER_XRP

            if balance_xrp < amount:
                return {"success": False, "tx_hash": "", "message": self.t("backend.send_xrp.saldo_insufficiente_balance_xrp_6f_xrp", balance_xrp=balance_xrp)}

            amount_drops = str(int(amount * DROPS_PER_XRP))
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
                return {"success": True, "tx_hash": tx_hash, "message": self.t("backend.send_xrp.pagamento_inviato_con_successo")}
            else:
                return {"success": False, "tx_hash": tx_hash, "message": self.t("backend.send_xrp.transazione_fallita_result_code", result_code=result_code)}

        except Exception as e:
            return {"success": False, "tx_hash": "", "message": str(e)}

    # ============================================================
    # GET HISTORY - UNICO METODO CORRETTO!
    # ============================================================
    
    def _extract_contacts_from_result(self, result: Dict[str, Any]):
        """Estrae contatti dalle transazioni e aggiorna la rubrica"""
        if not self.address_book:
            return
        
        transactions = result.get("transactions", [])
        crypto = result.get("crypto", "XRP")
        
        for tx in transactions:
            try:
                if crypto == "XLM":
                    ops = tx.get('_embedded', {}).get('records', [])
                    for op in ops:
                        op_type = op.get('type', '')
                        if op_type == 'payment':
                            from_addr = op.get('from')
                            to_addr = op.get('to')
                            if from_addr:
                                self.address_book.update_from_transaction(from_addr, "XLM")
                            if to_addr:
                                self.address_book.update_from_transaction(to_addr, "XLM")
                        elif op_type == 'create_account':
                            account = op.get('account')
                            if account:
                                self.address_book.update_from_transaction(account, "XLM")
                else:
                    tx_json = tx.get('tx_json', {})
                    if tx_json:
                        sender = tx_json.get('Account')
                        destination = tx_json.get('Destination')
                        if sender:
                            self.address_book.update_from_transaction(sender, "XRP")
                        if destination:
                            self.address_book.update_from_transaction(destination, "XRP")
            except Exception as e:
                print(self.t("backend.extract_contacts_from_result.errore_estrazione_contatto_e", e=e))
        
        if self.address_book._modified:
            self.address_book.save()
    
    def get_history(self, limit: int = 10) -> Dict[str, Any]:
        """Storico (routing via adapter crypto, R7.4)."""
        return self._get_adapter().get_history(limit)

    def _impl_get_history(self, limit: int = 10) -> Dict[str, Any]:
        """Ottiene lo storico transazioni e aggiorna la rubrica"""
        if not self.wallet or not self.wallet._xrp_manager:
            return {"success": False, "transactions": [], "count": 0, "message": self.t("backend.sign_and_submit_trustline_reticulum.no_wallet")}
        
        self._ensure_correct_network()
        manager = self.wallet._xrp_manager
        
        if not self.use_internet:
            result = self._get_history_reticulum(limit)
            self._extract_contacts_from_result(result)
            return result
        
        crypto = manager.crypto_type
        
        if crypto == "XLM":
            try:
                import requests
                address = manager.get_address()
                horizon_url = STELLAR_NODE_URLS["mainnet"] if manager.network == "mainnet" else STELLAR_NODE_URLS["testnet"]
                
                url = f"{horizon_url}/accounts/{address}/transactions?limit={limit}&order=desc"
                response = requests.get(url, timeout=30)
                
                if response.status_code != 200:
                    return {"success": False, "transactions": [], "count": 0, "message": self.t("backend.get_history.horizon_error_response_status_code", arg1=response.status_code)}
                
                data = response.json()
                transactions = data.get('_embedded', {}).get('records', [])
                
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
                except Exception:
                    ops_by_txn = {}

                for tx in transactions:
                    tx_hash = tx.get('hash')
                    if not tx_hash:
                        tx['_embedded'] = {'records': []}
                        continue
                    ops = ops_by_txn.get(tx_hash)
                    if ops is None:
                        # Fallback (raro): operazione non inclusa nel batch
                        try:
                            ops_resp = requests.get(f"{horizon_url}/transactions/{tx_hash}/operations", timeout=5)
                            ops = ops_resp.json().get('_embedded', {}).get('records', []) if ops_resp.status_code == 200 else []
                        except Exception:
                            ops = []
                    tx['_embedded'] = {'records': ops}

                result = {
                    "success": True,
                    "transactions": transactions,
                    "count": len(transactions),
                    "address": address,
                    "network": manager.network,
                    "crypto": "XLM",
                    "message": self.t("backend.get_wallet_info.ok")
                }
                
                self._extract_contacts_from_result(result)
                return result
            except Exception as e:
                return {"success": False, "transactions": [], "count": 0, "message": str(e)}
        
        else:
            try:
                from xrpl.models.requests import AccountTx
                from xrpl.models.response import ResponseStatus
                from xrpl.clients import JsonRpcClient
                
                address = manager.get_address()
                urls = {
                    "mainnet": XRP_NODE_URLS["mainnet"],
                    "testnet": XRP_NODE_URLS["testnet"],
                    "devnet": XRP_NODE_URLS["devnet"]
                }
                client = JsonRpcClient(urls.get(manager.network, urls["testnet"]))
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
                
                result = {
                    "success": True,
                    "transactions": transactions,
                    "count": len(transactions),
                    "address": address,
                    "network": manager.network,
                    "crypto": "XRP",
                    "message": self.t("backend.get_wallet_info.ok")
                }
                
                self._extract_contacts_from_result(result)
                return result
            except Exception as e:
                return {"success": False, "transactions": [], "count": 0, "message": str(e)}

    def fund_testnet(self) -> Dict[str, Any]:
        """Fund testnet (routing via adapter crypto, R7.4)."""
        return self._get_adapter().fund_testnet()

    def _impl_fund_testnet(self) -> Dict[str, Any]:
        """Fund testnet - XLM usa comando faucet_xlm, XRP no faucet"""
        if not self.wallet or not self.wallet._xrp_manager:
            return {"success": False, "message": self.t("backend.sign_and_submit_trustline_reticulum.no_wallet")}
        
        manager = self.wallet._xrp_manager
        
        if manager.crypto_type == "XLM":
            success, output, _ = self._run_xlm_command(faucet_xlm)
            if success:
                return {"success": True, "message": self.t("backend.fund_testnet.xlm_testnet_funded")}
            else:
                error_msg = output.strip()
                if "friendbot" in error_msg or "Friendbot" in error_msg:
                    error_msg = "Errore Friendbot. Riprova più tardi."
                return {"success": False, "message": error_msg}
        
        else:
            address = manager.get_address()
            return {
                "success": False, 
                "message": self.t("backend.fund_testnet.xrp_faucet_non_disponibile_automaticamen", address=address)
            }

    # ============================================================
    # TRUSTLINE
    # ============================================================
    
    def get_trustlines(self, refresh: bool = True) -> Dict[str, Any]:
        """Trustline (routing via adapter crypto, R7.4)."""
        return self._get_adapter().get_trustlines(refresh)

    def _impl_get_trustlines(self, refresh: bool = True) -> Dict[str, Any]:
        if not self.wallet or not self.wallet._xrp_manager:
            return {"success": False, "trustlines": [], "count": 0, "message": self.t("backend.sign_and_submit_trustline_reticulum.no_wallet")}
        
        if not self.use_internet:
            result = self._get_trustlines_reticulum()
        else:
            manager = self.wallet._xrp_manager
            trustlines = manager.get_trustlines(refresh)
            result = {"success": True, "trustlines": trustlines, "count": len(trustlines), "message": self.t("backend.get_balance.ok")}
        
        if result.get("success"):
            for tl in result.get("trustlines", []):
                if "rippling_status" not in tl:
                    no_ripple = tl.get("no_ripple", False)
                    tl["rippling_status"] = "🔒 Bloccato" if no_ripple else "🔓 Attivo"
        
        return result
    
    def create_trustline(self, *args, **kwargs):
        """Routing via adapter crypto (R7.4)."""
        return self._get_adapter().create_trustline(*args, **kwargs)

    def _impl_create_trustline(self, asset: str, issuer: str, limit: float = 0) -> Dict[str, Any]:
        if not self.wallet or not self.wallet._xrp_manager:
            return {"success": False, "message": self.t("backend.sign_and_submit_trustline_reticulum.no_wallet")}
        
        if not self.use_internet:
            return self._sign_and_submit_trustline_reticulum(asset, issuer, 0x00020000, str(limit))
        
        manager = self.wallet._xrp_manager
        result = manager.set_trustline(asset, issuer, limit)
        return {"success": result.get("success", False), "message": result.get("error", self.t("backend.common.ok"))}
    
    def remove_trustline(self, *args, **kwargs):
        """Routing via adapter crypto (R7.4)."""
        return self._get_adapter().remove_trustline(*args, **kwargs)

    def _impl_remove_trustline(self, asset: str, issuer: str) -> Dict[str, Any]:
        if not self.wallet or not self.wallet._xrp_manager:
            return {"success": False, "message": self.t("backend.sign_and_submit_trustline_reticulum.no_wallet")}
        
        if not self.use_internet:
            return self._sign_and_submit_trustline_reticulum(asset, issuer, 0x00020000, "0")
        
        manager = self.wallet._xrp_manager
        result = manager.set_trustline(asset, issuer, 0)
        return {"success": result.get("success", False), "message": result.get("error", self.t("backend.common.ok"))}
    
    def _get_trustlines_reticulum(self) -> Dict[str, Any]:
        """Ottiene trustlines via Reticulum da un gateway remoto"""
        if not self.reticulum or not self.metrics:
            return {"success": False, "trustlines": [], "count": 0, "message": self.t("backend.get_balance_reticulum.reticulum_non_disponibile")}
        
        gateway = self._select_best_gateway()
        if not gateway:
            return {"success": False, "trustlines": [], "count": 0, "message": self.t("backend.sign_and_submit_trustline_reticulum.nessun_gateway_disponibile")}
        
        address = self.wallet.get_address()
        crypto = self.wallet.get_crypto_type()
        network = self.wallet._xrp_manager.network
        
        request = {
            "type": "ledger_relay",
            "version": "1.0",
            "operation": "get_trustlines",
            "payload": {
                "address": address,
                "crypto": crypto,
                "network": network
            },
            "timestamp": int(time.time()),
            "client_gateway_id": self.reticulum.gateway_address
        }
        
        print_blue(self.t("backend.get_trustlines_reticulum.richiesta_trustlines_via_reticulum_a_gat", arg1=gateway.get('name', 'UNKNOWN')))
        
        response = self._send_reticulum_request(gateway['gateway_id'], request)
        
        if response and response.get("success"):
            result = response.get("result", {})
            trustlines = result.get("trustlines", [])
            
            normalized = []
            for tl in trustlines:
                try:
                    currency_raw = tl.get("currency", tl.get("asset_code", ""))
                    currency = decode_currency_hex(currency_raw)
                    issuer = tl.get("issuer", tl.get("account", tl.get("asset_issuer", "")))
                    
                    balance_raw = tl.get("balance", 0)
                    if balance_raw is None or balance_raw == "":
                        balance_float = 0.0
                    else:
                        balance_float = float(balance_raw)
                    
                    limit_raw = tl.get("limit", 0)
                    if limit_raw is None or limit_raw == "":
                        limit_float = 0.0
                    else:
                        limit_float = float(limit_raw)
                    
                    limit_peer_raw = tl.get("limit_peer", 0)
                    if limit_peer_raw is None or limit_peer_raw == "":
                        limit_peer_float = 0.0
                    else:
                        limit_peer_float = float(limit_peer_raw)
                    
                    is_active = tl.get("is_active", False)
                    if not is_active:
                        is_active = (balance_float > 0) or (tl.get("authorized", False) and tl.get("peer_authorized", False))
                    
                    normalized.append({
                        "currency": currency,
                        "issuer": issuer,
                        "balance": balance_float,
                        "limit": limit_float,
                        "limit_peer": limit_peer_float,
                        "authorized": tl.get("authorized", False),
                        "peer_authorized": tl.get("peer_authorized", False),
                        "no_ripple": tl.get("no_ripple", False),
                        "freeze": tl.get("freeze", False),
                        "is_active": is_active,
                        "network": tl.get("network", "XRPL"),
                        "address": tl.get("address", address),
                    })
                except Exception as e:
                    print_yellow(self.t("backend.get_trustlines_reticulum.errore_normalizzazione_trustline_e", e=e))
                    normalized.append(tl)
            
            return {
                "success": True,
                "trustlines": normalized,
                "count": result.get("count", len(normalized)),
                "message": self.t("backend.get_trustlines_reticulum.trustlines_da_gateway_gateway_get_name_u", arg1=gateway.get('name', 'UNKNOWN'))
            }
        
        return {
            "success": False,
            "trustlines": [],
            "count": 0,
            "message": (response or {}).get("error", self.t("backend.common.ret_request_error"))
        }
    
    def get_trustline_info(self, asset: str, issuer: str = None) -> Dict[str, Any]:
        """Ottiene informazioni su una trustline specifica"""
        if not self.wallet or not self.wallet._xrp_manager:
            return {"success": False, "message": self.t("backend.sign_and_submit_trustline_reticulum.no_wallet")}
        
        try:
            result = self.get_trustlines(refresh=False)
            if not result.get("success"):
                return result
            
            trustlines = result.get("trustlines", [])
            if not trustlines:
                return {"success": False, "message": self.t("backend.get_trustline_info.nessuna_trustline_trovata")}
            
            asset_lower = asset.lower().strip()
            
            for tl in trustlines:
                tl_asset = tl.get("currency", tl.get("asset_code", ""))
                tl_issuer = tl.get("issuer", tl.get("account", tl.get("asset_issuer", "")))
                
                if tl_asset.lower() == asset_lower and (issuer is None or tl_issuer == issuer):
                    return {
                        "success": True,
                        "asset": tl_asset,
                        "issuer": tl_issuer,
                        "balance": tl.get("balance", 0),
                        "limit": tl.get("limit", 0),
                        "limit_peer": tl.get("limit_peer", 0),
                        "authorized": tl.get("authorized", False),
                        "peer_authorized": tl.get("peer_authorized", False),
                        "no_ripple": tl.get("no_ripple", False),
                        "rippling_status": tl.get("rippling_status", "🔓 Attivo"),
                        "freeze": tl.get("freeze", False),
                        "is_active": tl.get("is_active", False),
                        "message": self.t("backend.get_wallet_info.ok")
                    }
            
            return {"success": False, "message": self.t("backend.get_trustline_info.trustline_asset_non_trovata", asset=asset)}
        except Exception as e:
            return {"success": False, "message": str(e)}

    # ============================================================
    # TRUSTLINE - OPERAZIONI ISSUER (XRP/XLM)
    # ============================================================

    def authorize_trustline(self, asset: str, issuer: str) -> Dict[str, Any]:
        """Autorizza l'emittente a inviarti token"""
        if not self.wallet or not self.wallet._xrp_manager:
            return {"success": False, "message": self.t("backend.sign_and_submit_trustline_reticulum.no_wallet")}
        
        if not self.use_internet:
            return self._sign_and_submit_trustline_reticulum(asset, issuer, 0x00010000)
        
        manager = self.wallet._xrp_manager
        result = manager.authorize_trustline(asset, issuer)
        return {"success": result.get("success", False), "message": result.get("error", self.t("backend.common.ok"))}

    def unauthorize_trustline(self, asset: str, issuer: str) -> Dict[str, Any]:
        """Revoca l'autorizzazione all'emittente"""
        if not self.wallet or not self.wallet._xrp_manager:
            return {"success": False, "message": self.t("backend.sign_and_submit_trustline_reticulum.no_wallet")}
        
        if not self.use_internet:
            return self._sign_and_submit_trustline_reticulum(asset, issuer, 0x00040000)
        
        manager = self.wallet._xrp_manager
        result = manager.unauthorize_trustline(asset, issuer)
        return {"success": result.get("success", False), "message": result.get("error", self.t("backend.common.ok"))}

    def set_no_ripple(self, asset: str, issuer: str) -> Dict[str, Any]:
        """Blocca il rippling"""
        if not self.wallet or not self.wallet._xrp_manager:
            return {"success": False, "message": self.t("backend.sign_and_submit_trustline_reticulum.no_wallet")}
        
        manager = self.wallet._xrp_manager
        
        if not self.use_internet:
            return self._sign_and_submit_trustline_reticulum(asset, issuer, 0x00020000)
        
        result = manager.set_no_ripple(asset, issuer)
        return {"success": result.get("success", False), "message": result.get("error", self.t("backend.common.ok"))}

    def clear_no_ripple(self, asset: str, issuer: str) -> Dict[str, Any]:
        """Permetti il rippling"""
        if not self.wallet or not self.wallet._xrp_manager:
            return {"success": False, "message": self.t("backend.sign_and_submit_trustline_reticulum.no_wallet")}
        
        manager = self.wallet._xrp_manager
        
        if not self.use_internet:
            return self._sign_and_submit_trustline_reticulum(asset, issuer, 0x00040000)
        
        result = manager.clear_no_ripple(asset, issuer)
        return {"success": result.get("success", False), "message": result.get("error", self.t("backend.common.ok"))}

    def modify_trustline_limit(self, asset: str, issuer: str, new_limit: float) -> Dict[str, Any]:
        """Modifica il limite della trustline"""
        if not self.wallet or not self.wallet._xrp_manager:
            return {"success": False, "message": self.t("backend.sign_and_submit_trustline_reticulum.no_wallet")}
        
        if not self.use_internet:
            return self._sign_and_submit_trustline_reticulum(asset, issuer, 0x00020000, str(new_limit))
        
        manager = self.wallet._xrp_manager
        result = manager.modify_trustline_limit(asset, issuer, new_limit)
        return {"success": result.get("success", False), "message": result.get("error", self.t("backend.common.ok"))}

    def check_trustline_status(self, asset: str, issuer: str) -> Dict[str, Any]:
        """Verifica lo stato completo della trustline"""
        if not self.wallet or not self.wallet._xrp_manager:
            return {"success": False, "message": self.t("backend.sign_and_submit_trustline_reticulum.no_wallet")}
        
        return self.get_trustline_info(asset, issuer)

    def freeze_trustline(self, asset: str, issuer: str) -> Dict[str, Any]:
        """Congela la trustline (solo XRP)"""
        if not self.wallet or not self.wallet._xrp_manager:
            return {"success": False, "message": self.t("backend.sign_and_submit_trustline_reticulum.no_wallet")}
        manager = self.wallet._xrp_manager
        if manager.crypto_type != "XRP":
            return {"success": False, "message": self.t("backend.freeze_trustline.operazione_disponibile_solo_per_xrp")}
        if not self.use_internet:
            return self._sign_and_submit_trustline_reticulum(asset, issuer, 0x00100000)
        result = manager.freeze_trustline_xrp(asset, issuer)
        return {"success": result.get("success", False), "message": result.get("error", self.t("backend.common.ok"))}

    def unfreeze_trustline(self, asset: str, issuer: str) -> Dict[str, Any]:
        """Scongela la trustline (solo XRP)"""
        if not self.wallet or not self.wallet._xrp_manager:
            return {"success": False, "message": self.t("backend.sign_and_submit_trustline_reticulum.no_wallet")}
        manager = self.wallet._xrp_manager
        if manager.crypto_type != "XRP":
            return {"success": False, "message": self.t("backend.freeze_trustline.operazione_disponibile_solo_per_xrp")}
        if not self.use_internet:
            return self._sign_and_submit_trustline_reticulum(asset, issuer, 0x00200000)
        result = manager.unfreeze_trustline_xrp(asset, issuer)
        return {"success": result.get("success", False), "message": result.get("error", self.t("backend.common.ok"))}

    def allow_trust_issuer(self, asset: str, issuer: str, trustor: str) -> Dict[str, Any]:
        """Issuer: autorizza un trustor (AllowTrust)"""
        if not self.wallet or not self.wallet._xrp_manager:
            return {"success": False, "message": self.t("backend.sign_and_submit_trustline_reticulum.no_wallet")}
        manager = self.wallet._xrp_manager
        if manager.crypto_type == "XRP":
            return manager.allow_trust_xrp(asset, issuer, trustor)
        else:
            return manager.allow_trust_xlm(asset, issuer, trustor)

    def revoke_trust_issuer(self, asset: str, issuer: str, trustor: str) -> Dict[str, Any]:
        """Issuer: revoca autorizzazione (AllowTrust su Stellar, XRP richiede rimozione trustline da parte del trustor)"""
        if not self.wallet or not self.wallet._xrp_manager:
            return {"success": False, "message": self.t("backend.sign_and_submit_trustline_reticulum.no_wallet")}
        manager = self.wallet._xrp_manager
        if manager.crypto_type == "XLM":
            return manager.revoke_trust_xlm(asset, issuer, trustor)
        else:
            return {
                "success": False,
                "message": self.t("backend.revoke_trust_issuer.su_xrp_la_revoca_dell_autorizzazione_da_")
            }

    def set_issuer_flag(self, flag_name: str, enable: bool) -> Dict[str, Any]:
        """Imposta/rimuove flag per diventare issuer (es. RequireAuth / auth_required)"""
        if not self.wallet or not self.wallet._xrp_manager:
            return {"success": False, "message": self.t("backend.sign_and_submit_trustline_reticulum.no_wallet")}
        manager = self.wallet._xrp_manager
        if manager.crypto_type == "XRP":
            return manager.set_issuer_flags_xrp(flag_name, enable)
        else:
            return manager.set_issuer_flags_xlm(flag_name, enable)

    def get_issuer_flags(self) -> Dict[str, Any]:
        """Restituisce lo stato dei flag issuer dell'account corrente"""
        if not self.wallet or not self.wallet._xrp_manager:
            return {"success": False, "message": self.t("backend.sign_and_submit_trustline_reticulum.no_wallet")}
        manager = self.wallet._xrp_manager
        try:
            if manager.crypto_type == "XRP":
                from xrpl.models.requests import AccountInfo
                from xrpl.clients import JsonRpcClient
                
                address = manager.get_address()
                client = manager._get_xrpl_client()
                request = AccountInfo(account=address, ledger_index="validated")
                response = client.request(request)
                
                if response.status != "success":
                    return {"success": False, "message": self.t("backend.get_issuer_flags.errore_xrpl_response_status", arg1=response.status)}
                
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
            else:
                account = manager.stellar_manager.server.accounts().account_id(manager.get_address()).call()
                flags = account.get('flags', {})
                return {
                    "success": True,
                    "flags": {
                        "auth_required": flags.get('auth_required', False),
                        "auth_revocable": flags.get('auth_revocable', False),
                        "auth_clawback_enabled": flags.get('auth_clawback_enabled', False)
                    }
                }
        except Exception as e:
            return {"success": False, "message": str(e)}

    def get_issuer_info(self, issuer_address: str) -> Dict[str, Any]:
        """Ottiene informazioni pubbliche su un issuer (account esterno)"""
        if not self.wallet or not self.wallet._xrp_manager:
            return {"success": False, "message": self.t("backend.sign_and_submit_trustline_reticulum.no_wallet")}
        manager = self.wallet._xrp_manager
        try:
            if manager.crypto_type == "XRP":
                from xrpl.models.requests import AccountInfo
                client = manager._get_xrpl_client()
                request = AccountInfo(account=issuer_address, ledger_index="validated")
                response = client.request(request)
                
                if response.status != "success":
                    return {"success": False, "message": self.t("backend.get_issuer_flags.errore_xrpl_response_status", arg1=response.status)}
                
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
                    "balance_xrp": int(account_data.get('Balance', 0)) / DROPS_PER_XRP,
                    "sequence": account_data.get('Sequence', 0),
                    "flags_raw": flags,
                    "flags": flag_info,
                    "message": self.t("backend.get_wallet_info.ok")
                }
            else:
                self._init_stellar()
                account = manager.stellar_manager.server.accounts().account_id(issuer_address).call()
                flags = account.get('flags', {})
                return {
                    "success": True,
                    "issuer": issuer_address,
                    "flags": {
                        "auth_required": flags.get('auth_required', False),
                        "auth_revocable": flags.get('auth_revocable', False),
                        "auth_clawback_enabled": flags.get('auth_clawback_enabled', False)
                    },
                    "home_domain": account.get('home_domain', ''),
                    "message": self.t("backend.get_wallet_info.ok")
                }
        except Exception as e:
            return {"success": False, "message": str(e)}

    def send_token(self, *args, **kwargs):
        """Routing via adapter crypto (R7.4)."""
        return self._get_adapter().send_token(*args, **kwargs)

    def _impl_send_token(self, to_address: str, token: str, amount: float, issuer: str = None, destination_tag: int = None) -> Dict[str, Any]:
        if not self.wallet or not self.wallet._xrp_manager:
            return {"success": False, "tx_hash": "", "message": self.t("backend.sign_and_submit_trustline_reticulum.no_wallet")}
        
        manager = self.wallet._xrp_manager
        if not issuer:
            issuer = manager.get_address()
        
        try:
            from xrpl.models.transactions import Payment
            from crypto_signing import autofill_and_sign, submit_and_wait
            from xrpl.clients import JsonRpcClient
            from xrpl.models.amounts import IssuedCurrencyAmount
            
            urls = {"mainnet": XRP_NODE_URLS["mainnet"], "testnet": XRP_NODE_URLS["testnet"], "devnet": XRP_NODE_URLS["devnet"]}
            client = JsonRpcClient(urls.get(manager.network, urls["testnet"]))
            wallet = manager.get_wallet("default", 0)
            
            if len(token) == 3:
                currency = token
            else:
                currency_hex = token.encode('utf-8').hex().upper()
                currency = currency_hex.ljust(40, '0')
            
            amount_obj = IssuedCurrencyAmount(currency=currency, issuer=issuer, value=str(amount))
            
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
            
            return {"success": True, "tx_hash": tx_hash, "message": self.t("backend.send_token.amount_token_sent", amount=amount, token=token)}
        except Exception as e:
            return {"success": False, "tx_hash": "", "message": str(e)}

    # ============================================================
    # RETICULUM - PUBBLICHE
    # ============================================================
    
    def get_ip_status(self) -> Dict[str, Any]:
        if not self.use_internet:
            return {
                "ip": "N/A (Reticulum)",
                "use_tor": self.use_tor,
                "use_internet": self.use_internet
            }
        return {
            "ip": self._get_public_ip(),
            "use_tor": self.use_tor,
            "use_internet": self.use_internet
        }

    def get_gateway_status(self) -> Dict[str, Any]:
        if not self.reticulum:
            return {"success": False, "message": self.t("backend.get_gateway_status.reticulum_not_available")}
        
        status = self.reticulum.get_status()
        
        gateway_name = "UNKNOWN"
        try:
            config_path = app_config_path()
            if config_path.exists():
                with open(config_path, 'r') as f:
                    config = json.load(f)
                    gateway_name = config.get("gateway", {}).get("name", "UNKNOWN")
        except:
            pass
        
        if self.use_internet:
            status["public_ip"] = self._get_public_ip()
        else:
            status["public_ip"] = "N/A (Reticulum)"
        
        status["use_tor"] = self.use_tor
        status["internet_on"] = self.use_internet
        status["name"] = gateway_name
        
        return {"success": True, "status": status, "message": self.t("backend.get_balance.ok")}

    def get_rns_interfaces(self) -> list:
        """Elenco interfacce RNS in forma leggibile (nome, UP/DOWN, mode, bitrate, peers)."""
        if not self.reticulum:
            return []
        try:
            stats = self.reticulum.get_interface_stats() or {}
        except Exception as exc:
            print(f"[rns] get_rns_interfaces: {exc}")
            return []
        mode_names = {
            0x01: "Full", 0x02: "Point-to-Point", 0x03: "Access Point",
            0x04: "Roaming", 0x05: "Boundary", 0x06: "Gateway", 0x07: "Internal",
        }
        try:
            from RNS.Interfaces.Interface import Interface as _I
            mode_names = {
                _I.MODE_FULL: "Full", _I.MODE_POINT_TO_POINT: "Point-to-Point",
                _I.MODE_ACCESS_POINT: "Access Point", _I.MODE_ROAMING: "Roaming",
                _I.MODE_BOUNDARY: "Boundary", _I.MODE_GATEWAY: "Gateway",
                _I.MODE_INTERNAL: "Internal",
            }
        except Exception:
            pass
        out = []
        for iface in (stats.get("interfaces") or []):
            try:
                out.append({
                    "name": iface.get("name", "?"),
                    "up": bool(iface.get("status")),
                    "mode": mode_names.get(iface.get("mode"), str(iface.get("mode"))),
                    "bitrate_h": self._human_bitrate(iface.get("bitrate") or 0),
                    "peers": iface.get("peers"),
                })
            except Exception:
                continue
        return out

    @staticmethod
    def _human_bitrate(bps) -> str:
        """Bitrate leggibile (bps/kbps/Mbps/Gbps)."""
        try:
            bps = float(bps)
        except Exception:
            return ""
        if bps < 1000:
            return f"{bps:.0f} bps"
        for unit in ("kbps", "Mbps", "Gbps"):
            bps /= 1000.0
            if bps < 1000 or unit == "Gbps":
                return f"{bps:.1f} {unit}"
        return ""

    def start_gateway(self) -> Dict[str, Any]:
        if not self.reticulum:
            return {"success": False, "message": self.t("backend.get_gateway_status.reticulum_not_available")}
        self._reticulum_gateway_start()
        return {"success": True, "message": self.t("backend.start_gateway.gateway_started")}
    
    def stop_gateway(self) -> Dict[str, Any]:
        if not self.reticulum:
            return {"success": False, "message": self.t("backend.get_gateway_status.reticulum_not_available")}
        self.reticulum.stop_gateway()
        return {"success": True, "message": self.t("backend.stop_gateway.gateway_stopped")}
    
    def _reticulum_gateway_start(self):
        if not self.reticulum:
            return
        status = self.reticulum.get_status()
        if status.get('is_gateway', False):
            print_yellow(self.t("backend.reticulum_gateway_start.gateway_gi_avviato_pid_status_get_pid", arg1=status.get('pid')))
            return
        print_blue(self.t("backend.reticulum_gateway_start.avvio_gateway_reticulum"))
        self.reticulum.start_gateway(blocking=False)
        time.sleep(1)
        status = self.reticulum.get_status()
        if status.get('is_gateway', False):
            print_green(self.t("backend.reticulum_gateway_start.gateway_avviato_pid_status_get_pid", arg1=status.get('pid')))
            print_yellow(self.t("backend.reticulum_gateway_start.gateway_name_status_get_gateway_name_gat", arg1=status.get('gateway_name', 'Gateway')))
            print_yellow(self.t("backend.init_reticulum.gateway_hash_status_get_gateway_address_", arg1=status.get('gateway_address', 'N/A')))
        else:
            print_red(self.t("backend.reticulum_gateway_start.errore_nell_avvio_del_gateway"))
    
    def discover_gateways(self, active_only: bool = False) -> Dict[str, Any]:
        if not self.reticulum:
            return {"success": False, "gateways": [], "count": 0, "message": self.t("backend.get_gateway_status.reticulum_not_available")}
        
        gateways = self.reticulum.discover_gateways()
        
        if active_only:
            since = time.time() - self.reticulum_config.gateway.discover_since_seconds
            gateways = [g for g in gateways if g.get('last_seen', 0) > since]
        
        gateways.sort(key=lambda x: x.get('last_seen', 0), reverse=True)
        
        return {"success": True, "gateways": gateways, "count": len(gateways), "message": self.t("backend.get_balance.ok")}

    def discover_wallets(self, active_only: bool = False) -> Dict[str, Any]:
        if not self.reticulum:
            return {"success": False, "wallets": [], "count": 0, "message": self.t("backend.get_gateway_status.reticulum_not_available")}
        
        wallets = self.reticulum.discover_wallets()
        
        if active_only:
            since = time.time() - self.reticulum_config.wallet.discover_since_seconds
            wallets = [w for w in wallets if w.get('last_seen', 0) > since]
        
        wallets.sort(key=lambda x: x.get('last_seen', 0), reverse=True)
        
        return {"success": True, "wallets": wallets, "count": len(wallets), "message": self.t("backend.get_balance.ok")}
    
    def get_peer_metrics(self) -> Dict[str, Any]:
        if not self.metrics:
            return {"success": False, "peers": [], "count": 0, "message": self.t("backend.get_peer_metrics.metrics_not_available"), "stats": {}}
        
        peers = self.metrics.get_all_peers()
        if not peers:
            return {"success": True, "peers": [], "count": 0, "message": self.t("backend.get_peer_metrics.no_peers_in_db"), "stats": {}}
        
        if self.use_tor:
            peers = [p for p in peers if p.get('tor_enabled') and p.get('tor_reachable')]
            if not peers:
                return {"success": True, "peers": [], "count": 0, "message": self.t("backend.get_peer_metrics.nessun_peer_tor_disponibile"), "stats": {}}
        
        gateways_result = self.discover_gateways(active_only=False)
        gateways = gateways_result.get("gateways", [])
        gw_map = {gw.get('gateway_id'): gw for gw in gateways if gw.get('gateway_id')}
        
        all_peers = []
        for p in peers:
            gw_id = p.get('gateway_id')
            if gw_id and gw_id in gw_map:
                gw = gw_map[gw_id]
                # Non sovrascrivere un nome/hops validi con None/UNKNOWN
                announced_name = gw.get('name')
                if not announced_name or str(announced_name).strip().upper() == 'UNKNOWN':
                    announced_name = p.get('name') or 'UNKNOWN'
                p['name'] = announced_name
                announced_hops = gw.get('hops')
                p['hops'] = announced_hops if announced_hops is not None else p.get('hops', '?')
                if gw.get('last_seen', 0) > p.get('last_seen', 0):
                    p['last_seen'] = gw.get('last_seen')
            p['tor_enabled'] = p.get('tor_enabled', False)
            p['tor_reachable'] = p.get('tor_reachable', False)
            all_peers.append(p)
        
        def calc_score(p):
            score = 0.0
            rel = p.get('reliability', 0)
            if rel is not None and rel > 0:
                score += rel * 30
            rep = p.get('reputation', 50)
            if rep is not None:
                score += (rep / 100) * 15
            latency = p.get('latency_ms')
            if latency is not None and latency > 0:
                if latency < 50:    score += 10
                elif latency < 100: score += 7
                elif latency < 200: score += 4
                elif latency < 500: score -= 2
                else:               score -= 5
            hops = p.get('hops')
            if hops is not None:
                if hops == 1:       score += 10
                elif hops == 2:     score += 7
                elif hops == 3:     score += 4
                else:               score -= hops
            if p.get('has_internet', False):    score += 5
            if p.get('xrp_reachable', False):
                xrp_lat = p.get('xrp_latency_ms')
                if xrp_lat is not None and xrp_lat < 300:
                    score += 15
                elif xrp_lat is not None:
                    score += 10
                else:
                    score += 5
            if p.get('stellar_reachable', False):
                stellar_lat = p.get('stellar_latency_ms')
                if stellar_lat is not None and stellar_lat < 300:
                    score += 15
                elif stellar_lat is not None:
                    score += 10
                else:
                    score += 5
            if p.get('tor_enabled', False) and p.get('tor_reachable', False):
                score += 10
            elif p.get('tor_enabled', False):
                score += 3
            return max(0, min(100, score))
        
        for p in all_peers:
            p['_score'] = calc_score(p)
        
        peers_sorted = sorted(all_peers, key=lambda x: x.get('_score', 0), reverse=True)
        
        stats = {
            "total_peers": len(peers_sorted),
            "online_peers": sum(1 for p in peers_sorted if p.get('is_online', False)),
            "offline_peers": sum(1 for p in peers_sorted if not p.get('is_online', False)),
            "avg_reputation": sum(p.get('reputation', 0) for p in peers_sorted) / len(peers_sorted) if peers_sorted else 0,
            "avg_latency_ms": sum(p.get('latency_ms', 0) for p in peers_sorted if p.get('latency_ms')) / len(peers_sorted) if peers_sorted else 0,
            "avg_score": sum(p.get('_score', 0) for p in peers_sorted) / len(peers_sorted) if peers_sorted else 0,
            "tor_peers": sum(1 for p in peers_sorted if p.get('tor_enabled') and p.get('tor_reachable')),
            "xrp_peers": sum(1 for p in peers_sorted if p.get('xrp_reachable')),
            "stellar_peers": sum(1 for p in peers_sorted if p.get('stellar_reachable')),
            "internet_peers": sum(1 for p in peers_sorted if p.get('has_internet')),
        }
        
        return {
            "success": True,
            "peers": peers_sorted,
            "count": len(peers_sorted),
            "message": self.t("backend.get_balance.ok"),
            "stats": stats
        }

    def get_best_gateway(self, asset: str) -> Dict[str, Any]:
        if not self.metrics:
            return {"success": False, "message": self.t("backend.get_peer_metrics.metrics_not_available")}
        best = self.metrics.get_best_gateway(asset)
        return {"success": True, "gateway": best, "message": self.t("backend.get_balance.ok")} if best else {"success": False, "message": self.t("backend.get_best_gateway.no_gateway_found")}

    def _show_single_peer(self, peer: Dict):
        print_bold(self.t("backend.show_single_peer.n_peer_peer_get_name_unknown", arg1=peer.get('name') or 'UNKNOWN'))
        print("=" * 120)
        print(self.t("backend.show_single_peer.id_38_hops_6_rtt_10_xrp_14_stellar_14_re", arg1='ID', arg2='Hops', arg3='RTT', arg4='XRP', arg5='Stellar', arg6='Rep', arg7='Internet', arg8='TOR', arg9='Ultimo visto'))
        print("-" * 120)
        
        gid = str(peer.get('gateway_id', 'N/A'))
        hops = peer.get('hops', '?')
        hops_str = str(hops) if hops is not None else '?'
        
        latency = peer.get('latency_ms')
        latency_str = f"{latency}ms" if latency is not None else '?ms'
        
        xrp_reachable = peer.get('xrp_reachable', False)
        xrp_latency = peer.get('xrp_latency_ms')
        if xrp_reachable and xrp_latency:
            xrp_str = f"✅{xrp_latency}ms"
        elif xrp_reachable:
            xrp_str = "✅ OK"
        else:
            xrp_str = "❌"
        
        stellar_reachable = peer.get('stellar_reachable', False)
        stellar_latency = peer.get('stellar_latency_ms')
        if stellar_reachable and stellar_latency:
            stellar_str = f"✅{stellar_latency}ms"
        elif stellar_reachable:
            stellar_str = "✅ OK"
        else:
            stellar_str = "❌"
        
        rep = str(peer.get('reputation', 50))
        internet_icon = "🌐" if peer.get('has_internet', False) else "📡"
        
        tor_enabled = peer.get('tor_enabled', False)
        tor_reachable = peer.get('tor_reachable', False)
        if tor_enabled and tor_reachable:
            tor_str = "🧅✅"
        elif tor_enabled:
            tor_str = "🧅❌"
        else:
            tor_str = "—"
        
        last_seen = peer.get('last_seen')
        last_seen_str = format_time_ago(last_seen)
        
        print(self.t("backend.show_single_peer.gid_38_hops_str_6_latency_str_10_xrp_str", gid=gid, hops_str=hops_str, latency_str=latency_str, xrp_str=xrp_str, stellar_str=stellar_str, rep=rep, internet_icon=internet_icon, tor_str=tor_str, last_seen_str=last_seen_str))
        print("=" * 120)
        
        assets = peer.get('assets', [])
        if isinstance(assets, list) and assets:
            print(self.t("backend.show_single_peer.assets_join_assets", arg1=', '.join(assets)))
        
        fee = peer.get('fee', 'N/A')
        fee_asset = peer.get('fee_asset', '')
        if fee != 'N/A':
            print(self.t("backend.show_single_peer.fee_fee_fee_asset", fee=fee, fee_asset=fee_asset))
        
        if peer.get('reliability') is not None:
            print(self.t("backend.show_single_peer.reliability_peer_get_reliability_0_2f", arg1=peer.get('reliability', 0)))
        if peer.get('networks'):
            print(self.t("backend.show_single_peer.networks_join_peer_get_networks", arg1=', '.join(peer.get('networks', []))))
        
        if tor_enabled:
            print(self.t("backend.show_single_peer.tor_raggiungibile_if_tor_reachable_else_", arg1='✅ Raggiungibile' if tor_reachable else '⚠️ Non raggiungibile'))
        else:
            print(self.t("backend.show_single_peer.tor_non_attivo"))

    def request_gateway_info(self, gateway_id: str) -> Dict[str, Any]:
        if not self.metrics:
            return {"success": False, "message": self.t("backend.get_peer_metrics.metrics_not_available")}
        
        success = self.metrics.request_gateway_info(gateway_id)
        
        if success:
            peers = self.metrics.get_all_peers()
            for p in peers:
                if p.get('gateway_id') == gateway_id:
                    learned_name = p.get('name')
                    if learned_name and self.reticulum:
                        try:
                            self.reticulum.update_gateway_announce_name(gateway_id, learned_name)
                        except Exception:
                            pass
                    return {"success": True, "peer": p, "message": self.t("backend.request_gateway_info.request_sent_and_response_received")}
            return {"success": True, "message": self.t("backend.request_gateway_info.request_sent_but_peer_not_found_in_cache")}
        else:
            return {"success": False, "message": self.t("backend.request_gateway_info.request_failed")}
    
    def test_all_gateways(self) -> Dict[str, Any]:
        if not self.metrics:
            return {"success": False, "results": [], "count": 0, "message": self.t("backend.get_peer_metrics.metrics_not_available")}
        
        result = self.discover_gateways(active_only=True)
        if not result.get("success"):
            return {"success": False, "results": [], "count": 0, "message": result.get("message", self.t("backend.common.error"))}
        
        gateways = result.get("gateways", [])
        if not gateways:
            return {"success": True, "results": [], "count": 0, "message": self.t("backend.test_all_gateways.nessun_gateway_attivo_trovato")}
        
        tested = 0
        successful = 0
        results = []
        timeout_seconds = 60
        
        for gw in gateways:
            gw_id = gw.get('gateway_id', '')
            name = gw.get('name', 'UNKNOWN')
            hops = gw.get('hops', '?')
            last_seen = gw.get('last_seen', int(time.time()))
            
            from datetime import datetime
            timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            print(self.t("backend.test_all_gateways.timestamp_testando_name_gw_id", timestamp=timestamp, name=name, gw_id=gw_id))
            
            try:
                success = self.metrics.request_gateway_info(gw_id, timeout_seconds=timeout_seconds)
                tested += 1
                
                if success:
                    successful += 1
                    status = "✅ ONLINE"
                    print(self.t("backend.test_all_gateways.risposta_ricevuta"))
                    
                    peers = self.metrics.get_all_peers()
                    has_internet = False
                    tor_enabled = False
                    tor_reachable = False
                    for p in peers:
                        if p.get('gateway_id') == gw_id:
                            has_internet = p.get('has_internet', False)
                            tor_enabled = p.get('tor_enabled', False)
                            tor_reachable = p.get('tor_reachable', False)
                            learned_name = p.get('name')
                            if learned_name:
                                name = learned_name
                                if self.reticulum:
                                    try:
                                        self.reticulum.update_gateway_announce_name(gw_id, learned_name)
                                    except Exception:
                                        pass
                            break
                    
                    if tor_enabled and tor_reachable:
                        tor_status = "🧅✅"
                    elif tor_enabled:
                        tor_status = "🧅❌"
                    else:
                        tor_status = "—"
                else:
                    status = "❌ OFFLINE"
                    has_internet = False
                    tor_status = "—"
                    print(self.t("backend.test_all_gateways.nessuna_risposta"))
                    
                    try:
                        import sqlite3
                        conn = sqlite3.connect(str(persistent_file("gateway_peers.db")))
                        c = conn.cursor()
                        c.execute('''
                            INSERT OR REPLACE INTO gateway_peers 
                            (gateway_id, name, hops, is_online, last_seen, reputation, reliability,
                             xrp_reachable, stellar_reachable, has_internet, assets, networks,
                             latency_ms, fee, fee_asset, tor_enabled, tor_reachable)
                            VALUES (?, ?, ?, 0, ?, 50, 0, 0, 0, 0, '[]', '[]', NULL, 'N/A', '', 0, 0)
                        ''', (gw_id, name, hops, last_seen))
                        conn.commit()
                        conn.close()
                    except:
                        pass
                        
            except Exception as e:
                status = f"❌ ERRORE"
                has_internet = False
                tor_status = "—"
                print(self.t("backend.test_all_gateways.errore_e", e=e))
                
                try:
                    import sqlite3
                    conn = sqlite3.connect(str(persistent_file("gateway_peers.db")))
                    c = conn.cursor()
                    c.execute('''
                        INSERT OR REPLACE INTO gateway_peers 
                        (gateway_id, name, hops, is_online, last_seen, reputation, reliability,
                         xrp_reachable, stellar_reachable, has_internet, assets, networks,
                         latency_ms, fee, fee_asset, tor_enabled, tor_reachable)
                        VALUES (?, ?, ?, 0, ?, 50, 0, 0, 0, 0, '[]', '[]', NULL, 'N/A', '', 0, 0)
                    ''', (gw_id, name, hops, last_seen))
                    conn.commit()
                    conn.close()
                except:
                    pass
            
            results.append({
                "name": name,
                "gateway_id": gw_id,
                "hops": hops,
                "status": status,
                "success": (status == "✅ ONLINE"),
                "has_internet": has_internet,
                "tor_status": tor_status
            })
        
        return {
            "success": True,
            "results": results,
            "count": len(results),
            "tested": tested,
            "successful": successful,
            "message": self.t("backend.test_all_gateways.test_completato_successful_tested_gatewa", successful=successful, tested=tested)
        }
    
    def remove_gateway(self, gateway_id: str) -> Dict[str, Any]:
        try:
            import sqlite3
            removed_from_announce = False
            removed_from_peers = False
            
            try:
                conn = sqlite3.connect(str(persistent_file("announce_cache.db")))
                c = conn.cursor()
                c.execute("DELETE FROM gateway_announces WHERE gateway_id = ?", (gateway_id,))
                if c.rowcount > 0:
                    removed_from_announce = True
                try:
                    c.execute("DELETE FROM wallet_announces WHERE wallet_id = ?", (gateway_id,))
                except:
                    pass
                conn.commit()
                conn.close()
            except Exception as e:
                print_yellow(self.t("backend.remove_gateway.errore_rimozione_da_announce_cache_e", e=e))
            
            try:
                conn = sqlite3.connect(str(persistent_file("gateway_peers.db")))
                c = conn.cursor()
                c.execute("DELETE FROM gateway_peers WHERE gateway_id = ?", (gateway_id,))
                if c.rowcount > 0:
                    removed_from_peers = True
                conn.commit()
                conn.close()
            except Exception as e:
                print_yellow(self.t("backend.remove_gateway.errore_rimozione_da_gateway_peers_e", e=e))
            
            if removed_from_announce or removed_from_peers:
                return {
                    "success": True,
                    "removed_from_announce": removed_from_announce,
                    "removed_from_peers": removed_from_peers,
                    "message": self.t("backend.remove_gateway.gateway_gateway_id_16_rimosso", arg1=gateway_id[:16])
                }
            else:
                return {"success": False, "message": self.t("backend.remove_gateway.gateway_non_trovato")}
                
        except Exception as e:
            return {"success": False, "message": str(e)}

    # ============================================================
    # RUBRICA - METODI PUBBLICI
    # ============================================================

    def get_contacts(self, sort_by: str = "name", search: str = None) -> Dict[str, Any]:
        """Restituisce lista contatti"""
        if not self.address_book:
            return {"success": False, "contacts": [], "count": 0, "message": self.t("backend.get_contacts.rubrica_non_disponibile")}
        
        try:
            if search:
                contacts = self.address_book.search(search)
            else:
                contacts = self.address_book.get_all_contacts(sort_by)
            
            return {
                "success": True,
                "contacts": contacts,
                "count": len(contacts),
                "stats": self.address_book.get_stats(),
                "message": self.t("backend.get_wallet_info.ok")
            }
        except Exception as e:
            return {"success": False, "contacts": [], "count": 0, "message": str(e)}

    def get_contact(self, address: str) -> Dict[str, Any]:
        """Restituisce un contatto specifico"""
        if not self.address_book:
            return {"success": False, "contact": None, "message": self.t("backend.get_contacts.rubrica_non_disponibile")}
        
        try:
            contact = self.address_book.get_contact(address)
            if contact:
                return {"success": True, "contact": contact, "message": self.t("backend.get_balance.ok")}
            return {"success": False, "contact": None, "message": self.t("backend.get_contact.contatto_non_trovato")}
        except Exception as e:
            return {"success": False, "contact": None, "message": str(e)}

    def add_contact(self, address: str, name: str = None, crypto: str = None,
                    network: str = None, tags: List[str] = None,
                    notes: str = "", is_favorite: bool = False) -> Dict[str, Any]:
        """Aggiunge o aggiorna un contatto manuale"""
        if not self.address_book:
            return {"success": False, "message": self.t("backend.get_contacts.rubrica_non_disponibile")}
        
        try:
            if not address:
                return {"success": False, "message": self.t("backend.add_contact.indirizzo_richiesto")}
            
            success = self.address_book.add_contact(
                address, name, crypto, network, tags, notes, is_favorite
            )
            if success:
                return {"success": True, "message": self.t("backend.add_contact.contatto_salvato")}
            return {"success": False, "message": self.t("backend.add_contact.errore_salvataggio")}
        except Exception as e:
            return {"success": False, "message": str(e)}

    def delete_contact(self, address: str) -> Dict[str, Any]:
        """Elimina un contatto"""
        if not self.address_book:
            return {"success": False, "message": self.t("backend.get_contacts.rubrica_non_disponibile")}
        
        try:
            if self.address_book.delete_contact(address):
                return {"success": True, "message": self.t("backend.delete_contact.contatto_eliminato")}
            return {"success": False, "message": self.t("backend.get_contact.contatto_non_trovato")}
        except Exception as e:
            return {"success": False, "message": str(e)}

    def toggle_favorite(self, address: str) -> Dict[str, Any]:
        """Toggle preferito"""
        if not self.address_book:
            return {"success": False, "message": self.t("backend.get_contacts.rubrica_non_disponibile")}
        
        try:
            if self.address_book.toggle_favorite(address):
                return {"success": True, "message": self.t("backend.toggle_favorite.preferito_aggiornato")}
            return {"success": False, "message": self.t("backend.get_contact.contatto_non_trovato")}
        except Exception as e:
            return {"success": False, "message": str(e)}

    def get_contact_addresses(self) -> Dict[str, Any]:
        """Restituisce solo gli indirizzi per autocompletamento"""
        if not self.address_book:
            return {"success": False, "addresses": [], "message": self.t("backend.get_contacts.rubrica_non_disponibile")}
        
        try:
            addresses = self.address_book.get_addresses()
            return {"success": True, "addresses": addresses, "count": len(addresses), "message": self.t("backend.get_balance.ok")}
        except Exception as e:
            return {"success": False, "addresses": [], "count": 0, "message": str(e)}

    def get_contact_stats(self) -> Dict[str, Any]:
        """Statistiche rubrica"""
        if not self.address_book:
            return {"success": False, "stats": {}, "message": self.t("backend.get_contacts.rubrica_non_disponibile")}
        
        try:
            stats = self.address_book.get_stats()
            return {"success": True, "stats": stats, "message": self.t("backend.get_balance.ok")}
        except Exception as e:
            return {"success": False, "stats": {}, "message": str(e)}

    # ============================================================
    # ACCOUNT INFO - INTERROGAZIONE LEDGER
    # ============================================================

    def get_account_info(self, *args, **kwargs):
        """Routing via adapter crypto (R7.4)."""
        return self._get_adapter().get_account_info(*args, **kwargs)

    def _impl_get_account_info(self, address: str, crypto: str = None) -> Dict[str, Any]:
        """
        Interroga il ledger per ottenere info complete di un indirizzo.
        Usa il routing corretto: Internet (default), TOR (se attivo), o Reticulum.
        """
        try:
            if not crypto:
                crypto = getattr(self, 'crypto', 'XRP')
            
            if crypto.upper() == "XRP":
                return self._get_xrp_account_info(address)
            elif crypto.upper() == "XLM":
                return self._get_xlm_account_info(address)
            else:
                return {"success": False, "message": self.t("backend.create_wallet.crypto_non_supportata_crypto", crypto=crypto)}
        except Exception as e:
            return {"success": False, "message": str(e)}

    def _get_xrp_account_info(self, address: str) -> Dict[str, Any]:
        """Interroga XRP Ledger per info account"""
        try:
            if not self.use_internet:
                return self._get_account_info_reticulum(address, "XRP")

            from xrpl.clients import JsonRpcClient
            from xrpl.models.requests import AccountInfo

            client = JsonRpcClient(XRP_NODE_URLS["mainnet"])
            response = client.request(AccountInfo(account=address, ledger_index="validated"))
            if not response.is_successful():
                return {"success": False, "message": self.t("backend.get_xrp_account_info.errore_response_status", arg1=response.status)}

            account_info = self._xrp_build_account_info(address, response.result.get('account_data', {}))
            self._xrp_enrich_objects(client, address, account_info)
            self._xrp_enrich_trustlines(client, address, account_info)
            return {"success": True, "account": account_info, "message": self.t("backend.get_balance.ok")}

        except Exception as e:
            return {"success": False, "message": str(e)}

    def _xrp_build_account_info(self, address: str, account_data: Dict) -> Dict[str, Any]:
        """Costruisce account_info dai dati grezzi del ledger XRP."""
        try:
            balance_xrp = int(account_data.get('Balance', '0')) / 1000000.0
        except Exception:
            balance_xrp = 0.0

        domain_hex = account_data.get('Domain', '')
        domain = ''
        if domain_hex:
            try:
                domain = bytes.fromhex(domain_hex).decode('ascii', errors='ignore').strip()
            except Exception:
                domain = domain_hex

        email_hash = account_data.get('EmailHash', '')
        if email_hash:
            try:
                email_hash_str = bytes.fromhex(email_hash).decode('ascii', errors='ignore').strip()
            except Exception:
                email_hash_str = email_hash
        else:
            email_hash_str = ''

        return {
            "address": address,
            "balance": balance_xrp,
            "domain": domain,
            "email_hash": email_hash_str,
            "message_key": account_data.get('MessageKey', ''),
            "sequence": int(account_data.get('Sequence', 0)),
            "flags": int(account_data.get('Flags', 0)),
            "owner_count": int(account_data.get('OwnerCount', 0)),
            "previous_txn_id": account_data.get('PreviousTxnID', ''),
            "previous_txn_lgr_seq": int(account_data.get('PreviousTxnLgrSeq', 0)),
            "regular_key": account_data.get('RegularKey', ''),
            "tick_size": account_data.get('TickSize', ''),
            "transfer_rate": account_data.get('TransferRate', ''),
            "network": "mainnet",
            "crypto": "XRP",
        }

    def _xrp_enrich_objects(self, client, address: str, account_info: Dict) -> None:
        """Aggiunge object_counts / NFT info all'account_info."""
        from xrpl.models.requests import AccountObjects
        try:
            objects_response = client.request(AccountObjects(account=address, ledger_index="validated", limit=100))
            if objects_response.is_successful():
                objects = objects_response.result.get('account_objects', [])
                type_counts = {}
                for obj in objects:
                    obj_type = obj.get('LedgerEntryType', 'Unknown')
                    type_counts[obj_type] = type_counts.get(obj_type, 0) + 1
                account_info['object_counts'] = type_counts
                account_info['total_objects'] = len(objects)

                nft_count = 0
                nft_uris = []
                for obj in objects:
                    if obj.get('LedgerEntryType') == 'NFTokenPage':
                        nfts = obj.get('NFTokens', [])
                        nft_count += len(nfts)
                        for nft in nfts[:5]:
                            uri_hex = nft.get('URI', '')
                            if uri_hex:
                                try:
                                    uri = bytes.fromhex(uri_hex).decode('utf-8', errors='ignore')
                                except Exception:
                                    uri = uri_hex[:50]
                                nft_uris.append(uri[:80])
                account_info['nft_count'] = nft_count
                account_info['nft_uris'] = nft_uris
            else:
                self._xrp_empty_objects(account_info)
        except Exception:
            self._xrp_empty_objects(account_info)

    @staticmethod
    def _xrp_empty_objects(account_info: Dict) -> None:
        account_info['object_counts'] = {}
        account_info['total_objects'] = 0
        account_info['nft_count'] = 0
        account_info['nft_uris'] = []

    def _xrp_enrich_trustlines(self, client, address: str, account_info: Dict) -> None:
        """Aggiunge le trustlines (max 10) all'account_info."""
        from xrpl.models.requests import AccountLines
        try:
            lines_response = client.request(AccountLines(account=address, ledger_index="validated"))
            if lines_response.is_successful():
                account_info['trustlines'] = []
                for line in lines_response.result.get('lines', [])[:10]:
                    account_info['trustlines'].append({
                        "currency": decode_currency_hex(line.get('currency', '')),
                        "issuer": line.get('account', ''),
                        "balance": line.get('balance', '0'),
                        "limit": line.get('limit', '0'),
                    })
        except Exception:
            account_info['trustlines'] = []

    def _get_xlm_account_info(self, address: str) -> Dict[str, Any]:
        """Interroga Stellar per info account"""
        try:
            if not self.use_internet:
                return self._get_account_info_reticulum(address, "XLM")
            
            from stellar_sdk import Server
            
            network = "mainnet"
            server_url = STELLAR_NODE_URLS["mainnet"]
            
            server = Server(server_url)
            account = server.accounts().account_id(address).call()
            
            account_info = {
                "address": address,
                "balance": float(account.get('balances', [{}])[0].get('balance', 0)),
                "sequence": account.get('sequence', 0),
                "domain": account.get('home_domain', ''),
                "signers_count": len(account.get('signers', [])),
                "subentry_count": account.get('subentry_count', 0),
                "last_modified_time": account.get('last_modified_time', ''),
                "thresholds": account.get('thresholds', {}),
                "flags": account.get('flags', {}),
                "network": network,
                "crypto": "XLM",
            }
            
            return {"success": True, "account": account_info, "message": self.t("backend.get_balance.ok")}
            
        except ImportError as e:
            return {"success": False, "message": self.t("backend.get_xlm_account_info.libreria_mancante_e", e=e)}
        except Exception as e:
            return {"success": False, "message": str(e)}

    def _get_account_info_reticulum(self, address: str, crypto: str) -> Dict[str, Any]:
        """Ottiene info account via Reticulum da un gateway remoto"""
        if not self.reticulum or not self.metrics:
            return {"success": False, "message": self.t("backend.get_balance_reticulum.reticulum_non_disponibile")}
        
        gateway = self._select_best_gateway()
        if not gateway:
            return {"success": False, "message": self.t("backend.sign_and_submit_trustline_reticulum.nessun_gateway_disponibile")}
        
        request = {
            "type": "ledger_relay",
            "version": "1.0",
            "operation": "get_account_info",
            "payload": {
                "address": address,
                "crypto": crypto,
                "network": "mainnet"
            },
            "timestamp": int(time.time()),
            "client_gateway_id": self.reticulum.gateway_address
        }
        
        print_blue(self.t("backend.get_account_info_reticulum.richiesta_account_info_via_reticulum_a_g", arg1=gateway.get('name', 'UNKNOWN')))
        
        response = self._send_reticulum_request(gateway['gateway_id'], request)
        
        if response:
            print(self.t("backend.get_account_info_reticulum.risposta_raw_json_dumps_response_indent_", arg1=json.dumps(response, indent=2, default=str)))
            
            if response.get("success"):
                account_info = response.get("result", {})
                
                if not account_info:
                    account_info = response.get("account", {})
                
                if not account_info:
                    account_info = response.get("data", {})
                
                if not account_info:
                    account_info = response
                
                account_info["crypto"] = crypto
                
                print(self.t("backend.get_account_info_reticulum.account_info_estratta_json_dumps_account", arg1=json.dumps(account_info, indent=2, default=str)))
                
                return {"success": True, "account": account_info, "message": self.t("backend.get_balance.ok")}
            else:
                error_msg = response.get("error", response.get("message", self.t("backend.common.unknown_error")))
                print(self.t("backend.get_account_info_reticulum.errore_dal_gateway_error_msg", error_msg=error_msg))
                return {"success": False, "message": error_msg}
        
        print(self.t("backend.get_account_info_reticulum.nessuna_risposta_dal_gateway"))
        return {"success": False, "message": self.t("backend.get_account_info_reticulum.nessuna_risposta")}

    # ============================================================
    # PASSWORD
    # ============================================================
    
    def _password_is_valid(self, password: str) -> bool:
        """Verifica crittografica: prova a decifrare un wallet cifrato."""
        if not password:
            return False
        from core_wrapper import decrypt_wallet, is_encrypted_wallet
        for wallet_file in self.wallets_dir.glob("*.json"):
            try:
                content = wallet_file.read_text(encoding="utf-8").strip()
            except Exception:
                continue
            if content and is_encrypted_wallet(content):
                try:
                    decrypt_wallet(content, password)
                    return True
                except Exception:
                    return False
        # Nessun artefatto cifrato: confronto con la password in memoria
        return password == self._wallet_password

    def change_password(self, old_password: str, new_password: str) -> Dict[str, Any]:
        if not new_password:
            return {"success": False, "message": self.t("backend.change_password.new_password_cannot_be_empty")}
        # 🔐 Verifica crittografica della vecchia password (no confronto in chiaro)
        if not self._password_is_valid(old_password):
            return {"success": False, "message": self.t("backend.change_password.old_password_is_incorrect")}
        
        # Ri-cifra i wallet: decifra con la vecchia password, cifra con la nuova
        from core_wrapper import decrypt_wallet, encrypt_wallet, is_encrypted_wallet
        for wallet_file in self.wallets_dir.glob("*.json"):
            try:
                content = wallet_file.read_text(encoding="utf-8").strip()
                if not content:
                    continue
                if is_encrypted_wallet(content):
                    data = json.loads(decrypt_wallet(content, old_password))
                else:
                    data = json.loads(content)
                wallet_file.write_text(
                    encrypt_wallet(json.dumps(data, indent=2, default=str), new_password),
                    encoding="utf-8",
                )
            except Exception as e:
                print_yellow(self.t("backend.change_password.wallet_reencrypt_error", e=e))
        
        self._wallet_password = new_password
        if self.wallet and self.wallet._xrp_manager:
            self.wallet._xrp_manager._wallet_password = new_password
        
        if self.address_book:
            try:
                self.address_book.password = new_password
                self.address_book.save()
            except Exception as e:
                print_yellow(self.t("backend.change_password.errore_aggiornamento_rubrica_e", e=e))
        
        self._invalidate_cache()
        return {"success": True, "message": self.t("backend.change_password.password_changed_successfully")}
    
    def verify_password(self, password: str) -> Dict[str, Any]:
        if self.wallet and self.wallet._xrp_manager:
            self.wallet._xrp_manager._wallet_password = password
            if self.wallet._xrp_manager.load():
                return {"success": True, "message": self.t("backend.verify_password.password_is_correct")}
        return {"success": False, "message": self.t("backend.verify_password.password_is_incorrect")}
    
    # ============================================================
    # UTILITY - PUBBLICHE
    # ============================================================
    
    def get_status(self) -> Dict[str, Any]:
        wallets = self._get_wallet_list()
        active = self._get_active_wallet_name()
        reticulum_status = {}
        if self.reticulum:
            reticulum_status = self.reticulum.get_status()
        return {
            "initialized": self.wallet is not None,
            "active_wallet": active,
            "has_wallets": len(wallets) > 0,
            "wallet_count": len(wallets),
            "reticulum_active": self.reticulum is not None,
            "gateway_active": reticulum_status.get("is_gateway", False),
            "metrics_available": self.metrics is not None,
            "version": VERSION
        }
    
    def save(self) -> Dict[str, Any]:
        if self.wallet:
            self.wallet.save()
            return {"success": True, "message": self.t("backend.save.state_saved")}
        return {"success": False, "message": self.t("backend.save.no_wallet_to_save")}
    
    def get_error(self) -> Optional[str]:
        return None
    
    def clear_error(self):
        pass

# ============================================================
# FUNZIONE FACTORY
# ============================================================

def create_backend(password: str = None, lang: Optional[str] = None) -> WalletBackend:
    return WalletBackend(password=password, lang=lang)

# ============================================================
# TEST
# ============================================================

if __name__ == "__main__":
    print("=" * 60)
    print("🧪 TEST WALLET BACKEND")
    print("=" * 60)
    
    backend = create_backend("testpassword")
    result = backend.init()
    print(f"Init: {result}")
    
    status = backend.get_status()
    print(f"Status: {status}")
    
    print("\n✅ Test completato!")
