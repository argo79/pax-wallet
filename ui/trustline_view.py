#!/usr/bin/env python3
"""
Trustline View - Gestione trustline XRP e XLM con operazioni avanzate
"""

import json
from PySide6.QtWidgets import *
from PySide6.QtCore import *
from PySide6.QtGui import *

from .base_view import ListViewWithDetail
from .translations import get_translation


class TrustlineView(ListViewWithDetail):
    def __init__(self, main_window):
        self.main = main_window
        self.language = "en"
        super().__init__()
        self.trustlines = []
        self.setup_controls()
        
        self.tx_list = QListWidget()
        self.tx_list.setObjectName("trustline_list")
        self.tx_list.itemClicked.connect(self.on_item_clicked)
        self.tx_list.setFont(QFont("Courier New", 10))
        self.output_layout.addWidget(self.tx_list)

        self.tx_list.addItem(self.t("click_refresh_to_load_trustlines"))
    
    def t(self, key):
        """Helper per la traduzione"""
        return get_translation(self.language, key)

    def setup_controls(self):
        layout = self.controls_layout

        # TITOLO UNIFORME
        self.title_label = QLabel(self.t("trustline"))
        self.title_label.setObjectName("view_title")
        layout.addWidget(self.title_label)

        # Stile compatto per tutti i pulsanti della vista
        compact_style = """
            QPushButton {
                font-size: 11px;
                padding: 4px 8px;
                margin: 2px;
            }
        """
        self.setStyleSheet(compact_style)  # applica a tutti i pulsanti della vista

        # Riga 1 - Refresh
        row = QHBoxLayout()
        self.refresh_btn = QPushButton(self.t("refresh"))
        self.refresh_btn.clicked.connect(self.refresh_list)
        row.addWidget(self.refresh_btn)
        row.addStretch()
        layout.addLayout(row)

        # Riga 2 - azioni base (divise in due righe)
        btn_layout_a = QHBoxLayout()
        self.create_btn = QPushButton(self.t("create_trustline"))
        self.create_btn.clicked.connect(self.create_trustline)
        btn_layout_a.addWidget(self.create_btn)
        
        self.remove_btn = QPushButton(self.t("remove_trustline"))
        self.remove_btn.clicked.connect(self.remove_trustline)
        btn_layout_a.addWidget(self.remove_btn)
        
        self.info_btn = QPushButton(self.t("trustline_info"))
        self.info_btn.clicked.connect(self.trustline_info)
        btn_layout_a.addWidget(self.info_btn)
        
        self.issuer_info_btn = QPushButton(self.t("issuer_info"))
        self.issuer_info_btn.clicked.connect(self.issuer_info)
        btn_layout_a.addWidget(self.issuer_info_btn)
        
        layout.addLayout(btn_layout_a)

        btn_layout_b = QHBoxLayout()
        self.authorize_btn = QPushButton(self.t("authorize"))
        self.authorize_btn.clicked.connect(self.authorize_trustline)
        btn_layout_b.addWidget(self.authorize_btn)
        
        self.unauthorize_btn = QPushButton(self.t("unauthorize"))
        self.unauthorize_btn.clicked.connect(self.unauthorize_trustline)
        btn_layout_b.addWidget(self.unauthorize_btn)
        
        layout.addLayout(btn_layout_b)

        # Riga 3 - operazioni XRP (divise in due righe)
        btn_layout2_a = QHBoxLayout()
        self.no_ripple_btn = QPushButton(self.t("no_ripple"))
        self.no_ripple_btn.clicked.connect(self.set_no_ripple)
        btn_layout2_a.addWidget(self.no_ripple_btn)
        
        self.ripple_ok_btn = QPushButton(self.t("ripple_ok"))
        self.ripple_ok_btn.clicked.connect(self.clear_no_ripple)
        btn_layout2_a.addWidget(self.ripple_ok_btn)
        
        self.limit_btn = QPushButton(self.t("modify_limit"))
        self.limit_btn.clicked.connect(self.modify_limit)
        btn_layout2_a.addWidget(self.limit_btn)
        
        layout.addLayout(btn_layout2_a)

        btn_layout2_b = QHBoxLayout()
        self.status_btn = QPushButton(self.t("check_status"))
        self.status_btn.clicked.connect(self.check_status)
        btn_layout2_b.addWidget(self.status_btn)
        
        self.freeze_btn = QPushButton(self.t("freeze"))
        self.freeze_btn.clicked.connect(self.freeze_trustline)
        btn_layout2_b.addWidget(self.freeze_btn)
        
        self.unfreeze_btn = QPushButton(self.t("unfreeze"))
        self.unfreeze_btn.clicked.connect(self.unfreeze_trustline)
        btn_layout2_b.addWidget(self.unfreeze_btn)
        
        layout.addLayout(btn_layout2_b)

        # Riga 4 - operazioni issuer
        self.issuer_group = QGroupBox(self.t("issuer_operations"))
        issuer_layout = QHBoxLayout(self.issuer_group)

        self.allow_trustor_btn = QPushButton(self.t("allow_trustor"))
        self.allow_trustor_btn.clicked.connect(self.allow_trustor)
        issuer_layout.addWidget(self.allow_trustor_btn)

        self.revoke_trustor_btn = QPushButton(self.t("revoke_trustor"))
        self.revoke_trustor_btn.clicked.connect(self.revoke_trustor)
        issuer_layout.addWidget(self.revoke_trustor_btn)

        issuer_layout.addStretch()
        layout.addWidget(self.issuer_group)

        # Riga 5 - flag account issuer
        row5 = QHBoxLayout()
        self.issuer_flags_label = QLabel(f"{self.t('issuer_flags')}:")
        row5.addWidget(self.issuer_flags_label)

        self.issuer_flag_combo = QComboBox()
        if self.main.backend and self.main.backend.wallet and self.main.backend.wallet._xrp_manager:
            crypto = self.main.backend.wallet._xrp_manager.crypto_type
            if crypto == "XRP":
                self.issuer_flag_combo.addItems(["RequireAuth", "RequireDest", "DisallowXRP"])
            else:
                self.issuer_flag_combo.addItems(["auth_required", "auth_revocable", "auth_clawback_enabled"])
        else:
            self.issuer_flag_combo.addItems(["RequireAuth", "auth_required"])
        row5.addWidget(self.issuer_flag_combo)

        self.enable_flag_btn = QPushButton(self.t("enable_flag"))
        self.enable_flag_btn.clicked.connect(lambda: self.set_issuer_flag(True))
        row5.addWidget(self.enable_flag_btn)

        self.disable_flag_btn = QPushButton(self.t("disable_flag"))
        self.disable_flag_btn.clicked.connect(lambda: self.set_issuer_flag(False))
        row5.addWidget(self.disable_flag_btn)

        self.get_flags_btn = QPushButton(self.t("get_flags"))
        self.get_flags_btn.clicked.connect(self.get_issuer_flags)
        row5.addWidget(self.get_flags_btn)

        row5.addStretch()
        layout.addLayout(row5)

        self.status_label = QLabel()
        self.status_label.setObjectName("status")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

    def update_language(self, language):
        """Aggiorna i testi in base alla lingua"""
        self.language = language
        
        # Titolo
        self.title_label.setText(self.t("trustline"))
        self.refresh_btn.setText(self.t("refresh"))
        
        # Riga 2
        self.create_btn.setText(self.t("create_trustline"))
        self.remove_btn.setText(self.t("remove_trustline"))
        self.info_btn.setText(self.t("trustline_info"))
        self.issuer_info_btn.setText(self.t("issuer_info"))
        self.authorize_btn.setText(self.t("authorize"))
        self.unauthorize_btn.setText(self.t("unauthorize"))
        
        # Riga 3
        self.no_ripple_btn.setText(self.t("no_ripple"))
        self.ripple_ok_btn.setText(self.t("ripple_ok"))
        self.limit_btn.setText(self.t("modify_limit"))
        self.status_btn.setText(self.t("check_status"))
        self.freeze_btn.setText(self.t("freeze"))
        self.unfreeze_btn.setText(self.t("unfreeze"))
        
        # Riga 4 - Issuer
        self.issuer_group.setTitle(self.t("issuer_operations"))
        self.allow_trustor_btn.setText(self.t("allow_trustor"))
        self.revoke_trustor_btn.setText(self.t("revoke_trustor"))
        
        # Riga 5 - Flags
        self.issuer_flags_label.setText(f"{self.t('issuer_flags')}:")
        self.enable_flag_btn.setText(self.t("enable_flag"))
        self.disable_flag_btn.setText(self.t("disable_flag"))
        self.get_flags_btn.setText(self.t("get_flags"))
        
        # Aggiorna il placeholder della lista
        if self.tx_list.count() == 1:
            first_item = self.tx_list.item(0)
            if first_item and any(keyword in first_item.text() for keyword in ['REFRESH', 'AGGIORNA', 'ACTUALIZAR', 'ОБНОВИТЬ']):
                self.tx_list.item(0).setText(self.t("click_refresh_to_load_trustlines"))
        
        # Aggiorna il titolo del dettaglio tramite la classe base
        super().update_language(language)

    # ==================== DATA LOADING ====================
    def refresh_list(self):
        self.tx_list.clear()
        if not self.main.backend:
            self.tx_list.addItem(f"⚠️ {self.t('backend_not_available')}")
            return

        try:
            result = self.main.backend.get_trustlines()
            if not result.get("success"):
                self.tx_list.addItem(f"❌ {result.get('message', self.t('error'))}")
                return
            
            self.trustlines = result.get("trustlines", [])
            
            if not self.trustlines:
                self.tx_list.addItem(self.t("no_trustlines_found"))
                return
            
            header = f"{'#':<3} {self.t('asset'):<10} {self.t('issuer'):<34} {self.t('balance'):<16} {self.t('limit'):<14} {self.t('ripple'):<12} {self.t('status')}"
            self.tx_list.addItem("=" * 115)
            self.tx_list.addItem(header)
            self.tx_list.addItem("-" * 115)
            
            for i, tl in enumerate(self.trustlines, 1):
                asset = tl.get('currency', tl.get('asset_code', '???'))
                issuer = tl.get('issuer', tl.get('asset_issuer', 'N/A'))
                balance = tl.get('balance', 0)
                limit = tl.get('limit', 0)
                is_active = tl.get('is_active', False)
                no_ripple = tl.get('no_ripple', False)
                
                try:
                    bal_str = f"{float(balance):.6f}".rstrip('0').rstrip('.')
                    if not bal_str:
                        bal_str = "0"
                except:
                    bal_str = str(balance)
                
                try:
                    lim_str = f"{float(limit):.6f}".rstrip('0').rstrip('.')
                    if not lim_str:
                        lim_str = "0"
                except:
                    lim_str = str(limit)
                
                if is_active:
                    status = f"✅ {self.t('active')}"
                elif float(balance) > 0:
                    status = f"⚠️ {self.t('has_balance')}"
                else:
                    status = f"⏳ {self.t('pending')}"
                
                ripple_status = self.t("ripple_disabled") if no_ripple else self.t("ripple_enabled")
                
                issuer_display = issuer if len(issuer) <= 32 else issuer[:30] + "..."
                
                line = f"{i:<3} {asset:<10} {issuer_display:<34} {bal_str:<16} {lim_str:<14} {ripple_status:<12} {status}"
                self.tx_list.addItem(line)
            
            self.tx_list.addItem("=" * 115)
            self.show_status(f"{len(self.trustlines)} {self.t('trustlines_found')}")
            
        except Exception as e:
            self.tx_list.addItem(f"⚠️ {self.t('error')}: {e}")
            self.show_status(f"{self.t('error')}: {e}", True)

    # ==================== HELPERS ====================
    def get_selected_trustline(self):
        current = self.tx_list.currentItem()
        if not current:
            return None
        text = current.text()
        if text.startswith("=") or text.startswith("-") or text.startswith("#"):
            return None
        parts = text.split()
        if len(parts) < 3:
            return None
        asset = parts[1]
        for tl in self.trustlines:
            tl_asset = tl.get('currency', tl.get('asset_code', ''))
            if tl_asset == asset:
                return tl
        return None

    def on_item_clicked(self, item):
        tl = self.get_selected_trustline()
        if not tl:
            return
        
        asset = tl.get('currency', tl.get('asset_code', '???'))
        issuer = tl.get('issuer', tl.get('asset_issuer', 'N/A'))
        balance = tl.get('balance', 0)
        limit = tl.get('limit', 0)
        is_active = tl.get('is_active', False)
        no_ripple = tl.get('no_ripple', False)
        
        status_text = self.t("active") if is_active else self.t("pending")
        ripple_text = self.t("ripple_disabled") if no_ripple else self.t("ripple_enabled")
        
        html = f"""
        <b>{self.t('asset')}:</b> {asset}<br>
        <b>{self.t('issuer')}:</b> {issuer}<br>
        <b>{self.t('balance')}:</b> {float(balance):.6f}<br>
        <b>{self.t('limit')}:</b> {float(limit):.6f}<br>
        <b>{self.t('status')}:</b> {'✅' if is_active else '⏳'} {status_text}<br>
        <b>{self.t('ripple')}:</b> {ripple_text}<br>
        """
        self.set_detail_html(html)

    def show_status(self, msg, is_error=False):
        if is_error:
            self.status_label.setText(f"❌ {msg}")
        else:
            self.status_label.setText(f"✅ {msg}")

    # ==================== OPERAZIONI BASE ====================
    def create_trustline(self):
        asset, ok = QInputDialog.getText(self, self.t("create_trustline"), 
                                        f"{self.t('asset')} (e.g. RLUSD):")
        if not ok or not asset:
            return
        issuer, ok = QInputDialog.getText(self, self.t("create_trustline"), 
                                         f"{self.t('issuer')}:")
        if not ok or not issuer:
            return
        limit_text, ok = QInputDialog.getText(self, self.t("create_trustline"), 
                                             f"{self.t('limit')} (0 to remove):", text="0")
        if not ok:
            return
        try:
            limit = float(limit_text)
        except:
            limit = 0
        result = self.main.backend.create_trustline(asset, issuer, limit)
        if result.get("success"):
            self.show_status(f"{self.t('trustline_created')} {asset}!")
            self.refresh_list()
        else:
            self.show_status(result.get("message", self.t("error")), True)

    def remove_trustline(self):
        tl = self.get_selected_trustline()
        if not tl:
            self.show_status(self.t("select_trustline_first"), True)
            return
        asset = tl.get('currency', tl.get('asset_code', ''))
        issuer = tl.get('issuer', tl.get('asset_issuer', ''))
        
        msg_box = QMessageBox(self)
        msg_box.setWindowTitle(self.t("confirm"))
        msg_box.setText(f"{self.t('remove_trustline_confirm')} {asset}?")
        
        yes_button = msg_box.addButton(self.t("yes"), QMessageBox.YesRole)
        no_button = msg_box.addButton(self.t("no"), QMessageBox.NoRole)
        msg_box.setDefaultButton(no_button)
        
        msg_box.exec()
        
        if msg_box.clickedButton() == yes_button:
            result = self.main.backend.remove_trustline(asset, issuer)
            if result.get("success"):
                self.show_status(f"{self.t('trustline_removed')} {asset}!")
                self.refresh_list()
            else:
                self.show_status(result.get("message", self.t("error")), True)

    def trustline_info(self):
        tl = self.get_selected_trustline()
        if not tl:
            asset, ok = QInputDialog.getText(self, self.t("trustline_info"), 
                                            f"{self.t('asset')}:")
            if not ok or not asset:
                return
            issuer, ok = QInputDialog.getText(self, self.t("trustline_info"), 
                                            f"{self.t('issuer')}:")
            if not ok:
                return
        else:
            asset = tl.get('currency', tl.get('asset_code', ''))
            issuer = tl.get('issuer', tl.get('asset_issuer', ''))
        result = self.main.backend.get_trustline_info(asset, issuer)
        if result.get("success"):
            no_ripple = result.get('no_ripple', False)
            status_text = self.t("active") if result.get('is_active') else self.t("pending")
            authorized_text = "✅" if result.get('authorized') else "❌"
            peer_auth_text = "✅" if result.get('peer_authorized') else "❌"
            ripple_text = self.t("ripple_disabled") if no_ripple else self.t("ripple_enabled")
            
            msg = f"📊 {self.t('trustline_info')} {asset}\n"
            msg += "=" * 60 + "\n"
            msg += f"  {self.t('asset')}:        {result.get('asset', 'N/A')}\n"
            msg += f"  {self.t('issuer')}:       {result.get('issuer', 'N/A')}\n"
            msg += f"  {self.t('balance')}:      {result.get('balance', 0):.6f}\n"
            msg += f"  {self.t('limit')}:        {result.get('limit', 0):.6f}\n"
            msg += f"  {self.t('status')}:       {status_text}\n"
            msg += f"  {self.t('authorized')}:   {authorized_text}\n"
            msg += f"  {self.t('peer_authorized')}: {peer_auth_text}\n"
            msg += f"  {self.t('ripple')}:       {ripple_text}"
            QMessageBox.information(self, self.t("trustline_info"), msg)
        else:
            self.show_status(result.get("message", self.t("error")), True)

    def issuer_info(self):
        """Mostra informazioni sull'issuer della trustline selezionata"""
        tl = self.get_selected_trustline()
        if not tl:
            issuer_address, ok = QInputDialog.getText(self, self.t("issuer_info"), 
                                                     f"{self.t('issuer_address')}:")
            if not ok or not issuer_address:
                return
        else:
            issuer_address = tl.get('issuer', tl.get('asset_issuer', ''))
            if not issuer_address:
                self.show_status(self.t("issuer_not_found"), True)
                return
        
        result = self.main.backend.get_issuer_info(issuer_address)
        if result.get("success"):
            flags = result.get("flags", {})
            
            msg = f"ℹ️ {self.t('issuer_info')}\n"
            msg += "=" * 60 + "\n"
            msg += f"  {self.t('address')}: {result.get('issuer', 'N/A')}\n"
            
            if 'balance_xrp' in result:
                msg += f"  {self.t('balance')} XRP: {result.get('balance_xrp', 0):.6f}\n"
            if 'sequence' in result:
                msg += f"  Sequence:    {result.get('sequence', 'N/A')}\n"
            if 'home_domain' in result and result.get('home_domain'):
                msg += f"  Home Domain: {result.get('home_domain')}\n"
            
            msg += f"\n  {self.t('flags')}:\n"
            for flag_name, enabled in flags.items():
                status = "✅ ON" if enabled else "❌ OFF"
                msg += f"    {flag_name:<20} {status}\n"
            
            msg += "=" * 60
            
            QMessageBox.information(self, self.t("issuer_info"), msg)
        else:
            self.show_status(result.get("message", self.t("error")), True)

    def authorize_trustline(self):
        tl = self.get_selected_trustline()
        if not tl:
            asset, ok = QInputDialog.getText(self, self.t("authorize"), 
                                            f"{self.t('asset')}:")
            if not ok or not asset:
                return
            issuer, ok = QInputDialog.getText(self, self.t("authorize"), 
                                            f"{self.t('issuer')}:")
            if not ok or not issuer:
                return
        else:
            asset = tl.get('currency', tl.get('asset_code', ''))
            issuer = tl.get('issuer', tl.get('asset_issuer', ''))
        result = self.main.backend.authorize_trustline(asset, issuer)
        if result.get("success"):
            msg = result.get("message", f"✅ {self.t('operation_completed')}")
            self.show_status(msg)
            if result.get('hash'):
                QMessageBox.information(self, self.t("authorize"), 
                                      f"✅ {msg}\n\nHash: {result.get('hash', 'N/A')}")
            self.refresh_list()
        else:
            self.show_status(result.get("message", self.t("error")), True)

    def unauthorize_trustline(self):
        tl = self.get_selected_trustline()
        if not tl:
            asset, ok = QInputDialog.getText(self, self.t("unauthorize"), 
                                            f"{self.t('asset')}:")
            if not ok or not asset:
                return
            issuer, ok = QInputDialog.getText(self, self.t("unauthorize"), 
                                            f"{self.t('issuer')}:")
            if not ok or not issuer:
                return
        else:
            asset = tl.get('currency', tl.get('asset_code', ''))
            issuer = tl.get('issuer', tl.get('asset_issuer', ''))
        result = self.main.backend.unauthorize_trustline(asset, issuer)
        if result.get("success"):
            self.show_status(f"{self.t('unauthorized')} {asset}!")
            if result.get('hash'):
                QMessageBox.information(self, self.t("unauthorize"), 
                                      f"✅ {self.t('unauthorized')}!\n\nHash: {result.get('hash', 'N/A')}")
            self.refresh_list()
        else:
            self.show_status(result.get("message", result.get("error", self.t("error"))), True)

    # ==================== OPERAZIONI XRP ====================
    def set_no_ripple(self):
        tl = self.get_selected_trustline()
        if not tl:
            asset, ok = QInputDialog.getText(self, self.t("no_ripple"), 
                                            f"{self.t('asset')}:")
            if not ok or not asset:
                return
            issuer, ok = QInputDialog.getText(self, self.t("no_ripple"), 
                                            f"{self.t('issuer')}:")
            if not ok or not issuer:
                return
        else:
            asset = tl.get('currency', tl.get('asset_code', ''))
            issuer = tl.get('issuer', tl.get('asset_issuer', ''))
        result = self.main.backend.set_no_ripple(asset, issuer)
        if result.get("success"):
            self.show_status(f"{self.t('ripple_disabled_for')} {asset}!")
            if result.get('hash'):
                QMessageBox.information(self, self.t("no_ripple"), 
                                      f"✅ {self.t('ripple_disabled')}!\n\nHash: {result.get('hash', 'N/A')}")
            self.refresh_list()
        else:
            self.show_status(result.get("message", self.t("error")), True)

    def clear_no_ripple(self):
        tl = self.get_selected_trustline()
        if not tl:
            asset, ok = QInputDialog.getText(self, self.t("ripple_ok"), 
                                            f"{self.t('asset')}:")
            if not ok or not asset:
                return
            issuer, ok = QInputDialog.getText(self, self.t("ripple_ok"), 
                                            f"{self.t('issuer')}:")
            if not ok or not issuer:
                return
        else:
            asset = tl.get('currency', tl.get('asset_code', ''))
            issuer = tl.get('issuer', tl.get('asset_issuer', ''))
        result = self.main.backend.clear_no_ripple(asset, issuer)
        if result.get("success"):
            self.show_status(f"{self.t('ripple_enabled_for')} {asset}!")
            if result.get('hash'):
                QMessageBox.information(self, self.t("ripple_ok"), 
                                      f"✅ {self.t('ripple_enabled')}!\n\nHash: {result.get('hash', 'N/A')}")
            self.refresh_list()
        else:
            self.show_status(result.get("message", self.t("error")), True)

    def modify_limit(self):
        tl = self.get_selected_trustline()
        if not tl:
            asset, ok = QInputDialog.getText(self, self.t("modify_limit"), 
                                            f"{self.t('asset')}:")
            if not ok or not asset:
                return
            issuer, ok = QInputDialog.getText(self, self.t("modify_limit"), 
                                            f"{self.t('issuer')}:")
            if not ok or not issuer:
                return
        else:
            asset = tl.get('currency', tl.get('asset_code', ''))
            issuer = tl.get('issuer', tl.get('asset_issuer', ''))
        current_limit = tl.get('limit', 0) if tl else 0
        limit_text, ok = QInputDialog.getText(self, self.t("modify_limit"), 
                                             f"{self.t('new_limit_for')} {asset}:\n({self.t('current')}: {float(current_limit):.6f})", 
                                             text=str(current_limit))
        if not ok:
            return
        try:
            new_limit = float(limit_text)
        except:
            self.show_status(self.t("invalid_limit"), True)
            return
        result = self.main.backend.modify_trustline_limit(asset, issuer, new_limit)
        if result.get("success"):
            self.show_status(f"{self.t('limit_modified_for')} {asset}!")
            if result.get('hash'):
                QMessageBox.information(self, self.t("modify_limit"), 
                                      f"✅ {self.t('limit_modified')}!\n\nHash: {result.get('hash', 'N/A')}")
            self.refresh_list()
        else:
            self.show_status(result.get("message", self.t("error")), True)

    def check_status(self):
        tl = self.get_selected_trustline()
        if not tl:
            asset, ok = QInputDialog.getText(self, self.t("check_status"), 
                                            f"{self.t('asset')}:")
            if not ok or not asset:
                return
            issuer, ok = QInputDialog.getText(self, self.t("check_status"), 
                                            f"{self.t('issuer')}:")
            if not ok or not issuer:
                return
        else:
            asset = tl.get('currency', tl.get('asset_code', ''))
            issuer = tl.get('issuer', tl.get('asset_issuer', ''))
        result = self.main.backend.check_trustline_status(asset, issuer)
        if result.get("success"):
            authorized_text = "✅" if result.get('authorized') else "❌"
            peer_auth_text = "✅" if result.get('peer_authorized') else "❌"
            
            msg = f"📊 {self.t('trustline_status')} {asset}\n"
            msg += "=" * 60 + "\n"
            msg += f"  {self.t('balance')}:      {result.get('balance', 0):.6f}\n"
            msg += f"  {self.t('limit')}:        {result.get('limit', 0):.6f}\n"
            msg += f"  {self.t('available')}:    {result.get('available', 0):.6f}\n"
            msg += f"  {self.t('authorized')}:   {authorized_text}\n"
            msg += f"  {self.t('peer_authorized')}: {peer_auth_text}\n"
            msg += f"  {self.t('ripple')}:       {result.get('rippling_status', self.t('ripple_enabled'))}\n"
            msg += f"  {self.t('status')}:        {result.get('message', 'N/A')}"
            QMessageBox.information(self, self.t("check_status"), msg)
        else:
            self.show_status(result.get("message", self.t("error")), True)

    # ==================== OPERAZIONI ISSUER AVANZATE ====================
    def freeze_trustline(self):
        tl = self.get_selected_trustline()
        if not tl:
            self.show_status(self.t("select_trustline_first"), True)
            return
        asset = tl.get('currency', tl.get('asset_code', ''))
        issuer = tl.get('issuer', tl.get('asset_issuer', ''))
        result = self.main.backend.freeze_trustline(asset, issuer)
        if result.get("success"):
            self.show_status(f"{self.t('trustline_frozen')} {asset}!")
            self.refresh_list()
        else:
            self.show_status(result.get("message", self.t("error")), True)

    def unfreeze_trustline(self):
        tl = self.get_selected_trustline()
        if not tl:
            self.show_status(self.t("select_trustline_first"), True)
            return
        asset = tl.get('currency', tl.get('asset_code', ''))
        issuer = tl.get('issuer', tl.get('asset_issuer', ''))
        result = self.main.backend.unfreeze_trustline(asset, issuer)
        if result.get("success"):
            self.show_status(f"{self.t('trustline_unfrozen')} {asset}!")
            self.refresh_list()
        else:
            self.show_status(result.get("message", self.t("error")), True)

    def allow_trustor(self):
        asset, ok = QInputDialog.getText(self, self.t("allow_trustor"), 
                                        f"{self.t('asset')}:")
        if not ok or not asset:
            return
        issuer, ok = QInputDialog.getText(self, self.t("allow_trustor"), 
                                        f"{self.t('issuer')} ({self.t('your_address')}):")
        if not ok or not issuer:
            return
        trustor, ok = QInputDialog.getText(self, self.t("allow_trustor"), 
                                          f"{self.t('trustor_address')}:")
        if not ok or not trustor:
            return
        result = self.main.backend.allow_trust_issuer(asset, issuer, trustor)
        if result.get("success"):
            self.show_status(f"{self.t('trustor_allowed')} {asset}!")
        else:
            self.show_status(result.get("message", self.t("error")), True)

    def revoke_trustor(self):
        asset, ok = QInputDialog.getText(self, self.t("revoke_trustor"), 
                                        f"{self.t('asset')}:")
        if not ok or not asset:
            return
        issuer, ok = QInputDialog.getText(self, self.t("revoke_trustor"), 
                                        f"{self.t('issuer')} ({self.t('your_address')}):")
        if not ok or not issuer:
            return
        trustor, ok = QInputDialog.getText(self, self.t("revoke_trustor"), 
                                          f"{self.t('trustor_address')}:")
        if not ok or not trustor:
            return
        result = self.main.backend.revoke_trust_issuer(asset, issuer, trustor)
        if result.get("success"):
            self.show_status(f"{self.t('trustor_revoked')} {asset}!")
        else:
            self.show_status(result.get("message", self.t("error")), True)

    def set_issuer_flag(self, enable: bool):
        flag_name = self.issuer_flag_combo.currentText()
        if not flag_name:
            return
        result = self.main.backend.set_issuer_flag(flag_name, enable)
        if result.get("success"):
            status_text = self.t("enabled") if enable else self.t("disabled")
            self.show_status(f"{self.t('flag')} {flag_name} {status_text}!")
        else:
            self.show_status(result.get("message", self.t("error")), True)

    def get_issuer_flags(self):
        result = self.main.backend.get_issuer_flags()
        if result.get("success"):
            flags = result.get("flags", {})
            msg = f"{self.t('issuer_flags_current')}:\n"
            for k, v in flags.items():
                status = "✅ ON" if v else "❌ OFF"
                msg += f"  {k}: {status}\n"
            QMessageBox.information(self, self.t("get_flags"), msg)
        else:
            self.show_status(result.get("message", self.t("error")), True)