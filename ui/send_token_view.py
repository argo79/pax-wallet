#!/usr/bin/env python3
"""
SendTokenView - Vista per inviare token su XRP Ledger
"""

from PySide6.QtWidgets import *
from PySide6.QtCore import *
from PySide6.QtGui import *
from .translations import get_translation


class SendTokenView(QWidget):
    def __init__(self, main_window):
        super().__init__()
        self.main = main_window
        self.language = "en"
        self.setup_ui()
    
    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(15)
        
        # TITOLO UNIFORME con le altre viste
        self.title_label = QLabel(get_translation(self.language, "send_token"))
        self.title_label.setObjectName("view_title")
        layout.addWidget(self.title_label)
        
        form = QWidget()
        form_layout = QFormLayout(form)
        form_layout.setSpacing(15)
        form_layout.setLabelAlignment(Qt.AlignRight)
        
        # Etichette per aggiornare la lingua
        self.address_label = QLabel(f"{get_translation(self.language, 'address')}:")
        self.token_label = QLabel(f"{get_translation(self.language, 'token')}:")
        self.amount_label = QLabel(f"{get_translation(self.language, 'amount')}:")
        self.issuer_label = QLabel(f"{get_translation(self.language, 'issuer')}:")
        self.dest_tag_label = QLabel(f"{get_translation(self.language, 'dest_tag')}:")
        
        self.address_input = QLineEdit()
        self.address_input.setPlaceholderText(f"> {get_translation(self.language, 'address_placeholder_dest')}")
        form_layout.addRow(self.address_label, self.address_input)
        
        self.token_input = QLineEdit()
        self.token_input.setPlaceholderText(f"> {get_translation(self.language, 'token_placeholder')}")
        form_layout.addRow(self.token_label, self.token_input)
        
        self.amount_input = QLineEdit()
        self.amount_input.setPlaceholderText("> 0.00")
        form_layout.addRow(self.amount_label, self.amount_input)
        
        self.issuer_input = QLineEdit()
        self.issuer_input.setPlaceholderText(f"> {get_translation(self.language, 'issuer_optional')}")
        form_layout.addRow(self.issuer_label, self.issuer_input)
        
        self.dest_tag_input = QLineEdit()
        self.dest_tag_input.setPlaceholderText(f"> {get_translation(self.language, 'dest_tag_optional')}")
        form_layout.addRow(self.dest_tag_label, self.dest_tag_input)
        
        layout.addWidget(form)
        
        self.send_btn = QPushButton(get_translation(self.language, "send_token_btn"))
        self.send_btn.setObjectName("send_btn")
        self.send_btn.clicked.connect(self.send_token)
        layout.addWidget(self.send_btn)
        
        self.status_label = QLabel()
        self.status_label.setObjectName("status")
        layout.addWidget(self.status_label)
        
        layout.addStretch()
    
    def update_language(self, language):
        """Aggiorna i testi in base alla lingua"""
        self.language = language
        
        # Titolo
        self.title_label.setText(get_translation(language, "send_token"))
        
        # Etichette
        self.address_label.setText(f"{get_translation(language, 'address')}:")
        self.token_label.setText(f"{get_translation(language, 'token')}:")
        self.amount_label.setText(f"{get_translation(language, 'amount')}:")
        self.issuer_label.setText(f"{get_translation(language, 'issuer')}:")
        self.dest_tag_label.setText(f"{get_translation(language, 'dest_tag')}:")
        
        # Placeholder
        self.address_input.setPlaceholderText(f"> {get_translation(language, 'address_placeholder_dest')}")
        self.token_input.setPlaceholderText(f"> {get_translation(language, 'token_placeholder')}")
        self.issuer_input.setPlaceholderText(f"> {get_translation(language, 'issuer_optional')}")
        self.dest_tag_input.setPlaceholderText(f"> {get_translation(language, 'dest_tag_optional')}")
        
        # Bottone
        self.send_btn.setText(get_translation(language, "send_token_btn"))
    
    def send_token(self):
        address = self.address_input.text().strip()
        if not address:
            self.status_label.setText(f"❌ > {get_translation(self.language, 'insert_address')}")
            return
        
        token = self.token_input.text().strip()
        if not token:
            self.status_label.setText(f"❌ > {get_translation(self.language, 'insert_token')}")
            return
        
        try:
            amount = float(self.amount_input.text().strip())
            if amount <= 0:
                self.status_label.setText(f"❌ > {get_translation(self.language, 'invalid_amount')}")
                return
        except:
            self.status_label.setText(f"❌ > {get_translation(self.language, 'invalid_amount')}")
            return
        
        issuer = self.issuer_input.text().strip() or None
        
        destination_tag = None
        tag_text = self.dest_tag_input.text().strip()
        if tag_text:
            try:
                destination_tag = int(tag_text)
            except:
                self.status_label.setText(f"❌ > {get_translation(self.language, 'invalid_dest_tag')}")
                return
        
        self.send_btn.setEnabled(False)
        self.status_label.setText(f"⏳ > {get_translation(self.language, 'sending_token')}")
        
        try:
            result = self.main.backend.send_token(address, token, amount, issuer, destination_tag)
            if result.get("success"):
                self.status_label.setText(f"✅ > {get_translation(self.language, 'token_sent')} HASH: {result.get('tx_hash', 'N/A')[:16]}...")
                self.address_input.clear()
                self.token_input.clear()
                self.amount_input.clear()
                self.issuer_input.clear()
                self.dest_tag_input.clear()
            else:
                self.status_label.setText(f"❌ > {get_translation(self.language, 'error')}: {result.get('message', 'UNKNOWN')}")
        except Exception as e:
            self.status_label.setText(f"❌ > {get_translation(self.language, 'error')}: {str(e)[:50]}")
        
        self.send_btn.setEnabled(True)