"""
Reticulum View - Gestione Reticulum con lista cliccabile e dettagli
"""

import json
import time
from PySide6.QtWidgets import *
from PySide6.QtCore import *
from PySide6.QtGui import *

from .base_view import ListViewWithDetail
from .translations import get_translation


class ReticulumView(ListViewWithDetail):
    def __init__(self, main_window):
        self.main = main_window
        self.language = getattr(main_window, 'current_language', 'it')
        super().__init__()
        self.setup_controls()
        
        self.output_list = QListWidget()
        self.output_list.setObjectName("output_list")
        self.output_list.setFont(QFont("Courier New", 10))
        self.output_list.itemClicked.connect(self.on_output_item_clicked)
        self.output_layout.addWidget(self.output_list)
        
        self.output(f"▶ PAX WALLET - {self.tr('reticulum_management')}")
        self.output(f"▶ {self.tr('use_buttons_above')}")
        self.update_status()

    def tr(self, key):
        """Restituisce la stringa tradotta per la lingua corrente."""
        return get_translation(self.language, key)

    def _format_time_ago(self, timestamp):
        """Versione localizzata di format_time_ago."""
        if not timestamp:
            return self.tr("time_never")
        diff = int(time.time()) - timestamp
        if diff < 60:
            return self.tr("time_just_now")
        elif diff < 3600:
            mins = diff // 60
            return self.tr("time_minutes_ago").format(n=mins)
        elif diff < 86400:
            hours = diff // 3600
            return self.tr("time_hours_ago").format(n=hours)
        elif diff < 604800:
            days = diff // 86400
            return self.tr("time_days_ago").format(n=days)
        else:
            weeks = diff // 604800
            return self.tr("time_weeks_ago").format(n=weeks)

    def update_language(self, language):
        """Aggiorna i testi della vista senza toccare la grafica."""
        self.language = language
        
        # Aggiorna titolo e gruppo
        self.title_label.setText(self.tr("reticulum"))
        self.status_group.setTitle(self.tr("gateway_status"))
        
        # Aggiorna etichette del form di stato
        self.name_caption.setText(self.tr("name") + ":")
        self.status_caption.setText(self.tr("status") + ":")
        self.peers_caption.setText(self.tr("peers") + ":")
        self.tor_caption.setText(self.tr("tor") + ":")
        self.internet_caption.setText(self.tr("internet") + ":")
        
        # Aggiorna bottoni
        self.start_btn.setText(self.tr("start_gateway"))
        self.stop_btn.setText(self.tr("stop_gateway"))
        self.discover_gw_btn.setText(self.tr("discover_gateways"))
        self.discover_w_btn.setText(self.tr("discover_wallets"))
        self.test_btn.setText(self.tr("test_gateways"))
        self.best_btn.setText(self.tr("best_gateway"))
        self.metrics_btn.setText(self.tr("peer_metrics"))
        self.request_btn.setText(self.tr("request_info"))
        self.remove_btn.setText(self.tr("remove_gateway"))
        
        # Aggiorna lo stato (usa la nuova lingua)
        self.update_status()
        
        # Se la lista contiene solo i messaggi iniziali, aggiornali
        if self.output_list.count() == 2:
            first = self.output_list.item(0).text()
            second = self.output_list.item(1).text()
            if first.startswith("▶ PAX WALLET") and second.startswith("▶"):
                self.clear_output()
                self.output(f"▶ PAX WALLET - {self.tr('reticulum_management')}")
                self.output(f"▶ {self.tr('use_buttons_above')}")
        
        super().update_language(language)

    def setup_controls(self):
        layout = self.controls_layout

        self.title_label = QLabel(self.tr("reticulum"))
        self.title_label.setObjectName("view_title")
        layout.addWidget(self.title_label)

        self.status_group = QGroupBox(self.tr("gateway_status"))
        status_layout = QFormLayout(self.status_group)
        
        self.name_label = QLabel("N/A")
        self.status_label = QLabel("?")
        self.peers_label = QLabel("?")
        self.tor_label = QLabel("?")
        self.internet_label = QLabel("?")
        
        self.name_caption = QLabel(self.tr("name") + ":")
        self.status_caption = QLabel(self.tr("status") + ":")
        self.peers_caption = QLabel(self.tr("peers") + ":")
        self.tor_caption = QLabel(self.tr("tor") + ":")
        self.internet_caption = QLabel(self.tr("internet") + ":")
        
        status_layout.addRow(self.name_caption, self.name_label)
        status_layout.addRow(self.status_caption, self.status_label)
        status_layout.addRow(self.peers_caption, self.peers_label)
        status_layout.addRow(self.tor_caption, self.tor_label)
        status_layout.addRow(self.internet_caption, self.internet_label)
        layout.addWidget(self.status_group)

        row1 = QHBoxLayout()
        self.start_btn = QPushButton(self.tr("start_gateway"))
        self.start_btn.clicked.connect(self.start_gateway)
        self.stop_btn = QPushButton(self.tr("stop_gateway"))
        self.stop_btn.clicked.connect(self.stop_gateway)
        row1.addWidget(self.start_btn)
        row1.addWidget(self.stop_btn)
        layout.addLayout(row1)

        row2 = QHBoxLayout()
        self.discover_gw_btn = QPushButton(self.tr("discover_gateways"))
        self.discover_gw_btn.clicked.connect(self.discover_gateways)
        self.discover_w_btn = QPushButton(self.tr("discover_wallets"))
        self.discover_w_btn.clicked.connect(self.discover_wallets)
        row2.addWidget(self.discover_gw_btn)
        row2.addWidget(self.discover_w_btn)
        layout.addLayout(row2)

        row3 = QHBoxLayout()
        self.test_btn = QPushButton(self.tr("test_gateways"))
        self.test_btn.clicked.connect(self.test_all_gateways)
        self.best_btn = QPushButton(self.tr("best_gateway"))
        self.best_btn.clicked.connect(self.best_gateway)
        self.metrics_btn = QPushButton(self.tr("peer_metrics"))
        self.metrics_btn.clicked.connect(self.peer_metrics)
        row3.addWidget(self.test_btn)
        row3.addWidget(self.best_btn)
        row3.addWidget(self.metrics_btn)
        layout.addLayout(row3)

        row4 = QHBoxLayout()
        self.request_btn = QPushButton(self.tr("request_info"))
        self.request_btn.clicked.connect(self.request_info)
        self.remove_btn = QPushButton(self.tr("remove_gateway"))
        self.remove_btn.clicked.connect(self.remove_gateway)
        row4.addWidget(self.request_btn)
        row4.addWidget(self.remove_btn)
        layout.addLayout(row4)

        self.status_label2 = QLabel()
        self.status_label2.setObjectName("status")
        self.status_label2.setWordWrap(True)
        layout.addWidget(self.status_label2)

    def output(self, text):
        item = QListWidgetItem(text)
        item.setData(Qt.UserRole, None)
        self.output_list.addItem(item)

    def clear_output(self):
        self.output_list.clear()

    def show_status(self, msg, is_error=False):
        if is_error:
            self.status_label2.setText(f"❌ {msg}")
        else:
            self.status_label2.setText(f"✅ {msg}")

    def on_output_item_clicked(self, item):
        data = item.data(Qt.UserRole)
        if not data:
            return

        if data.get("type") == "gateway":
            gw = data.get("data")
            html = f"""
            <b>{self.tr('name')}:</b> {gw.get('name') or 'N/A'}<br>
            <b>{self.tr('gateway_id')}:</b> {gw.get('gateway_id', 'N/A')}<br>
            <b>Hops:</b> {gw.get('hops', '?')}<br>
            <b>{self.tr('rssi')}:</b> {gw.get('rssi', 'N/A')} dBm<br>
            <b>{self.tr('snr')}:</b> {gw.get('snr', 'N/A')} dB<br>
            <b>{self.tr('quality')}:</b> {gw.get('quality', 'N/A')}%<br>
            <b>{self.tr('interface')}:</b> {gw.get('interface', 'N/A')}<br>
            <b>{self.tr('first_seen')}:</b> {self._format_time_ago(gw.get('first_seen', 0))}<br>
            <b>{self.tr('last_seen')}:</b> {self._format_time_ago(gw.get('last_seen', 0))}
            """
            self.set_detail_html(html)

        elif data.get("type") == "peer":
            peer = data.get("data")
            
            xrp_status = "✅" if peer.get('xrp_reachable') else "❌"
            stellar_status = "✅" if peer.get('stellar_reachable') else "❌"
            internet_status = "✅" if peer.get('has_internet') else "❌"
            
            tor_enabled = peer.get('tor_enabled', False)
            tor_reachable = peer.get('tor_reachable', False)
            if tor_enabled and tor_reachable:
                tor_status = self.tr("tor_active_reachable")
            elif tor_enabled:
                tor_status = self.tr("tor_active_not_reachable")
            else:
                tor_status = self.tr("tor_not_active")
            
            xrp_lat = peer.get('xrp_latency_ms')
            xrp_lat_str = f"{xrp_lat:.2f}ms" if xrp_lat is not None else "N/A"
            
            stellar_lat = peer.get('stellar_latency_ms')
            stellar_lat_str = f"{stellar_lat:.2f}ms" if stellar_lat is not None else "N/A"
            
            rtt = peer.get('latency_ms')
            rtt_str = f"{rtt:.2f}ms" if rtt is not None else "N/A"
            
            assets = peer.get('assets', [])
            assets_str = ', '.join(assets) if assets else self.tr("none")
            
            networks = peer.get('networks', [])
            networks_str = ', '.join(networks) if networks else "N/A"
            
            fee = peer.get('fee', '')
            fee_asset = peer.get('fee_asset', '')
            fee_str = f"{fee} {fee_asset}" if fee and fee != 'N/A' and fee != '' else "N/A"
            
            html = f"""
            <b>🏷️ {self.tr('name')}:</b> {peer.get('name', 'N/A')}<br>
            <b>🆔 {self.tr('gateway_id')}:</b> {peer.get('gateway_id', 'N/A')}<br>
            <hr>
            <b>📊 {self.tr('score')}:</b> {peer.get('_score', 0)}<br>
            <b>📈 {self.tr('reliability')}:</b> {peer.get('reliability', 0):.2f}<br>
            <b>⭐ {self.tr('reputation')}:</b> {peer.get('reputation', 50)}<br>
            <b>🔗 Hops:</b> {peer.get('hops', '?')}<br>
            <b>⏱️ {self.tr('rtt_reticulum')}:</b> {rtt_str}<br>
            <hr>
            <b>💎 {self.tr('xrp_reachable')}:</b> {xrp_status} ({xrp_lat_str})<br>
            <b>💎 {self.tr('stellar_reachable')}:</b> {stellar_status} ({stellar_lat_str})<br>
            <b>🌐 {self.tr('internet')}:</b> {internet_status}<br>
            <b>🧅 TOR:</b> {tor_status}<br>
            <hr>
            <b>📦 {self.tr('assets')}:</b> {assets_str}<br>
            <b>🌍 {self.tr('networks')}:</b> {networks_str}<br>
            <b>💰 {self.tr('fee')}:</b> {fee_str}<br>
            <hr>
            <b>🕐 {self.tr('last_seen')}:</b> {self._format_time_ago(peer.get('last_seen', 0))}
            """
            self.set_detail_html(html)

        elif data.get("type") == "wallet":
            w = data.get("data")
            html = f"""
            <b>{self.tr('name')}:</b> {w.get('name', 'N/A')}<br>
            <b>{self.tr('wallet_id')}:</b> {w.get('wallet_id', 'N/A')}<br>
            <b>Hops:</b> {w.get('hops', '?')}<br>
            <b>{self.tr('interface')}:</b> {w.get('interface', 'N/A')}<br>
            <b>{self.tr('last_seen')}:</b> {self._format_time_ago(w.get('last_seen', 0))}
            """
            self.set_detail_html(html)

        else:
            self.set_detail_text(self.tr("no_details_available"))

    def add_gateway_item(self, gw):
        name = gw.get('name') or self.tr("unknown")
        gw_id = gw.get('gateway_id', '?')
        hops = gw.get('hops', '?')
        rssi = gw.get('rssi')
        rssi_str = f" RSSI:{rssi:.1f}dBm" if rssi is not None else ""
        text = f"{name} ({gw_id[:16]}...) Hops:{hops}{rssi_str}"
        item = QListWidgetItem(text)
        item.setData(Qt.UserRole, {"type": "gateway", "data": gw})
        self.output_list.addItem(item)

    def add_peer_item(self, peer):
        name = str((peer.get('name') or 'UNKNOWN'))[:16]
        sc = round(peer.get('_score', 0))
        hops = str(peer.get('hops', '?'))
        rtt = peer.get('latency_ms')
        rtt_str = f"{rtt:.0f}ms" if rtt is not None else "?ms"
        
        xrp = "✅" if peer.get('xrp_reachable') else "❌"
        stellar = "✅" if peer.get('stellar_reachable') else "❌"
        internet = "🌐" if peer.get('has_internet') else "📡"
        
        tor_enabled = peer.get('tor_enabled', False)
        tor_reachable = peer.get('tor_reachable', False)
        tor_str = "🧅✅" if (tor_enabled and tor_reachable) else "🧅❌" if tor_enabled else "—"
        
        assets = peer.get('assets', [])
        assets_str = ', '.join(assets[:3]) if assets else ""
        if len(assets) > 3:
            assets_str += f" +{len(assets)-3}"
        
        text = f"{name} Score:{sc} Hops:{hops} RTT:{rtt_str} XRP:{xrp} Stellar:{stellar} {internet} {tor_str} Assets:{assets_str}"
        item = QListWidgetItem(text)
        item.setData(Qt.UserRole, {"type": "peer", "data": peer})
        self.output_list.addItem(item)

    def add_wallet_item(self, w):
        name = w.get('name') or self.tr("unknown")
        w_id = w.get('wallet_id', '?')
        hops = w.get('hops', '?')
        text = f"{name} ({w_id[:16]}...) Hops:{hops}"
        item = QListWidgetItem(text)
        item.setData(Qt.UserRole, {"type": "wallet", "data": w})
        self.output_list.addItem(item)

    def update_status(self):
        if not self.main.backend:
            return
        try:
            status = self.main.backend.get_gateway_status()
            if status.get("success"):
                s = status.get("status", {})
                self.name_label.setText(s.get("name", "N/A"))
                self.status_label.setText("✅ " + self.tr("active") if s.get("is_gateway") else "❌ " + self.tr("inactive"))
                self.peers_label.setText(str(s.get("gateway_count", 0)))
                
                public_ip = s.get('public_ip', 'N/A')
                use_tor = s.get('use_tor', False)
                internet_on = s.get('internet_on', True)
                
                self.tor_label.setText(f"🧅 ON" if use_tor else f"🧅 OFF")
                
                if internet_on:
                    self.internet_label.setText(f"🌐 ON - IP: {public_ip}")
                else:
                    self.internet_label.setText(f"📡 OFF")
                
                if s.get("is_gateway"):
                    self.start_btn.setEnabled(False)
                    self.stop_btn.setEnabled(True)
                else:
                    self.start_btn.setEnabled(True)
                    self.stop_btn.setEnabled(False)
            else:
                self.output(f"⚠️ {status.get('message', self.tr('error'))}")
        except Exception as e:
            self.output(f"⚠️ {self.tr('error')}: {e}")

    def start_gateway(self):
        self.output(f"⏳ {self.tr('starting_gateway')}")
        result = self.main.backend.start_gateway()
        if result.get("success"):
            self.output(f"✅ {self.tr('gateway_started')}")
            self.show_status(self.tr("gateway_started"))
        else:
            self.output(f"❌ {self.tr('error')}: {result.get('message', self.tr('unknown'))}")
            self.show_status(result.get("message", self.tr("error")), True)
        self.update_status()

    def stop_gateway(self):
        self.output(f"⏳ {self.tr('stopping_gateway')}")
        result = self.main.backend.stop_gateway()
        if result.get("success"):
            self.output(f"✅ {self.tr('gateway_stopped')}")
            self.show_status(self.tr("gateway_stopped"))
        else:
            self.output(f"❌ {self.tr('error')}: {result.get('message', self.tr('unknown'))}")
            self.show_status(result.get("message", self.tr("error")), True)
        self.update_status()

    def discover_gateways(self):
        self.clear_output()
        self.output(f"🔍 {self.tr('searching_gateways')}")
        self.show_status(f"⏳ {self.tr('searching')}")
        
        result = self.main.backend.discover_gateways()
        if result.get("success"):
            gateways = result.get("gateways", [])
            if not gateways:
                self.output(self.tr("no_gateways_found"))
                self.show_status(self.tr("no_gateways_found"))
                return
            self.output(f"{self.tr('found_gateways')} {len(gateways)} {self.tr('gateways')} ({self.tr('gateways_excluding_self')})")
            for gw in gateways:
                self.add_gateway_item(gw)
            self.show_status(f"{self.tr('found_gateways')} {len(gateways)} {self.tr('gateways')}")
        else:
            self.output(f"❌ {self.tr('error')}: {result.get('message', self.tr('unknown'))}")
            self.show_status(result.get("message", self.tr("error")), True)

    def discover_wallets(self):
        self.clear_output()
        self.output(f"🔍 {self.tr('searching_wallets')}")
        self.show_status(f"⏳ {self.tr('searching')}")
        
        result = self.main.backend.discover_wallets()
        if result.get("success"):
            wallets = result.get("wallets", [])
            if not wallets:
                self.output(self.tr("no_wallets_found"))
                self.show_status(self.tr("no_wallets_found"))
                return
            self.output(f"{self.tr('found_wallets')} {len(wallets)} {self.tr('wallets')}:")
            for w in wallets:
                self.add_wallet_item(w)
            self.show_status(f"{self.tr('found_wallets')} {len(wallets)} {self.tr('wallets')}")
        else:
            self.output(f"❌ {self.tr('error')}: {result.get('message', self.tr('unknown'))}")
            self.show_status(result.get("message", self.tr("error")), True)

    def test_all_gateways(self):
        self.clear_output()
        self.output(f"📡 {self.tr('test_gateways')}")
        self.show_status(f"⏳ {self.tr('testing_in_progress')}")
        
        result = self.main.backend.test_all_gateways()
        if result.get("success"):
            results = result.get("results", [])
            self.output(f"✅ {self.tr('test_completed')}: {result.get('successful', 0)}/{result.get('tested', 0)} {self.tr('responses')}")
            if results:
                self.output(self.tr("results") + ":")
                for r in results:
                    stato = r.get('status', 'UNKNOWN')
                    internet = "🌐 SI" if r.get('has_internet') else "📡 NO"
                    tor = r.get('tor_status', '—')
                    text = f"{(r.get('name') or 'UNKNOWN')} - {stato} {self.tr('internet')}:{internet} TOR:{tor} Hops:{r.get('hops', '?')}"
                    item = QListWidgetItem(text)
                    item.setData(Qt.UserRole, {"type": "test_result", "data": r})
                    self.output_list.addItem(item)
            else:
                self.output(self.tr("no_gateways_tested"))
            self.show_status(f"{self.tr('test_completed')}: {result.get('successful', 0)}/{result.get('tested', 0)} {self.tr('responses')}")
        else:
            self.output(f"❌ {self.tr('error')}: {result.get('message', self.tr('unknown'))}")
            self.show_status(result.get("message", self.tr("error")), True)

    def best_gateway(self):
        asset, ok = QInputDialog.getText(self, self.tr("best_gateway"), f"{self.tr('asset')} (es. RLUSD):")
        if not ok or not asset:
            return
        
        self.clear_output()
        self.output(f"🏆 {self.tr('best_gateway_for')} {asset.upper()}")
        self.show_status(f"⏳ {self.tr('searching')}")
        
        result = self.main.backend.get_best_gateway(asset)
        if result.get("success"):
            gw = result.get("gateway", {})
            if gw:
                self.add_gateway_item(gw)
                self.show_status(f"{self.tr('found_gateways')}: {(gw.get('name') or 'UNKNOWN')}")
            else:
                self.output(f"❌ {self.tr('no_gateway_for')} {asset}")
                self.show_status(f"{self.tr('no_gateway_for')} {asset}", True)
        else:
            self.output(f"❌ {self.tr('error')}: {result.get('message', self.tr('unknown'))}")
            self.show_status(result.get("message", self.tr("error")), True)

    def peer_metrics(self):
        self.clear_output()
        self.output(f"📊 {self.tr('peer_metrics')}")
        self.show_status(f"⏳ {self.tr('loading_metrics')}")
        
        result = self.main.backend.get_peer_metrics()
        if result.get("success"):
            peers = result.get("peers", [])
            stats = result.get("stats", {})
            
            if not peers:
                self.output(f"❌ {self.tr('no_peers_found')}")
                self.show_status(self.tr("no_peers_found"))
                return
            
            if self.main.backend.use_tor:
                self.output(self.tr("tor_on_filtered"))
            else:
                self.output(self.tr("tor_off_filtered"))
            
            self.output(f"✅ {self.tr('found_peers')} {len(peers)}")
            self.output("=" * 240)
            self.output(f"{'#':<3} {self.tr('name'):<20} {self.tr('score'):<6} {self.tr('rel'):<6} {'Hops':<5} {self.tr('rtt_short'):<8} {'XRP':<14} {'Stellar':<14} {self.tr('internet'):<9} {self.tr('tor'):<6} {self.tr('assets'):<20} {self.tr('last_seen'):<15}")
            self.output("-" * 240)
            
            for idx, p in enumerate(peers, 1):
                name = str((p.get('name') or 'UNKNOWN'))[:16]
                sc = round(p.get('_score', 0))
                rel = round(p.get('reliability', 0), 2)
                hops = str(p.get('hops', '?'))
                rtt = p.get('latency_ms')
                rtt_str = f"{rtt:.0f}ms" if rtt is not None else "?ms"
                
                xrp_lat = p.get('xrp_latency_ms')
                if p.get('xrp_reachable') and xrp_lat is not None:
                    xrp_str = f"✅{xrp_lat:.0f}ms"
                elif p.get('xrp_reachable'):
                    xrp_str = "✅ OK"
                else:
                    xrp_str = "❌"
                
                stellar_lat = p.get('stellar_latency_ms')
                if p.get('stellar_reachable') and stellar_lat is not None:
                    stellar_str = f"✅{stellar_lat:.0f}ms"
                elif p.get('stellar_reachable'):
                    stellar_str = "✅ OK"
                else:
                    stellar_str = "❌"
                
                internet = "🌐" if p.get('has_internet') else "📡"
                
                tor_enabled = p.get('tor_enabled', False)
                tor_reachable = p.get('tor_reachable', False)
                tor_str = "🧅✅" if (tor_enabled and tor_reachable) else "🧅❌" if tor_enabled else "—"
                
                assets = p.get('assets', [])
                if isinstance(assets, list):
                    assets_str = ', '.join(assets[:3])
                    if len(assets) > 3:
                        assets_str += f" +{len(assets)-3}"
                else:
                    assets_str = str(assets)[:20]
                
                last_seen = p.get('last_seen', 0)
                last_seen_str = self._format_time_ago(last_seen)
                
                text = f"{idx:<3} {name:<20} {sc:<6} {rel:<6} {hops:<5} {rtt_str:<8} {xrp_str:<14} {stellar_str:<14} {internet:<9} {tor_str:<6} {assets_str:<20} {last_seen_str:<15}"
                
                item = QListWidgetItem(text)
                item.setData(Qt.UserRole, {"type": "peer", "data": p})
                self.output_list.addItem(item)
            
            self.output("=" * 240)
            
            if stats:
                self.output(f"\n{self.tr('statistics')}:")
                self.output(f"   {self.tr('total_peers')}: {stats.get('total_peers', 0)}")
                if stats.get('online_peers', 0) > 0:
                    self.output(f"   {self.tr('online')}: {stats.get('online_peers', 0)}")
                if stats.get('tor_peers', 0) > 0:
                    self.output(f"   {self.tr('gateways_with_tor')}: {stats.get('tor_peers')}")
                if stats.get('xrp_peers', 0) > 0:
                    self.output(f"   {self.tr('gateways_with_xrp')}: {stats.get('xrp_peers')}")
                if stats.get('stellar_peers', 0) > 0:
                    self.output(f"   {self.tr('gateways_with_stellar')}: {stats.get('stellar_peers')}")
                if stats.get('avg_latency_ms', 0) > 0:
                    self.output(f"   {self.tr('avg_latency')}: {round(stats.get('avg_latency_ms'), 0)}ms")
            
            if peers:
                b = peers[0]
                self.output(f"\n🏆 {self.tr('best_peer')}: {(b.get('name') or 'UNKNOWN')}")
                self.output(f"   {self.tr('score')}: {round(b.get('_score', 0))} | {self.tr('rel')}: {b.get('reliability', 0):.2f} | {self.tr('rep')}: {b.get('reputation', 50)}")
                self.output(f"   Hops: {b.get('hops', '?')} | {self.tr('rtt_short')}: {b.get('latency_ms', '?')}ms")
                
                xrp_lat = b.get('xrp_latency_ms')
                if xrp_lat:
                    self.output(f"   XRP: {'✅' if b.get('xrp_reachable') else '❌'} ({xrp_lat:.0f}ms)")
                else:
                    self.output(f"   XRP: {'✅' if b.get('xrp_reachable') else '❌'}")
                
                stellar_lat = b.get('stellar_latency_ms')
                if stellar_lat:
                    self.output(f"   Stellar: {'✅' if b.get('stellar_reachable') else '❌'} ({stellar_lat:.0f}ms)")
                else:
                    self.output(f"   Stellar: {'✅' if b.get('stellar_reachable') else '❌'}")
                
                self.output(f"   {self.tr('internet')}: {'✅' if b.get('has_internet') else '❌'}")
                tor_enabled = b.get('tor_enabled', False)
                tor_reachable = b.get('tor_reachable', False)
                if tor_enabled and tor_reachable:
                    self.output(f"   TOR: {self.tr('tor_active_reachable')}")
                elif tor_enabled:
                    self.output(f"   TOR: {self.tr('tor_active_not_reachable')}")
                else:
                    self.output(f"   TOR: {self.tr('tor_not_active')}")
                
                if b.get('assets'):
                    self.output(f"   {self.tr('assets')}: {', '.join(b.get('assets', []))}")
                if b.get('networks'):
                    self.output(f"   {self.tr('networks')}: {', '.join(b.get('networks', []))}")
                if b.get('fee') and b.get('fee') != 'N/A':
                    self.output(f"   {self.tr('fee')}: {b.get('fee')} {b.get('fee_asset', '')}")
            
            self.show_status(f"{self.tr('found_peers')} {len(peers)}")
        else:
            self.output(f"❌ {self.tr('error')}: {result.get('message', self.tr('unknown'))}")
            self.show_status(result.get("message", self.tr("error")), True)

    def request_info(self):
        result = self.main.backend.discover_gateways()
        if not result.get("success"):
            self.show_status(result.get("message", self.tr("error")), True)
            return
        
        gateways = result.get("gateways", [])
        if not gateways:
            self.show_status(self.tr("no_gateways_found"), True)
            return
        
        items = [f"{(gw.get('name') or 'UNKNOWN')} ({gw.get('gateway_id', '?')[:16]}...)" for gw in gateways]
        choice, ok = QInputDialog.getItem(self, self.tr("choose_gateway"), self.tr("select_gateway") + ":", items, 0, False)
        if not ok:
            return
        
        idx = items.index(choice)
        gateway_id = gateways[idx].get('gateway_id')
        
        self.clear_output()
        self.output(f"📡 {self.tr('requesting_info_from')} {gateways[idx].get('name', 'UNKNOWN')}")
        self.show_status(f"⏳ {self.tr('requesting_info')}")
        
        result = self.main.backend.request_gateway_info(gateway_id)
        if result.get("success"):
            peer = result.get("peer")
            if peer:
                self.add_peer_item(peer)
                self.show_status(self.tr("info_received"))
            else:
                self.output(f"⚠️ {self.tr('request_sent_peer_not_found')}")
                self.show_status(self.tr("request_sent_peer_not_found"))
        else:
            self.output(f"❌ {self.tr('error')}: {result.get('message', self.tr('unknown'))}")
            self.show_status(result.get("message", self.tr("error")), True)

    def remove_gateway(self):
        result = self.main.backend.discover_gateways()
        if not result.get("success"):
            self.show_status(result.get("message", self.tr("error")), True)
            return
        
        gateways = result.get("gateways", [])
        if not gateways:
            self.show_status(self.tr("no_gateways_found"), True)
            return
        
        items = [f"{(gw.get('name') or 'UNKNOWN')} ({gw.get('gateway_id', '?')[:16]}...)" for gw in gateways]
        choice, ok = QInputDialog.getItem(self, self.tr("remove_gateway_confirm"), self.tr("select_gateway") + ":", items, 0, False)
        if not ok:
            return
        
        idx = items.index(choice)
        gateway_id = gateways[idx].get('gateway_id')
        name = gateways[idx].get('name', 'UNKNOWN')
        
        confirm = QMessageBox.question(self, self.tr("confirm"), f"{self.tr('remove_gateway_confirm')} {name}?", QMessageBox.Yes | QMessageBox.No)
        if confirm != QMessageBox.Yes:
            return
        
        self.clear_output()
        self.output(f"🗑️ {self.tr('removing_gateway')}: {name}")
        self.show_status(f"⏳ {self.tr('removing')}")
        
        result = self.main.backend.remove_gateway(gateway_id)
        if result.get("success"):
            self.output(f"✅ {self.tr('gateway_removed')}: {name}")
            if result.get("removed_from_announce"):
                self.output(f"  ✅ {self.tr('removed_from_announce')}")
            if result.get("removed_from_peers"):
                self.output(f"  ✅ {self.tr('removed_from_peers')}")
            self.show_status(f"{self.tr('gateway_removed')}: {name}")
        else:
            self.output(f"❌ {self.tr('error')}: {result.get('message', self.tr('unknown'))}")
            self.show_status(result.get("message", self.tr("error")), True)