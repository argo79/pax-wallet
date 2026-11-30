#!/usr/bin/env python3
"""
reticulum_manager.py - Gestione Reticulum STANDARD UFFICIALE
"""

import RNS
from RNS import Reticulum, Transport, Identity, Destination, Packet, Link

# ============================================================
# PATCH PER PYINSTALLER - FORZA Interface
# ============================================================
try:
    from RNS.Interfaces import Interface
except ImportError:
    try:
        from RNS import Interface
    except ImportError:
        class Interface:
            pass
        if not hasattr(RNS, 'Interface'):
            setattr(RNS, 'Interface', Interface)
        if not hasattr(RNS, 'Interfaces'):
            class Interfaces:
                pass
            RNS.Interfaces = Interfaces
        setattr(RNS.Interfaces, 'Interface', Interface)

try:
    RNS.Reticulum
except:
    pass

import time
import threading
import json
import os
import socket
import sqlite3
import subprocess
import re
from pathlib import Path
from typing import Optional, Dict, Any, List
from datetime import datetime
from io import BytesIO
from .announce_cache import AnnounceCache
from paths import config_path as app_config_path, data_file as persistent_file


class ReticulumConfig:
    def __init__(self, config_path: Optional[Path] = None):
        if config_path is None:
            config_path = app_config_path()
        self.identity_file = persistent_file("gateway_identity.rid")
        self.app_name = "rns"
        self.aspect1 = "rec"
        self.aspect2 = "gateway"
        self.full_aspect = f"{self.app_name}.{self.aspect1}.{self.aspect2}"
        
        self.announce_interval = 60
        self.gateway_name = "Gateway"
        self.wallet_name = "Wallet"
        self.use_internet = True
        self.use_tor = False
        self.tor_socks_port = 9050
        self.tor_timeout_seconds = 30
        self.ledger_check_interval = 3600
        self.ledger_timeout_seconds = 5
        self.query_interval = 3600
        self.max_peers_to_query = 10
        self.max_hops_for_query = 3
        self.query_timeout_seconds = 60
        self.wallet_announce_interval = 60
        self.peers_per_cycle = 2
        self.sync_timeout_seconds = 5
        self.background = False
        self.discover_since_seconds = 86400

        self._load_config(config_path)
    
    def _load_config(self, config_path: Path):
        if config_path.exists():
            try:
                with open(config_path) as f:
                    data = json.load(f)
                
                gw = data.get("gateway", {})
                self.discover_since_seconds = gw.get("discover_since_seconds", 86400)
                self.gateway_name = gw.get("name", self.gateway_name)
                self.announce_interval = gw.get("announce_interval", self.announce_interval)
                self.use_internet = gw.get("internet", "on").lower() == "on"
                self.use_tor = gw.get("use_tor", "off").lower() == "on"
                self.tor_socks_port = gw.get("tor_socks_port", 9050)
                self.tor_timeout_seconds = gw.get("tor_timeout_seconds", 30)
                self.ledger_check_interval = gw.get("ledger_check_interval", self.ledger_check_interval)
                self.ledger_timeout_seconds = gw.get("ledger_timeout_seconds", self.ledger_timeout_seconds)
                self.query_interval = gw.get("query_interval", self.query_interval)
                self.max_peers_to_query = gw.get("max_peers_to_query", self.max_peers_to_query)
                self.max_hops_for_query = gw.get("max_hops_for_query", self.max_hops_for_query)
                self.query_timeout_seconds = gw.get("query_timeout_seconds", self.query_timeout_seconds)
                
                w = data.get("wallet", {})
                self.wallet_name = w.get("name", self.wallet_name)
                self.wallet_announce_interval = w.get("announce_interval", self.wallet_announce_interval)
                
                sync = data.get("sync", {})
                self.peers_per_cycle = sync.get("peers_per_cycle", self.peers_per_cycle)
                self.sync_timeout_seconds = sync.get("timeout_seconds", self.sync_timeout_seconds)
                
                self.background = data.get("background", self.background)
                
                print(f"✅ Config caricata da {config_path}")
            except Exception as e:
                print(f"⚠️ Errore caricamento config: {e}")


class AnnounceHandler:
    def __init__(self, aspect_filter=None):
        self.count = 0
        self.cache = {}
        self.lock = threading.Lock()
        self.aspect_filter = aspect_filter
        self.sqlite_cache = AnnounceCache()
        self._latency_cache = {}

    def received_announce(self, destination_hash, announced_identity, app_data):
        with self.lock:
            self.count += 1
            peer_hash = destination_hash.hex()
            
            name = None
            if app_data:
                try:
                    decoded = app_data.decode("utf-8").strip()
                    if decoded:
                        name = decoded
                except Exception:
                    name = None

            # RNS azzera il nome memorizzato quando riceve un announce senza
            # app_data (Identity.remember sovrascrive entry[3] con None). In quel
            # caso si riusa il nome gia' noto invece di degradare a UNKNOWN.
            if name is None:
                prev = self.cache.get(peer_hash)
                if prev and prev.get("gateway_name"):
                    name = prev.get("gateway_name")
                elif self.sqlite_cache is not None:
                    try:
                        name = self.sqlite_cache.get_known_name(peer_hash)
                    except Exception:
                        name = None

            display_name = name or "UNKNOWN"
            
            hops = None
            interface = None
            rssi = None
            snr = None
            quality = None
            
            if Transport.has_path(destination_hash):
                entry = Transport.path_table.get(destination_hash)
                if entry:
                    hops = entry[2] if len(entry) > 2 else None
                    if len(entry) > 5 and entry[5]:
                        interface = str(entry[5])[:50]
                        try:
                            if hasattr(entry[5], 'rssi'):
                                rssi = entry[5].rssi
                            if hasattr(entry[5], 'snr'):
                                snr = entry[5].snr
                            if hasattr(entry[5], 'quality'):
                                quality = entry[5].quality
                        except:
                            pass
            
            self.cache[peer_hash] = {
                "gateway_id": peer_hash,
                "gateway_name": name,
                "identity": announced_identity,
                "last_seen": int(time.time()),
                "hops": hops,
                "rssi": rssi,
                "snr": snr,
                "quality": quality,
                "interface": interface
            }
            
            identity_hash = announced_identity.hash.hex() if announced_identity else None
            
            if self.aspect_filter == "rns.rec.gateway":
                self.sqlite_cache.add_gateway_announce(
                    gateway_id=peer_hash,
                    name=name,
                    identity_hash=identity_hash,
                    hops=hops,
                    interface=interface,
                    rssi=rssi,
                    snr=snr,
                    quality=quality
                )
                
                parts = []
                if hops is not None:
                    parts.append(f"Hops:{hops}")
                if rssi is not None:
                    parts.append(f"RSSI:{rssi}dBm")
                if snr is not None:
                    parts.append(f"SNR:{snr}dB")
                if quality is not None:
                    parts.append(f"Q:{quality}%")
                if interface:
                    parts.append(f"IFACE:{interface[:20]}")
                
                print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 📢 GATEWAY: {display_name} ({peer_hash}) {' '.join(parts)}")
                
            elif self.aspect_filter == "rns.rec.wallet":
                self.sqlite_cache.add_wallet_announce(
                    wallet_id=peer_hash,
                    name=name,
                    identity_hash=identity_hash,
                    hops=hops,
                    interface=interface,
                    rssi=rssi,
                    snr=snr,
                    quality=quality
                )
                
                parts = []
                if hops is not None:
                    parts.append(f"Hops:{hops}")
                if interface:
                    parts.append(f"IFACE:{interface[:20]}")
                if rssi is not None:
                    parts.append(f"RSSI:{rssi}dBm")
                if snr is not None:
                    parts.append(f"SNR:{snr}dB")
                
                print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 📢 WALLET: {display_name} ({peer_hash}) {' '.join(parts)}")
            else:
                print(f"📢 ANNUNCIO: {display_name} ({peer_hash})")
    
    def get_cache_snapshot(self):
        with self.lock:
            return dict(self.cache)
    
    def get_cache_size(self):
        with self.lock:
            return len(self.cache)


class GatewayServerHandler:
    def __init__(self, identity, metrics, gateway_dest, gateway_id=None):
        self.identity = identity
        self.metrics = metrics
        self.gateway_dest = gateway_dest
        self._my_gateway_id = gateway_id
        self.latest_link = None
        self._active_links = []
        self._lock = threading.Lock()
        self._running = False
        self._link_latency = {}
        self._link_hops = {}
        self._pending_resources = {}
    
    def start(self):
        self._running = True
        self.gateway_dest.set_link_established_callback(self._on_link_established)
        print("📡 Gateway Server avviato su rns.rec.gateway")
    
    def stop(self):
        self._running = False
        with self._lock:
            for link in self._active_links:
                try:
                    if link and link.established:
                        link.teardown()
                except Exception as e:
                    print(f"⚠️ Errore chiusura link: {e}")
            self._active_links.clear()
            self.latest_link = None
        print("📡 Gateway Server fermato")
    
    def _on_link_established(self, link):
        print(f"✅ Client connesso!")
        
        with self._lock:
            self.latest_link = link
            self._active_links.append(link)
            
            if hasattr(link, 'rtt') and link.rtt is not None:
                latency = link.rtt * 1000
                self._link_latency[id(link)] = round(latency, 2)
                print(f"📊 Latenza link (RTT): {latency:.2f}ms")
            else:
                self._link_latency[id(link)] = None
                print(f"📊 Latenza link: N/A (RTT non disponibile)")
            
            if hasattr(link, 'hops') and link.hops is not None:
                self._link_hops[id(link)] = link.hops
                print(f"📊 Hops: {link.hops}")
        
        # 🔥 IMPOSTA LA STRATEGIA PER ACCETTARE RESOURCE
        link.set_resource_strategy(RNS.Link.ACCEPT_ALL)
        
        # 🔥 CALLBACK PER RESOURCE IN ARRIVO
        link.set_resource_started_callback(self._on_resource_started)
        link.set_resource_concluded_callback(self._on_resource_concluded)
        
        link.set_packet_callback(self._handle_packet)
        link.set_link_closed_callback(self._on_link_closed)
    
    def _on_resource_started(self, resource):
        """Callback quando inizia la ricezione di un Resource"""
        print(f"📥 Ricezione resource iniziata ({resource.total_size} bytes)")
    
    def _on_resource_concluded(self, resource):
        """Callback quando un Resource è stato ricevuto completamente"""
        try:
            if resource.status == RNS.Resource.COMPLETE:
                data = resource.data.read()
                print(f"✅ Resource ricevuto ({len(data)} bytes)")
                
                # 🔥 PROCESSA IL RESOURCE COME UN PACCHETTO
                try:
                    message = data.decode()
                    # Chiama _handle_packet con packet=None (non chiudere il link)
                    self._handle_packet(message, None)
                except Exception as e:
                    print(f"⚠️ Errore elaborazione resource: {e}")
                    import traceback
                    traceback.print_exc()
            else:
                print(f"❌ Resource fallito: {resource.status}")
        except Exception as e:
            print(f"⚠️ Errore lettura resource: {e}")
            import traceback
            traceback.print_exc()
    
    def _on_link_closed(self, link):
        print("❌ Client disconnesso")
        with self._lock:
            if link in self._active_links:
                self._active_links.remove(link)
            if self.latest_link == link:
                self.latest_link = None
            if id(link) in self._link_latency:
                del self._link_latency[id(link)]
            if id(link) in self._link_hops:
                del self._link_hops[id(link)]
    
    def get_link_latency(self, link_id):
        with self._lock:
            return self._link_latency.get(link_id)
    
    def get_link_hops(self, link_id):
        with self._lock:
            return self._link_hops.get(link_id)
    
    def _handle_packet(self, message, packet):
        try:
            if not message:
                print("⚠️ Pacchetto vuoto ricevuto")
                return

            is_from_resource = (packet is None)

            if isinstance(message, bytes):
                message_str = message.decode('utf-8', errors='ignore')
            elif isinstance(message, str):
                message_str = message
            else:
                print(f"⚠️ Tipo messaggio non supportato: {type(message)}")
                return

            try:
                data = json.loads(message_str)
            except (json.JSONDecodeError, UnicodeDecodeError):
                print("📥 Pacchetto non JSON, ignoro")
                return

            if not isinstance(data, dict):
                print(f"⚠️ Pacchetto non è un dict: {type(data)}")
                return

            print(f"📥 Pacchetto ricevuto: {data.get('type', 'unknown')}")

            if data.get("type") == "info_request":
                self._handle_info_request_packet(data, packet, is_from_resource)
                return

            if data.get("type") == "ledger_relay":
                self._handle_ledger_relay_packet(data, packet, is_from_resource)
                return

            print(f"📥 Tipo pacchetto sconosciuto: {data.get('type')}")

        except Exception as e:
            print(f"⚠️ Errore critico elaborazione pacchetto: {e}")
            import traceback
            traceback.print_exc()
        finally:
            pass

    def _handle_info_request_packet(self, data, packet, is_from_resource):
        """Gestisce un pacchetto info_request rispondendo via Packet o Resource."""
        if not self.metrics:
            print("⚠️ Metrics non disponibile, ignoro richiesta info")
            return
        try:
            response = self.metrics.process_info_request(data)
            if response:
                response_bytes = response.encode()
                link_to_use = self.latest_link
                if packet and hasattr(packet, 'link') and packet.link:
                    link_to_use = packet.link
                if len(response_bytes) > 450:
                    self._send_response_as_resource(link_to_use, response_bytes)
                    print(f"📤 Risposta info inviata via Resource ({len(response_bytes)} bytes)")
                else:
                    Packet(link_to_use, response_bytes).send()
                    print(f"📤 Risposta info inviata via Packet ({len(response_bytes)} bytes)")
                if not is_from_resource:
                    try:
                        time.sleep(1.0)
                        if packet and packet.link and packet.link.is_established():
                            packet.link.teardown()
                            print("🔗 Link chiuso dopo risposta info")
                    except Exception:
                        pass
            else:
                print("⚠️ Nessuna risposta generata")
        except Exception as e:
            print(f"⚠️ Errore generazione risposta info: {e}")
            import traceback
            traceback.print_exc()

    def _dispatch_ledger_operation(self, operation, payload):
        """Mappa l'operazione ledger_relay al relativo handler."""
        handlers = {
            "get_balance": self._handle_get_balance,
            "get_history": self._handle_get_history,
            "submit_transaction": self._handle_submit_transaction,
            "get_account_info": self._handle_get_account_info,
            "get_ledger_info": self._handle_get_ledger_info,
            "get_trustlines": self._handle_get_trustlines,
            "set_no_ripple": self._handle_set_no_ripple,
            "clear_no_ripple": self._handle_clear_no_ripple,
            "freeze_trustline": self._handle_freeze_trustline,
            "unfreeze_trustline": self._handle_unfreeze_trustline,
            "authorize_trustline": self._handle_authorize_trustline,
            "unauthorize_trustline": self._handle_unauthorize_trustline,
            "modify_trustline_limit": self._handle_modify_trustline_limit,
            "check_trustline_status": self._handle_check_trustline_status,
            "allow_trust_issuer": self._handle_allow_trust_issuer,
            "revoke_trust_issuer": self._handle_revoke_trust_issuer,
            "set_issuer_flag": self._handle_set_issuer_flag,
            "get_issuer_flags": self._handle_get_issuer_flags,
        }
        handler = handlers.get(operation)
        if not handler:
            return {"error": f"Operazione non supportata: {operation}"}
        return handler(payload)

    def _handle_ledger_relay_packet(self, data, packet, is_from_resource):
        """Gestisce un pacchetto ledger_relay e invia la risposta via Resource."""
        if not self.metrics:
            print("⚠️ Metrics non disponibile, ignoro richiesta ledger_relay")
            return

        operation = data.get("operation")
        payload = data.get("payload", {})
        print(f"📥 Richiesta ledger_relay: {operation}")

        result = self._dispatch_ledger_operation(operation, payload)

        use_tor = self.metrics._use_tor if hasattr(self.metrics, '_use_tor') else False
        tor_reachable = self.metrics._tor_reachable if hasattr(self.metrics, '_tor_reachable') else False

        if result.get("error"):
            response_data = {
                "type": "ledger_relay_response",
                "success": False,
                "error": result["error"],
                "timestamp": int(time.time()),
                "gateway_id": self._my_gateway_id,
                "tor_enabled": use_tor,
                "tor_reachable": tor_reachable
            }
        else:
            response_data = {
                "type": "ledger_relay_response",
                "success": True,
                "result": result,
                "timestamp": int(time.time()),
                "gateway_id": self._my_gateway_id,
                "tor_enabled": use_tor,
                "tor_reachable": tor_reachable
            }

        response_bytes = json.dumps(response_data).encode()
        link_to_use = self.latest_link
        if packet and hasattr(packet, 'link') and packet.link:
            link_to_use = packet.link

        # Per ledger_relay usa SEMPRE Resource (più affidabile in ricezione)
        self._send_response_as_resource(link_to_use, response_bytes)
        print(f"📤 Risposta ledger inviata via Resource ({len(response_bytes)} bytes)")

        if not is_from_resource:
            try:
                time.sleep(1.0)
                if packet and packet.link and packet.link.is_established():
                    packet.link.teardown()
                    print("🔗 Link chiuso dopo risposta ledger")
            except Exception:
                pass

    def _send_response_as_resource(self, link, data: bytes):
        """Invia dati grandi come Resource usando un file temporaneo"""
        import tempfile

        try:
            with tempfile.NamedTemporaryFile(mode='wb', suffix='.json', delete=False) as tmp:
                tmp.write(data)
                tmp_path = tmp.name

            file_obj = open(tmp_path, 'rb')

            resource = RNS.Resource(
                file_obj,
                link,
                callback=lambda r: self._resource_sent_callback(r, tmp_path)
            )
            resource.data_size = len(data)

            print(f"📤 Resource in invio ({len(data)} bytes, file: {tmp_path})")

        except Exception as e:
            print(f"⚠️ Errore invio resource: {e}")
            import traceback
            traceback.print_exc()
    
    def _resource_sent_callback(self, resource, tmp_path=None):
        if tmp_path:
            try:
                if os.path.exists(tmp_path):
                    os.unlink(tmp_path)
                    print(f"🗑️ File temporaneo rimosso: {tmp_path}")
            except Exception as e:
                print(f"⚠️ Errore rimozione file: {e}")
        
        if resource.status == RNS.Resource.COMPLETE:
            print("✅ Resource inviato con successo")
        else:
            print(f"❌ Invio resource fallito: {resource.status}")

    def _handle_get_ledger_info(self, payload: Dict) -> Dict:
        try:
            from xrpl.clients import JsonRpcClient
            from xrpl.models.requests import Ledger
            
            urls = {
                "mainnet": "https://s1.ripple.com:51234/",
                "testnet": "https://s.altnet.rippletest.net:51234/"
            }
            network = payload.get("network", "mainnet")
            client = JsonRpcClient(urls.get(network, urls["mainnet"]))
            
            request = Ledger(ledger_index="validated")
            response = client.request(request)
            
            ledger_index = response.result.get("ledger_index", 0)
            fee = response.result.get("ledger", {}).get("base_fee", "10")
            
            return {
                "ledger_index": ledger_index,
                "base_fee": fee
            }
        except Exception as e:
            return {"error": str(e)}
    
    def _handle_get_balance(self, payload: Dict) -> Dict:
        address = payload.get("address")
        crypto = payload.get("crypto", "XRP")
        network = payload.get("network", "mainnet")  # 🔥 LEGGI NETWORK
        
        if not address:
            return {"error": "Indirizzo mancante"}
        
        try:
            if crypto == "XRP":
                from xrpl.account import get_balance
                from xrpl.clients import JsonRpcClient
                
                # 🔥 USA L'URL CORRETTO PER IL NETWORK
                urls = {
                    "mainnet": "https://s1.ripple.com:51234/",
                    "testnet": "https://s.altnet.rippletest.net:51234/",
                    "devnet": "https://s.devnet.rippletest.net:51234/"
                }
                client = JsonRpcClient(urls.get(network, urls["mainnet"]))
                
                balance_drops = get_balance(address, client)
                balance = balance_drops / 1_000_000
                return {"balance": balance, "crypto": "XRP"}
            
            elif crypto == "XLM":
                # 🔥 USA ORRIZON CORRETTO PER IL NETWORK
                if network == "mainnet":
                    horizon = "https://horizon.stellar.org"
                else:
                    horizon = "https://horizon-testnet.stellar.org"
                
                try:
                    from stellar_sdk import Server
                    server = Server(horizon)
                    account = server.accounts().account_id(address).call()
                    for balance_data in account.get('balances', []):
                        if balance_data['asset_type'] == 'native':
                            return {"balance": float(balance_data['balance']), "crypto": "XLM"}
                    return {"balance": 0.0, "crypto": "XLM"}
                except ImportError:
                    return {"error": "Stellar SDK non disponibile"}
            
            return {"error": f"Crypto non supportata: {crypto}"}
            
        except Exception as e:
            return {"error": str(e)}
    
    def _handle_get_account_info(self, payload: Dict) -> Dict:
        """
        Interroga il ledger XRP e restituisce TUTTE le info normalizzate
        dell'account richiesto.
        """
        address = payload.get("address", "")
        crypto = payload.get("crypto", "XRP").upper()
        network = payload.get("network", "mainnet")

        if crypto == "XRP":
            try:
                from xrpl.clients import JsonRpcClient
                from xrpl.models.requests import AccountInfo, AccountObjects, AccountLines

                # Determina il nodo
                if network == "testnet":
                    node = "https://s.altnet.rippletest.net:51234/"
                elif network == "devnet":
                    node = "https://s.devnet.rippletest.net:51234/"
                else:
                    node = "https://s1.ripple.com:51234/"

                client = JsonRpcClient(node)

                # 1) INFO BASE ACCOUNT
                req = AccountInfo(account=address, ledger_index="validated")
                response = client.request(req)

                if not response.is_successful():
                    return {
                        "success": False,
                        "error": f"Errore AccountInfo: {response.status}"
                    }

                acct = response.result.get("account_data", {})

                # Saldo in XRP
                try:
                    balance_drops = int(acct.get("Balance", "0"))
                    balance_xrp = balance_drops / 1_000_000.0
                except:
                    balance_xrp = 0.0

                # Dominio decodificato
                domain_hex = acct.get("Domain", "")
                domain = ""
                if domain_hex:
                    try:
                        domain = bytes.fromhex(domain_hex).decode("ascii", errors="ignore").strip()
                    except:
                        domain = domain_hex

                # Email hash decodificato
                email_hash = acct.get("EmailHash", "")
                if email_hash:
                    try:
                        email_hash = bytes.fromhex(email_hash).decode("ascii", errors="ignore").strip()
                    except:
                        pass

                account_info = {
                    "address": address,
                    "balance": balance_xrp,
                    "domain": domain,
                    "email_hash": email_hash,
                    "message_key": acct.get("MessageKey", ""),
                    "sequence": int(acct.get("Sequence", 0)),
                    "flags": int(acct.get("Flags", 0)),
                    "owner_count": int(acct.get("OwnerCount", 0)),
                    "previous_txn_id": acct.get("PreviousTxnID", ""),
                    "previous_txn_lgr_seq": int(acct.get("PreviousTxnLgrSeq", 0)),
                    "regular_key": acct.get("RegularKey", ""),
                    "tick_size": acct.get("TickSize", ""),
                    "transfer_rate": acct.get("TransferRate", ""),
                    "network": network,
                    "crypto": crypto,
                }

                # 2) OGGETTI / NFT
                try:
                    obj_req = AccountObjects(account=address, ledger_index="validated", limit=100)
                    obj_resp = client.request(obj_req)
                    if obj_resp.is_successful():
                        objects = obj_resp.result.get("account_objects", [])
                        type_counts = {}
                        nft_count = 0
                        nft_ids = []
                        nft_uris = []

                        print("DEBUG_NFT_OBJECTS:", json.dumps(objects, indent=2, default=str))

                        for obj in objects:
                            t = obj.get("LedgerEntryType", "Unknown")
                            type_counts[t] = type_counts.get(t, 0) + 1

                            if t == "NFTokenPage":
                                for token_entry in obj.get("NFTokens", []):
                                    nft = token_entry.get("NFToken", {})

                                    nft_count += 1

                                    nft_id = nft.get("NFTokenID", "")
                                    if nft_id:
                                        nft_ids.append(nft_id)

                                    uri_hex = nft.get("URI", "")
                                    if uri_hex:
                                        try:
                                            uri = bytes.fromhex(uri_hex).decode("utf-8", errors="ignore").strip()
                                        except Exception:
                                            uri = uri_hex
                                        if uri:
                                            nft_uris.append(uri)

                        account_info["object_counts"] = type_counts
                        account_info["total_objects"] = len(objects)
                        account_info["nft_count"] = nft_count
                        account_info["nft_ids"] = nft_ids
                        account_info["nft_uris"] = nft_uris
                    else:
                        account_info["object_counts"] = {}
                        account_info["total_objects"] = 0
                        account_info["nft_count"] = 0
                except:
                    account_info["object_counts"] = {}
                    account_info["total_objects"] = 0
                    account_info["nft_count"] = 0

                # 3) TRUSTLINES
                try:
                    lines_req = AccountLines(account=address, ledger_index="validated")
                    lines_resp = client.request(lines_req)
                    if lines_resp.is_successful():
                        lines = lines_resp.result.get("lines", [])
                        trustlines = []
                        for line in lines[:10]:
                            currency_raw = line.get("currency", "")
                            # decodifica currency hex
                            currency = currency_raw
                            if currency_raw and len(currency_raw) > 3:
                                try:
                                    b = bytes.fromhex(currency_raw)
                                    while b and b[-1] == 0:
                                        b = b[:-1]
                                    decoded = b.decode("utf-8", errors="ignore").strip()
                                    if decoded and all(32 <= ord(c) <= 126 for c in decoded):
                                        currency = decoded
                                except:
                                    pass
                            trustlines.append({
                                "currency": currency,
                                "issuer": line.get("account", ""),
                                "balance": line.get("balance", "0"),
                                "limit": line.get("limit", "0"),
                            })
                        account_info["trustlines"] = trustlines
                    else:
                        account_info["trustlines"] = []
                except:
                    account_info["trustlines"] = []

                return account_info

            except Exception as e:
                return {
                    "success": False,
                    "error": f"Errore get_account_info XRP: {e}"
                }

        elif crypto == "XLM":
            try:
                from stellar_sdk import Server

                server_url = "https://horizon.stellar.org" if network == "mainnet" else "https://horizon-testnet.stellar.org"
                server = Server(server_url)
                acct = server.accounts().account_id(address).call()

                balances = acct.get("balances", [{}])
                native_balance = 0.0
                for b in balances:
                    if b.get("asset_type") == "native":
                        native_balance = float(b.get("balance", 0))
                        break

                return {
                    "address": address,
                    "balance": native_balance,
                    "sequence": acct.get("sequence", 0),
                    "domain": acct.get("home_domain", ""),
                    "signers_count": len(acct.get("signers", [])),
                    "subentry_count": acct.get("subentry_count", 0),
                    "last_modified_time": acct.get("last_modified_time", ""),
                    "network": network,
                    "crypto": "XLM",
                    "object_counts": {},
                    "nft_count": 0,
                    "trustlines": [],
                }
            except Exception as e:
                return {
                    "success": False,
                    "error": f"Errore get_account_info XLM: {e}"
                }

        return {
            "success": False,
            "error": f"Crypto non supportata: {crypto}"
        }

    def _handle_get_history(self, payload: Dict) -> Dict:
        address = payload.get("address")
        crypto = payload.get("crypto", "XRP")
        network = payload.get("network", "mainnet")
        limit = payload.get("limit", 10)
        
        if not address:
            return {"error": "Indirizzo mancante"}
        
        try:
            if crypto == "XRP":
                from xrpl.models.requests import AccountTx
                from xrpl.models.response import ResponseStatus
                from xrpl.clients import JsonRpcClient
                
                urls = {
                    "mainnet": "https://s1.ripple.com:51234/",
                    "testnet": "https://s.altnet.rippletest.net:51234/",
                    "devnet": "https://s.devnet.rippletest.net:51234/"
                }
                client = JsonRpcClient(urls.get(network, urls["mainnet"]))
                request = AccountTx(
                    account=address,
                    ledger_index_min=-1,
                    ledger_index_max=-1,
                    limit=limit,
                    forward=False
                )
                response = client.request(request)
                
                if response.status != ResponseStatus.SUCCESS:
                    return {"error": str(response.status)}
                
                transactions = response.result.get("transactions", [])
                return {
                    "transactions": transactions,
                    "count": len(transactions)
                }
            
            elif crypto == "XLM":
                try:
                    import requests
                    if network == "mainnet":
                        horizon = "https://horizon.stellar.org"
                    else:
                        horizon = "https://horizon-testnet.stellar.org"
                    
                    url = f"{horizon}/accounts/{address}/transactions?limit={limit}&order=desc"
                    response = requests.get(url, timeout=60)
                    
                    if response.status_code != 200:
                        return {"error": f"Horizon error: {response.status_code}"}
                    
                    data = response.json()
                    transactions = data.get('_embedded', {}).get('records', [])
                    
                    # 🔥 ARRICCHISCI OGNI TRANSAZIONE CON LE OPERATIONS
                    enriched = []
                    for tx in transactions:
                        hash_val = tx.get('hash')
                        if not hash_val:
                            enriched.append(tx)
                            continue
                        
                        # Prendi le operations per questa transazione
                        ops_url = f"{horizon}/transactions/{hash_val}/operations"
                        try:
                            ops_response = requests.get(ops_url, timeout=5)
                            if ops_response.status_code == 200:
                                ops_data = ops_response.json()
                                ops = ops_data.get('_embedded', {}).get('records', [])
                                # Arricchisci la transazione con le operations e i campi utili
                                enriched_tx = {
                                    "created_at": tx.get('created_at', ''),
                                    "type": tx.get('type', 'payment'),
                                    "hash": tx.get('hash', ''),
                                    "memo": tx.get('memo', ''),
                                    "fee_charged": tx.get('fee_charged', 0),
                                    "successful": tx.get('successful', True),
                                    "_embedded": {"records": ops}
                                }
                                # Estrai from, to, amount dalla prima operation se presente
                                if ops:
                                    op = ops[0]
                                    if op.get('type') == 'payment':
                                        enriched_tx["from"] = op.get('from', '')
                                        enriched_tx["to"] = op.get('to', '')
                                        enriched_tx["amount"] = float(op.get('amount', 0))
                                        enriched_tx["asset_type"] = op.get('asset_type', 'native')
                                        if enriched_tx["asset_type"] != 'native':
                                            enriched_tx["asset_code"] = op.get('asset_code', 'XLM')
                                    elif op.get('type') == 'create_account':
                                        enriched_tx["from"] = op.get('funder', '')
                                        enriched_tx["to"] = op.get('account', '')
                                        enriched_tx["amount"] = float(op.get('starting_balance', 0))
                                    # altri tipi di operazioni...
                                enriched.append(enriched_tx)
                            else:
                                # Se fallisce, inserisci la transazione senza operations
                                enriched.append(tx)
                        except Exception as e:
                            # In caso di errore, inserisci la transazione senza operations
                            enriched.append(tx)
                    
                    return {
                        "transactions": enriched,
                        "count": len(enriched)
                    }
                except ImportError:
                    return {"error": "Requests non disponibile"}
            
            return {"error": f"Crypto non supportata: {crypto}"}
            
        except Exception as e:
            return {"error": str(e)}

    def _handle_get_trustlines(self, payload: Dict) -> Dict:
        address = payload.get("address")
        crypto = payload.get("crypto", "XRP")
        network = payload.get("network", "mainnet")
        
        if not address:
            return {"error": "Indirizzo mancante"}
        
        try:
            if crypto == "XRP":
                from xrpl.models.requests import AccountLines
                from xrpl.clients import JsonRpcClient
                
                urls = {
                    "mainnet": "https://s1.ripple.com:51234/",
                    "testnet": "https://s.altnet.rippletest.net:51234/",
                    "devnet": "https://s.devnet.rippletest.net:51234/"
                }
                client = JsonRpcClient(urls.get(network, urls["mainnet"]))
                request = AccountLines(account=address, limit=200)
                response = client.request(request)
                lines = response.result.get("lines", [])
                
                return {
                    "trustlines": lines,
                    "count": len(lines)
                }
            
            elif crypto == "XLM":
                try:
                    from stellar_sdk import Server
                    
                    if network == "mainnet":
                        server = Server("https://horizon.stellar.org")
                    else:
                        server = Server("https://horizon-testnet.stellar.org")
                    
                    account = server.accounts().account_id(address).call()
                    trustlines = []
                    for balance in account.get('balances', []):
                        if balance['asset_type'] != 'native':
                            trustlines.append({
                                "asset_code": balance.get('asset_code', ''),
                                "asset_issuer": balance.get('asset_issuer', ''),
                                "balance": float(balance.get('balance', 0)),
                                "limit": float(balance.get('limit', 0)),
                                "is_active": True,
                                "network": "Stellar"
                            })
                    
                    return {
                        "trustlines": trustlines,
                        "count": len(trustlines)
                    }
                except ImportError:
                    return {"error": "Stellar SDK non disponibile"}
            
            return {"error": f"Crypto non supportata: {crypto}"}
        
        except Exception as e:
            return {"error": str(e)}
    
    def _handle_submit_transaction(self, payload: Dict) -> Dict:
        tx_blob = payload.get("tx_blob")
        network = payload.get("network", "mainnet")

        if not tx_blob:
            return {"error": "tx_blob mancante"}

        try:
            from xrpl.models.requests import SubmitOnly
            from xrpl.models.response import ResponseStatus
            from xrpl.clients import JsonRpcClient

            urls = {
                "mainnet": "https://s1.ripple.com:51234/",
                "testnet": "https://s.altnet.rippletest.net:51234/",
                "devnet": "https://s.devnet.rippletest.net:51234/"
            }
            client = JsonRpcClient(urls.get(network, urls["mainnet"]))

            submit_request = SubmitOnly(tx_blob=tx_blob)
            response = client.request(submit_request)

            if response.status != ResponseStatus.SUCCESS:
                return {"error": str(response.result)}

            # ✅ L'hash è DENTRO tx_json, non al livello radice
            tx_json = response.result.get("tx_json", {})
            tx_hash = tx_json.get("hash", "unknown")
            result_code = response.result.get(
                "engine_result",
                response.result.get("meta", {}).get("TransactionResult", "unknown")
            )
            ledger_index = response.result.get("ledger_index", 0)

            print(f"✅ Transazione inviata! Hash: {tx_hash}")
            return {
                "hash": tx_hash,
                "result_code": result_code,
                "ledger": ledger_index
            }
        except Exception as e:
            return {"error": str(e)}
    
    def _handle_set_no_ripple(self, payload: Dict) -> Dict:
        """Il client deve firmare localmente e inviare il blob"""
        return self._handle_trustline_with_local_sign(payload, "set_no_ripple")
    
    def _handle_clear_no_ripple(self, payload: Dict) -> Dict:
        return self._handle_trustline_with_local_sign(payload, "clear_no_ripple")
    
    def _handle_freeze_trustline(self, payload: Dict) -> Dict:
        return self._handle_trustline_with_local_sign(payload, "freeze_trustline")
    
    def _handle_unfreeze_trustline(self, payload: Dict) -> Dict:
        return self._handle_trustline_with_local_sign(payload, "unfreeze_trustline")
    
    def _handle_authorize_trustline(self, payload: Dict) -> Dict:
        return self._handle_trustline_with_local_sign(payload, "authorize_trustline")
    
    def _handle_unauthorize_trustline(self, payload: Dict) -> Dict:
        return self._handle_trustline_with_local_sign(payload, "unauthorize_trustline")
    
    def _handle_modify_trustline_limit(self, payload: Dict) -> Dict:
        return self._handle_trustline_with_local_sign(payload, "modify_trustline_limit")
    
    def _handle_check_trustline_status(self, payload: Dict) -> Dict:
        address = payload.get("address")
        asset = payload.get("asset")
        issuer = payload.get("issuer")
        network = payload.get("network", "mainnet")
        
        if not address or not asset:
            return {"error": "Parametri mancanti"}
        
        try:
            from xrpl.models.requests import AccountLines
            from xrpl.clients import JsonRpcClient
            
            urls = {
                "mainnet": "https://s1.ripple.com:51234/",
                "testnet": "https://s.altnet.rippletest.net:51234/",
                "devnet": "https://s.devnet.rippletest.net:51234/"
            }
            client = JsonRpcClient(urls.get(network, urls["mainnet"]))
            request = AccountLines(account=address, limit=200)
            response = client.request(request)
            lines = response.result.get("lines", [])
            
            for line in lines:
                if line.get("currency") == asset and (issuer is None or line.get("account") == issuer):
                    return {
                        "found": True,
                        "asset": asset,
                        "issuer": line.get("account"),
                        "balance": float(line.get("balance", 0)),
                        "limit": float(line.get("limit", 0)),
                        "limit_peer": float(line.get("limit_peer", 0)),
                        "authorized": line.get("authorized", False),
                        "peer_authorized": line.get("peer_authorized", False),
                        "no_ripple": line.get("no_ripple", False),
                        "freeze": line.get("freeze", False)
                    }
            
            return {"found": False, "error": "Trustline non trovata"}
        
        except Exception as e:
            return {"error": str(e)}
    
    def _handle_allow_trust_issuer(self, payload: Dict) -> Dict:
        return self._handle_trustline_with_local_sign(payload, "allow_trust_issuer")
    
    def _handle_revoke_trust_issuer(self, payload: Dict) -> Dict:
        return self._handle_trustline_with_local_sign(payload, "revoke_trust_issuer")
    
    def _handle_set_issuer_flag(self, payload: Dict) -> Dict:
        return self._handle_trustline_with_local_sign(payload, "set_issuer_flag")
    
    def _handle_get_issuer_flags(self, payload: Dict) -> Dict:
        address = payload.get("address")
        network = payload.get("network", "mainnet")
        
        if not address:
            return {"error": "Indirizzo mancante"}
        
        try:
            from xrpl.models.requests import AccountInfo
            from xrpl.clients import JsonRpcClient
            
            urls = {
                "mainnet": "https://s1.ripple.com:51234/",
                "testnet": "https://s.altnet.rippletest.net:51234/",
                "devnet": "https://s.devnet.rippletest.net:51234/"
            }
            client = JsonRpcClient(urls.get(network, urls["mainnet"]))
            request = AccountInfo(account=address, ledger_index="validated")
            response = client.request(request)
            account_data = response.result.get("account_data", {})
            flags = account_data.get("Flags", 0)
            
            return {
                "flags_raw": flags,
                "RequireAuth": bool(flags & 0x00010000),
                "RequireDest": bool(flags & 0x00020000),
                "DisallowXRP": bool(flags & 0x00080000),
                "GlobalFreeze": bool(flags & 0x00400000),
                "NoFreeze": bool(flags & 0x00200000)
            }
        
        except Exception as e:
            return {"error": str(e)}
    
    def _handle_trustline_with_local_sign(self, payload: Dict, operation: str) -> Dict:
        """
        Per operazioni trustline che richiedono firma:
        Il client DEVE firmare localmente e inviare il tx_blob
        """
        tx_blob = payload.get("tx_blob")
        network = payload.get("network", "mainnet")
        
        if not tx_blob:
            return {
                "error": f"Operazione {operation} richiede firma locale. Inviare tx_blob firmato."
            }
        
        # Se abbiamo il tx_blob, usiamo submit_transaction
        return self._handle_submit_transaction({
            "tx_blob": tx_blob,
            "network": network
        })


class ReticulumManager:
    _instance = None
    _reticulum = None
    _handler_gateway = None
    _handler_wallet = None
    _server_handler = None

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self, config_path: Optional[Path] = None):
        if hasattr(self, '_initialized'):
            return
        self._initialized = True
        
        if config_path is None:
            config_path = app_config_path()
        self.config = ReticulumConfig(config_path)
        
        self.identity = None
        self.gateway_address = None
        self.wallet_address = None
        self.gateway_dest = None
        self.is_gateway = False
        self._announce_thread = None
        self._pid = None
        self._started_at = None
        self.metrics = None
        self._ledger_cache = {
            "data": None,
            "last_check": 0
        }
        
        self._load_identity()
        self._calculate_addresses()
        print(f"✅ ReticulumManager inizializzato")
        print(f"   Gateway Address: {self.gateway_address}")
        print(f"   Wallet Address:  {self.wallet_address}")
        print(f"   Internet: {'ON' if self.config.use_internet else 'OFF'}")

    def _load_identity(self):
        if self.config.identity_file.exists():
            self.identity = Identity.from_file(str(self.config.identity_file))
            print(f"✅ Identità caricata da {self.config.identity_file}")
        else:
            self.identity = Identity()
            self.identity.to_file(str(self.config.identity_file))
            print(f"✅ Nuova identità creata: {self.config.identity_file}")

    def _calculate_addresses(self):
        if not self.identity:
            return
        self.gateway_address = Destination.hash(
            self.identity,
            "rns", "rec", "gateway"
        ).hex()
        self.wallet_address = Destination.hash(
            self.identity,
            "rns", "rec", "wallet"
        ).hex()

    def check_ledger(self) -> bool:
        try:
            socket.create_connection(("8.8.8.8", 53), timeout=3)
            return True
        except:
            return False

    def check_ledger_full(self) -> Dict[str, Any]:
        if not self.config.use_internet:
            return {
                "has_internet": False,
                "xrp": {"reachable": False, "latency_ms": None},
                "stellar": {"reachable": False, "latency_ms": None},
                "timestamp": int(time.time())
            }
        
        timeout = self.config.ledger_timeout_seconds
        result = {
            "has_internet": True,
            "xrp": {"reachable": False, "latency_ms": None},
            "stellar": {"reachable": False, "latency_ms": None},
            "timestamp": int(time.time())
        }
        
        try:
            start = time.time()
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(timeout)
            sock.connect(("s1.ripple.com", 51234))
            latency = (time.time() - start) * 1000
            result["xrp"]["reachable"] = True
            result["xrp"]["latency_ms"] = round(latency, 2)
            sock.close()
        except:
            try:
                start = time.time()
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(timeout)
                sock.connect(("s.altnet.rippletest.net", 51234))
                latency = (time.time() - start) * 1000
                result["xrp"]["reachable"] = True
                result["xrp"]["latency_ms"] = round(latency, 2)
                sock.close()
            except:
                pass
        
        try:
            start = time.time()
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(timeout)
            sock.connect(("horizon.stellar.org", 443))
            latency = (time.time() - start) * 1000
            result["stellar"]["reachable"] = True
            result["stellar"]["latency_ms"] = round(latency, 2)
            sock.close()
        except:
            try:
                start = time.time()
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(timeout)
                sock.connect(("horizon-testnet.stellar.org", 443))
                latency = (time.time() - start) * 1000
                result["stellar"]["reachable"] = True
                result["stellar"]["latency_ms"] = round(latency, 2)
                sock.close()
            except:
                pass
        
        result["has_internet"] = result["xrp"]["reachable"] or result["stellar"]["reachable"]
        return result

    def get_ledger_status(self) -> Dict[str, Any]:
        now = int(time.time())
        interval = self.config.ledger_check_interval
        
        if (now - self._ledger_cache["last_check"]) > interval:
            self._ledger_cache["data"] = self.check_ledger_full()
            self._ledger_cache["last_check"] = now
        
        return self._ledger_cache["data"]

    def set_metrics(self, metrics):
        self.metrics = metrics
        print("📡 Metrics impostate")

    @staticmethod
    def _rns_configdir():
        """Directory di configurazione RNS.

        Su Android ``HOME`` non e' scrivibile (/data), quindi si usa la
        directory privata dell'app.
        """
        import os as _os

        private = _os.environ.get("ANDROID_PRIVATE") or _os.environ.get("ANDROID_APP_PATH")
        if not private:
            return None
        path = _os.path.join(private, ".reticulum")
        try:
            _os.makedirs(path, exist_ok=True)
        except OSError:
            return None
        return path

    def init(self):
        if ReticulumManager._reticulum is not None:
            print("📡 Reticulum già in esecuzione")
            return
        
        _configdir = self._rns_configdir()
        if _configdir:
            ReticulumManager._reticulum = Reticulum(configdir=_configdir)
        else:
            ReticulumManager._reticulum = Reticulum()
        print("📡 Reticulum avviato")
        
        ReticulumManager._handler_gateway = AnnounceHandler("rns.rec.gateway")
        Transport.register_announce_handler(ReticulumManager._handler_gateway)
        print("📡 Handler gateway registrato per rns.rec.gateway")
        
        ReticulumManager._handler_wallet = AnnounceHandler("rns.rec.wallet")
        Transport.register_announce_handler(ReticulumManager._handler_wallet)
        print("📡 Handler wallet registrato per rns.rec.wallet")
        
        print("📡 Gateway in attesa di avvio. Usa 'Avvia gateway'.")

    def restart(self) -> bool:
        """Riavvia lo stack RNS rileggendo la config delle interfacce.

        RNS e' un singleton: per applicare una config modificata (es. RNode BLE)
        serve chiudere l'istanza corrente, azzerare lo stato statico e
        reinizializzare. Tutto in best-effort: se fallisce si torna False e
        l'interfaccia suggerisce di riavviare l'app.
        """
        was_gateway = bool(self.is_gateway)
        try:
            if self.is_gateway:
                self.stop_gateway()
        except Exception as e:
            print(f"⚠️ restart: stop gateway: {e}")

        for handler_name in ('_handler_gateway', '_handler_wallet'):
            handler = getattr(ReticulumManager, handler_name, None)
            if handler is None:
                continue
            try:
                Transport.deregister_announce_handler(handler)
            except Exception as e:
                print(f"⚠️ restart: dereg handler: {e}")
            setattr(ReticulumManager, handler_name, None)

        try:
            if ReticulumManager._server_handler is not None:
                ReticulumManager._server_handler.stop()
        except Exception as e:
            print(f"⚠️ restart: stop server: {e}")
        ReticulumManager._server_handler = None

        try:
            Transport.detach_interfaces()
        except Exception as e:
            print(f"⚠️ restart: detach interfaces: {e}")
        try:
            RNS.Reticulum.exit_handler()
        except Exception as e:
            print(f"⚠️ restart: exit handler: {e}")

        # Azzera lo stato statico per consentire la reinizializzazione
        try:
            RNS.Reticulum._Reticulum__instance = None
            RNS.Reticulum._Reticulum__interface_detach_ran = False
        except Exception as e:
            print(f"⚠️ restart: reset singleton: {e}")
        try:
            Transport.interfaces = []
        except Exception:
            pass

        ReticulumManager._reticulum = None
        try:
            self.init()
        except Exception as e:
            print(f"⚠️ restart: init: {e}")
            ReticulumManager._reticulum = None
            return False

        if was_gateway:
            try:
                threading.Thread(target=self.start_gateway,
                                 kwargs={'blocking': False}, daemon=True).start()
            except Exception as e:
                print(f"⚠️ restart: riavvio gateway: {e}")
        print("📡 Reticulum riavviato con la nuova config")
        return True


    def _announce_app_data(self) -> bytes:
        """Nome del gateway come app_data: viaggia in chiaro in OGNI annuncio.

        set_default_app_data() fa si' che il nome sia presente anche negli
        announce generati da RNS (es. path response), che altrimenti partirebbero
        senza payload azzerando il nome memorizzato nei peer.
        """
        name = (self.config.gateway_name or "Gateway").strip() or "Gateway"
        data = name.encode("utf-8")
        try:
            if self.gateway_dest:
                self.gateway_dest.set_default_app_data(data)
        except Exception as e:
            print(f"⚠️ Impossibile impostare default_app_data: {e}")
        return data

    def _announce_loop(self):
        while self.is_gateway:
            time.sleep(self.config.announce_interval)
            if self.is_gateway and self.gateway_dest:
                try:
                    self.gateway_dest.announce(app_data=self._announce_app_data())
                    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 📢 Gateway annunciato: {self.config.gateway_name}")
                except Exception as e:
                    print(f"⚠️ Errore announce: {e}")

    def stop_gateway(self):
        self.is_gateway = False
        if self._announce_thread:
            self._announce_thread.join(timeout=2)
        self._pid = None
        self._started_at = None
        
        # 🔥 DEREGISTRA IL DESTINATION
        if self.gateway_dest:
            try:
                RNS.Transport.deregister_destination(self.gateway_dest)
                print("✅ Destination deregistrato")
            except Exception as e:
                print(f"⚠️ Errore deregistrazione: {e}")
            self.gateway_dest = None
        
        if ReticulumManager._server_handler:
            try:
                ReticulumManager._server_handler.stop()
            except Exception as e:
                print(f"⚠️ Errore fermo server: {e}")
            ReticulumManager._server_handler = None
        
        print("✅ Gateway fermato")

    def start_gateway(self, blocking: bool = True):
        if self.is_gateway:
            print("⚠️ Gateway già avviato")
            return
        
        if ReticulumManager._reticulum is None:
            self.init()
        
        if ReticulumManager._server_handler:
            try:
                ReticulumManager._server_handler.stop()
            except Exception as e:
                print(f"⚠️ Errore fermo server precedente: {e}")
            ReticulumManager._server_handler = None
        
        # 🔥 SE IL DESTINATION ESISTE GIÀ, LO RIUTILIZZO
        if self.gateway_dest is not None:
            print("ℹ️ Destination già esistente, lo riutilizzo")
        else:
            try:
                self.gateway_dest = Destination(
                    self.identity,
                    Destination.IN,
                    Destination.SINGLE,
                    "rns", "rec", "gateway"
                )
            except KeyError:
                print("⚠️ Destination già registrato, lo recupero...")
                # Cerca il destination esistente
                for dest in RNS.Transport.destinations:
                    if (hasattr(dest, 'aspect') and dest.aspect == "rns.rec.gateway" and 
                        hasattr(dest, 'identity') and dest.identity == self.identity):
                        self.gateway_dest = dest
                        print("✅ Destination recuperato")
                        break
                if self.gateway_dest is None:
                    raise
        
        self.gateway_dest.set_packet_callback(self._handle_packet)
        
        if self.metrics:
            ReticulumManager._server_handler = GatewayServerHandler(
                self.identity, 
                self.metrics, 
                self.gateway_dest,
                gateway_id=self.gateway_address
            )
            ReticulumManager._server_handler.start()
            self.metrics.set_use_tor(self.config.use_tor)
        else:
            print("⚠️ Metrics non disponibile, server /info non avviato")
        
        announce_data = self._announce_app_data()
        self.gateway_dest.announce(app_data=announce_data)
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 📢 Annuncio inviato: {self.config.gateway_name}")
        
        self.is_gateway = True
        self._pid = os.getpid()
        self._started_at = int(time.time())
        
        self._announce_thread = threading.Thread(target=self._announce_loop, daemon=True)
        self._announce_thread.start()
        
        print(f"✅ Gateway avviato")
        print(f"   Aspect: rns.rec.gateway")
        print(f"   Gateway ID: {self.gateway_address}")
        print(f"   Nome: {self.config.gateway_name}")
        print(f"   Internet: {'ON' if self.config.use_internet else 'OFF'}")
        print(f"   TOR: {'ON' if self.config.use_tor else 'OFF'}")
        
        if blocking:
            print("\n🔄 In esecuzione. Premi Ctrl+C per fermare.")
            try:
                while True:
                    time.sleep(1)
            except KeyboardInterrupt:
                print("\n🛑 Interrotto...")
                self.stop_gateway()

    def _handle_packet(self, message, packet):
        """Gestisce pacchetti che arrivano DIRETTAMENTE al gateway_dest (senza link)"""
        try:
            if not message:
                return
            
            if hasattr(packet, 'link') and packet.link is not None:
                print("📥 Pacchetto via link (gestito da GatewayServerHandler)")
                return
            
            try:
                if isinstance(message, bytes):
                    message_str = message.decode('utf-8', errors='ignore')
                elif isinstance(message, str):
                    message_str = message
                else:
                    return
                
                data = json.loads(message_str)
                if isinstance(data, dict):
                    print(f"📥 Pacchetto senza link: {data.get('type', 'unknown')}")
            except:
                print("📥 Pacchetto senza link (non JSON)")
            
        except Exception as e:
            print(f"⚠️ Errore: {e}")
        finally:
            if packet and hasattr(packet, 'link') and packet.link:
                try:
                    if packet.link.is_established():
                        packet.link.teardown()
                except:
                    pass

    def update_gateway_announce_name(self, gateway_id: str, name: str) -> bool:
        """Propaga nella cache annunci un nome appreso via info_response."""
        handler = ReticulumManager._handler_gateway
        if handler is None or not getattr(handler, 'sqlite_cache', None):
            return False
        try:
            return handler.sqlite_cache.update_gateway_name(gateway_id, name)
        except Exception as e:
            print(f"⚠️ update_gateway_announce_name: {e}")
            return False

    def discover_gateways(self) -> List[Dict]:
        print("🔍 Cerco gateway su Reticulum...")
        if ReticulumManager._handler_gateway is None:
            print("   ⚠️ Handler gateway non inizializzato")
            return []
        
        discover_since = getattr(self.config, 'discover_since_seconds', 86400)
        since = int(time.time()) - discover_since
        
        gateways = ReticulumManager._handler_gateway.sqlite_cache.get_gateway_announces(
            limit=100, 
            since=since
        )
        
        if gateways:
            my_id = self.gateway_address
            gateways = [g for g in gateways if g.get('gateway_id') != my_id]

            # Arricchisce il nome con quello appreso dagli info_response (metrics)
            try:
                name_map = {
                    p.get('gateway_id'): p.get('name')
                    for p in (self.metrics.get_all_peers() or [])
                    if p.get('name')
                }
            except Exception:
                name_map = {}
            for gw in gateways:
                if not gw.get('name') or str(gw.get('name')).strip().upper() == 'UNKNOWN':
                    learned = name_map.get(gw.get('gateway_id'))
                    if learned:
                        gw['name'] = learned
            print(f"   Trovati {len(gateways)} gateway (escluso se stesso)")
            for gw in gateways:
                parts = []
                if gw.get('hops') is not None:
                    parts.append(f"Hops:{gw.get('hops')}")
                if gw.get('rssi') is not None:
                    parts.append(f"RSSI:{gw.get('rssi')}dBm")
                if gw.get('snr') is not None:
                    parts.append(f"SNR:{gw.get('snr')}dB")
                if gw.get('quality') is not None:
                    parts.append(f"Q:{gw.get('quality')}%")
                
                print(f"      - {gw.get('name') or 'Sconosciuto'}) ({gw.get('gateway_id')}) {' '.join(parts)}")
        else:
            print(f"   ⚠️ Nessun gateway trovato nella cache (ultimi {discover_since//3600} ore)")
        
        return gateways

    def discover_wallets(self) -> List[Dict]:
        print("🔍 Cerco wallet su Reticulum...")
        if ReticulumManager._handler_wallet is None:
            print("   ⚠️ Handler wallet non inizializzato")
            return []
        
        since = int(time.time()) - 60
        wallets = ReticulumManager._handler_wallet.sqlite_cache.get_wallet_announces(limit=100, since=since)
        
        if wallets:
            print(f"   Trovati {len(wallets)} wallet")
            for w in wallets:
                parts = []
                if w.get('hops') is not None:
                    parts.append(f"Hops:{w.get('hops')}")
                if w.get('rssi') is not None:
                    parts.append(f"RSSI:{w.get('rssi')}dBm")
                if w.get('snr') is not None:
                    parts.append(f"SNR:{w.get('snr')}dB")
                
                print(f"      - {w.get('name', 'Sconosciuto')} ({w.get('wallet_id')}) {' '.join(parts)}")
        else:
            print("   ⚠️ Nessun wallet trovato nella cache (ultimi 60s)")
        
        return wallets

    def send_transaction_via_reticulum(self, gateway_id: str, tx_data: Dict) -> Dict:
        try:
            dest_hash = bytes.fromhex(gateway_id)
            packet = Packet(dest_hash, json.dumps(tx_data).encode())
            packet.send()
            return {"success": True, "status": "sent", "hash": gateway_id}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def get_status(self) -> Dict:
        announces = 0
        gateway_count = 0
        wallet_count = 0
        
        if ReticulumManager._handler_gateway:
            with ReticulumManager._handler_gateway.lock:
                gateway_count = ReticulumManager._handler_gateway.sqlite_cache.count_gateway_announces()
                announces += ReticulumManager._handler_gateway.count
        
        if ReticulumManager._handler_wallet:
            with ReticulumManager._handler_wallet.lock:
                wallet_count = ReticulumManager._handler_wallet.sqlite_cache.count_wallet_announces()
                announces += ReticulumManager._handler_wallet.count
        
        ledger_status = self.get_ledger_status()
        
        return {
            "running": ReticulumManager._reticulum is not None,
            "is_gateway": self.is_gateway,
            "gateway_running": self.is_gateway,
            "gateway_address": self.gateway_address,
            "wallet_address": self.wallet_address,
            "gateway_name": self.config.gateway_name,
            "wallet_name": self.config.wallet_name,
            "aspect": self.config.full_aspect,
            "announces_received": announces,
            "gateway_count": gateway_count,
            "wallet_count": wallet_count,
            "pid": self._pid,
            "started_at": self._started_at,
            "use_internet": self.config.use_internet,
            "use_tor": self.config.use_tor,
            "has_internet": ledger_status.get("has_internet", False),
            "xrp_reachable": ledger_status.get("xrp", {}).get("reachable", False),
            "xrp_latency_ms": ledger_status.get("xrp", {}).get("latency_ms"),
            "stellar_reachable": ledger_status.get("stellar", {}).get("reachable", False),
            "stellar_latency_ms": ledger_status.get("stellar", {}).get("latency_ms")
        }


if __name__ == "__main__":
    manager = ReticulumManager()
    manager.init()
    manager.start_gateway()
    
    print("\n🔄 In esecuzione. Premi Ctrl+C per fermare.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n🛑 Fermando...")
        manager.stop_gateway()