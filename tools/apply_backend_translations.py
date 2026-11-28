#!/usr/bin/env python3
"""tools/apply_backend_translations.py

R5b: applica le traduzioni IT/EN ai messaggi del backend, allineate all'elenco
unico ordinato delle stringhe correnti. Valida che i segnaposto combacino.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IT_PATH = ROOT / "translations" / "it.json"
EN_PATH = ROOT / "translations" / "en.json"
PLACEHOLDER_RE = re.compile(r"\{[^{}]+\}")

# Ordine = sorted(testi unici correnti). "__SKIP__" = lascia l'originale.
PAIRS = [
    ("   Assets: {arg1}", "   Assets: {arg1}"),  # 001
    ("   Fee: {fee} {fee_asset}", "   Fee: {fee} {fee_asset}"),  # 002
    ("   Gateway Hash: {arg1}", "   Gateway Hash: {arg1}"),  # 003
    ("   Gateway Name: {arg1}", "   Gateway Name: {arg1}"),  # 004
    ("   Metrics: ✅ Disponibili", "   Metrics: ✅ Available"),  # 005
    ("   Metrics: ❌ NON DISPONIBILI", "   Metrics: ❌ NOT AVAILABLE"),  # 006
    ("   Networks: {arg1}", "   Networks: {arg1}"),  # 007
    ("   Reliability: {arg1:.2f}", "   Reliability: {arg1:.2f}"),  # 008
    ("   TOR: {arg1}", "   TOR: {arg1}"),  # 009
    ("   TOR: ❌ Non attivo", "   TOR: ❌ Not active"),  # 010
    ("   Usa solo lettere, numeri, underscore (_) e trattini (-)",
     "   Use only letters, numbers, underscore (_) and hyphens (-)"),  # 011
    ("   Wallet Hash:  {arg1}", "   Wallet Hash:  {arg1}"),  # 012
    ("   ✅ Risposta ricevuta!", "   ✅ Response received!"),  # 013
    ("   ❌ Errore: {e}", "   ❌ Error: {e}"),  # 014
    ("   ❌ Nessuna risposta", "   ❌ No response"),  # 015
    ("Impossibile rimuovere il wallet attivo", "Cannot remove active wallet"),  # 016
    ("Contatto eliminato", "Contact deleted"),  # 017
    ("Contatto non trovato", "Contact not found"),  # 018
    ("Contatto salvato", "Contact saved"),  # 019
    ("Crypto non supportata: {crypto_param}", "Unsupported crypto: {crypto_param}"),  # 020
    ("Crypto non supportata: {crypto}", "Unsupported crypto: {crypto}"),  # 021
    ("Errore XRPL: {arg1}", "XRPL error: {arg1}"),  # 022
    ("Errore costruzione XLM: {e}", "XLM build error: {e}"),  # 023
    ("Errore salvataggio", "Save error"),  # 024
    ("Errore: tx_blob vuoto", "Error: empty tx_blob"),  # 025
    ("Errore: {arg1}", "Error: {arg1}"),  # 026
    ("Gateway non trovato", "Gateway not found"),  # 027
    ("Gateway avviato", "Gateway started"),  # 028
    ("Gateway fermato", "Gateway stopped"),  # 029
    ("Gateway {arg1}... rimosso", "Gateway {arg1}... removed"),  # 030
    ("Errore Horizon: {arg1}", "Horizon error: {arg1}"),  # 031
    ("Impossibile ottenere info account dal gateway",
     "Unable to get account info from gateway"),  # 032
    ("Indirizzo richiesto", "Address required"),  # 033
    ("Nome wallet non valido", "Invalid wallet name"),  # 034
    ("Libreria mancante: {e}", "Missing library: {e}"),  # 035
    ("Memo troppo lungo (max 1024 caratteri)", "Memo too long (max 1024 chars)"),  # 036
    ("Metriche non disponibili", "Metrics not available"),  # 037
    ("Nessun gateway attivo trovato", "No active gateway found"),  # 038
    ("Nessun gateway disponibile", "No gateway available"),  # 039
    ("Nessun peer TOR disponibile", "No TOR peer available"),  # 040
    ("Nessuna private key disponibile", "No private key available"),  # 041
    ("Nessuna risposta", "No response"),  # 042
    ("Nessuna seed Stellar disponibile", "No Stellar seed available"),  # 043
    ("Nessuna trustline trovata", "No trustline found"),  # 044
    ("La nuova password non può essere vuota", "New password cannot be empty"),  # 045
    ("Nessun indirizzo", "No address"),  # 046
    ("Nessun gateway trovato", "No gateway found"),  # 047
    ("Nessun peer nel DB", "No peers in DB"),  # 048
    ("Nessun wallet", "No wallet"),  # 049
    ("Nessun wallet caricato", "No wallet loaded"),  # 050
    ("Nessun wallet da salvare", "No wallet to save"),  # 051
    ("OK", "OK"),  # 052
    ("La vecchia password non è corretta", "Old password is incorrect"),  # 053
    ("Operazione disponibile solo per XRP", "Operation available only for XRP"),  # 054
    ("Pagamento inviato con successo!", "Payment sent successfully!"),  # 055
    ("Password cambiata con successo", "Password changed successfully"),  # 056
    ("Password corretta", "Password is correct"),  # 057
    ("Password errata", "Password is incorrect"),  # 058
    ("Preferito aggiornato", "Favorite updated"),  # 059
    ("Richiesta fallita", "Request failed"),  # 060
    ("Richiesta inviata e risposta ricevuta", "Request sent and response received"),  # 061
    ("Richiesta inviata, ma peer non trovato in cache",
     "Request sent, but peer not found in cache"),  # 062
    ("Rete non supportata: {network}", "Unsupported network: {network}"),  # 063
    ("Reticulum non disponibile", "Reticulum not available"),  # 064
    ("Reticulum non disponibile", "Reticulum not available"),  # 065
    ("Rubrica non disponibile", "Address book not available"),  # 066
    ("Saldo da gateway {arg1}", "Balance from gateway {arg1}"),  # 067
    ("Saldo insufficiente: {balance_xrp:.6f} XRP",
     "Insufficient balance: {balance_xrp:.6f} XRP"),  # 068
    ("Sequence non valida", "Invalid sequence"),  # 069
    ("Stato salvato", "State saved"),  # 070
    ("Storico da gateway {arg1}", "History from gateway {arg1}"),  # 071
    ("Su XRP la revoca dell'autorizzazione da parte dell'issuer non è supportata "
     "direttamente. Il trustor deve rimuovere la trustline (limit=0).",
     "On XRP, revoking authorization by the issuer is not directly supported. "
     "The trustor must remove the trustline (limit=0)."),  # 072
    ("Passato a '{name}'", "Switched to '{name}'"),  # 073
    ("Test completato: {successful}/{tested} gateway hanno risposto",
     "Test completed: {successful}/{tested} gateways responded"),  # 074
    ("Transazione fallita: {result_code}", "Transaction failed: {result_code}"),  # 075
    ("Transazione inviata via gateway", "Transaction sent via gateway"),  # 076
    ("Transazione inviata via gateway {arg1}",
     "Transaction sent via gateway {arg1}"),  # 077
    ("Trustline {asset} non trovata", "Trustline {asset} not found"),  # 078
    ("Trustlines da gateway {arg1}", "Trustlines from gateway {arg1}"),  # 079
    ("Wallet '{name}' creato", "Wallet '{name}' created"),  # 080
    ("Wallet '{name}' importato", "Wallet '{name}' imported"),  # 081
    ("Wallet '{name}' non trovato", "Wallet '{name}' not found"),  # 082
    ("Wallet '{name}' rimosso", "Wallet '{name}' removed"),  # 083
    ("XLM inviato", "XLM sent"),  # 084
    ("XLM testnet finanziato", "XLM testnet funded"),  # 085
    ("__SKIP__", "__SKIP__"),  # 086 (contiene backslash letterale)
    ("[{timestamp}] 📡 Testando: {name} ({gw_id})",
     "[{timestamp}] 📡 Testing: {name} ({gw_id})"),  # 087
    ("__SKIP__", "__SKIP__"),  # 088 (contiene backslash letterale)
    ("{amount} {token} inviato", "{amount} {token} sent"),  # 089
    ("{arg1:<38} {arg2:<6} {arg3:<10} {arg4:<14} {arg5:<14} {arg6:<5} {arg7:<9} {arg8:<6} {arg9:<15}",
     "{arg1:<38} {arg2:<6} {arg3:<10} {arg4:<14} {arg5:<14} {arg6:<5} {arg7:<9} {arg8:<6} {arg9:<15}"),  # 090
    ("{gid:<38} {hops_str:<6} {latency_str:<10} {xrp_str:<14} {stellar_str:<14} {rep:<5} {internet_icon:<9} {tor_str:<6} {last_seen_str:<15}",
     "{gid:<38} {hops_str:<6} {latency_str:<10} {xrp_str:<14} {stellar_str:<14} {rep:<5} {internet_icon:<9} {tor_str:<6} {last_seen_str:<15}"),  # 091
    ("⏰ Timeout attesa risposta ({timeout}s)", "⏰ Response timeout ({timeout}s)"),  # 092
    ("⚠️ Errore IP pubblico: {e}", "⚠️ Public IP error: {e}"),  # 093
    ("⚠️ Errore aggiornamento rubrica: {e}", "⚠️ Address book update error: {e}"),  # 094
    ("⚠️ Errore avvio metriche: {e}", "⚠️ Metrics start error: {e}"),  # 095
    ("⚠️ Errore avvio query loop: {e}", "⚠️ Query loop start error: {e}"),  # 096
    ("⚠️ Errore caricamento wallet '{active}': {e}",
     "⚠️ Wallet load error '{active}': {e}"),  # 097
    ("⚠️ Errore estrazione contatto: {e}", "⚠️ Contact extraction error: {e}"),  # 098
    ("⚠️ Errore inizializzazione rubrica: {e}", "⚠️ Address book init error: {e}"),  # 099
    ("⚠️ Errore invio Resource: {e}", "⚠️ Resource send error: {e}"),  # 100
    ("⚠️ Errore lettura wallet: {e}", "⚠️ Wallet read error: {e}"),  # 101
    ("⚠️ Errore normalizzazione trustline: {e}",
     "⚠️ Trustline normalization error: {e}"),  # 102
    ("⚠️ Errore parsing pacchetto: {e}", "⚠️ Packet parsing error: {e}"),  # 103
    ("⚠️ Errore rimozione da announce_cache: {e}",
     "⚠️ Remove from announce_cache error: {e}"),  # 104
    ("⚠️ Errore rimozione da gateway_peers: {e}",
     "⚠️ Remove from gateway_peers error: {e}"),  # 105
    ("⚠️ Errore salvataggio config: {e}", "⚠️ Config save error: {e}"),  # 106
    ("⚠️ Gateway già avviato (PID: {arg1})",
     "⚠️ Gateway already started (PID: {arg1})"),  # 107
    ("⚠️ Impossibile decifrare {active}, uso valori di default",
     "⚠️ Unable to decrypt {active}, using default values"),  # 108
    ("⚠️ Internet fallito ({e}), fallback a Reticulum",
     "⚠️ Internet failed ({e}), falling back to Reticulum"),  # 109
    ("⚠️ Metriche non disponibili", "⚠️ Metrics not available"),  # 110
    ("⚠️ Nome wallet attivo non valido: {active}",
     "⚠️ Invalid active wallet name: {active}"),  # 111
    ("⚠️ Wallet '{active}' non caricato (decifratura fallita)",
     "⚠️ Wallet '{active}' not loaded (decryption failed)"),  # 112
    ("✅ Account info estratta: {arg1}", "✅ Account info retrieved: {arg1}"),  # 113
    ("✅ Config aggiornato: internet = {arg1}", "✅ Config updated: internet = {arg1}"),  # 114
    ("✅ Gateway avviato (PID: {arg1})", "✅ Gateway started (PID: {arg1})"),  # 115
    ("✅ Resource ricevuto ({arg1} bytes)", "✅ Resource received ({arg1} bytes)"),  # 116
    ("✅ Passato al wallet: {name}", "✅ Switched to wallet: {name}"),  # 117
    ("✅ Wallet '{active}' caricato", "✅ Wallet '{active}' loaded"),  # 118
    ("✅ Wallet: {arg1} | Rete: {arg2} | Crypto: {final_crypto}",
     "✅ Wallet: {arg1} | Network: {arg2} | Crypto: {final_crypto}"),  # 119
    ("❌ Errore di cifratura: {e}", "❌ Encryption error: {e}"),  # 120
    ("❌ Errore cambio wallet: {e}", "❌ Error switching wallet: {e}"),  # 121
    ("❌ Errore dal gateway: {error_msg}", "❌ Gateway error: {error_msg}"),  # 122
    ("❌ Errore decodifica resource: {e}", "❌ Resource decode error: {e}"),  # 123
    ("❌ Errore lettura resource: {e}", "❌ Resource read error: {e}"),  # 124
    ("❌ Errore nell'avvio del gateway", "❌ Error starting the gateway"),  # 125
    ("❌ Errore resource: {resource_error}", "❌ Resource error: {resource_error}"),  # 126
    ("❌ Errore richiesta Reticulum: {e}", "❌ Reticulum request error: {e}"),  # 127
    ("❌ Errore salvataggio config TOR: {e}", "❌ TOR config save error: {e}"),  # 128
    ("❌ Identity del gateway non trovata", "❌ Gateway identity not found"),  # 129
    ("❌ Percorso non valido: {dest}", "❌ Invalid path: {dest}"),  # 130
    ("❌ Percorso non valido: {source}", "❌ Invalid path: {source}"),  # 131
    ("❌ Metriche non disponibili", "❌ Metrics not available"),  # 132
    ("❌ Nessun gateway disponibile con Internet",
     "❌ No gateway available with Internet"),  # 133
    ("❌ Nessuna risposta dal gateway", "❌ No response from gateway"),  # 134
    ("❌ Nome wallet non valido: {name}", "❌ Invalid wallet name: {name}"),  # 135
    ("❌ Nome wallet vuoto", "❌ Empty wallet name"),  # 136
    ("❌ Percorso non valido: {wallet_file}", "❌ Invalid path: {wallet_file}"),  # 137
    ("❌ Reticulum non disponibile", "❌ Reticulum not available"),  # 138
    ("❌ Timeout connessione al gateway", "❌ Gateway connection timeout"),  # 139
    ("❌ Wallet cifrato ma nessuna password!", "❌ Wallet encrypted but no password!"),  # 140
    ("❌ {resource_error}", "❌ {resource_error}"),  # 141
    ("🌐 Gateway scelto: {arg1}", "🌐 Selected gateway: {arg1}"),  # 142
    ("🌐 Internet: ON", "🌐 Internet: ON"),  # 143
    ("🌐 Modalità internet: {arg1}", "🌐 Internet mode: {arg1}"),  # 144
    ("🌐 Rete: {arg1}", "🌐 Network: {arg1}"),  # 145
    ("🌐 Rete impostata a: {arg1}", "🌐 Network set to: {arg1}"),  # 146
    ("🌐 TOR disattivato, connessione diretta", "🌐 TOR disabled, direct connection"),  # 147
    ("📡 Avvio gateway Reticulum...", "📡 Starting Reticulum gateway..."),  # 148
    ("📡 Internet OFF - invio via Reticulum", "📡 Internet OFF - sending via Reticulum"),  # 149
    ("📡 Internet OFF - uso Reticulum per il saldo",
     "📡 Internet OFF - using Reticulum for balance"),  # 150
    ("📡 Internet: OFF (usa Reticulum)", "📡 Internet: OFF (uses Reticulum)"),  # 151
    ("📡 Invio TrustSet firmata via Reticulum a {arg1}",
     "📡 Sending signed TrustSet via Reticulum to {arg1}"),  # 152
    ("📡 Invio transazione via Reticulum a {arg1}",
     "📡 Sending transaction via Reticulum to {arg1}"),  # 153
    ("📡 Metriche gateway avviate", "📡 Gateway metrics started"),  # 154
    ("📡 Metriche create e collegate (nome: {gateway_name})",
     "📡 Metrics created and linked (name: {gateway_name})"),  # 155
    ("📡 Reticulum attivo per tutta la sessione",
     "📡 Reticulum active for the whole session"),  # 156
    ("📡 Richiesta account info via Reticulum a {arg1}",
     "📡 Account info request via Reticulum to {arg1}"),  # 157
    ("📡 Richiesta saldo via Reticulum a {arg1}",
     "📡 Balance request via Reticulum to {arg1}"),  # 158
    ("📡 Richiesta storico via Reticulum a {arg1}",
     "📡 History request via Reticulum to {arg1}"),  # 159
    ("📡 Richiesta trustlines via Reticulum a {arg1}",
     "📡 Trustlines request via Reticulum to {arg1}"),  # 160
    ("📤 Resource inviato ({arg1} bytes)", "📤 Resource sent ({arg1} bytes)"),  # 161
    ("📤 Richiesta grande ({arg1} bytes), invio via Resource...",
     "📤 Large request ({arg1} bytes), sending via Resource..."),  # 162
    ("📤 Richiesta inviata a {arg1}... (pacchetto, {arg2} bytes)",
     "📤 Request sent to {arg1}... (packet, {arg2} bytes)"),  # 163
    ("📤 Richiesta inviata a {arg1}... ({arg2} bytes)",
     "📤 Request sent to {arg1}... ({arg2} bytes)"),  # 164
    ("📥 Pacchetto ricevuto: {arg1}", "📥 Packet received: {arg1}"),  # 165
    ("📥 Ricezione resource iniziata ({arg1} bytes)",
     "📥 Resource reception started ({arg1} bytes)"),  # 166
    ("📥 Risposta RAW: {arg1}", "📥 RAW response: {arg1}"),  # 167
    ("🔗 Link chiuso dopo risposta", "🔗 Link closed after response"),  # 168
    ("🧅 Config TOR aggiornato: {arg1}", "🧅 TOR config updated: {arg1}"),  # 169
    ("🧅 TOR ON: NESSUN gateway con TOR + Internet disponibile!",
     "🧅 TOR ON: NO gateway with TOR + Internet available!"),  # 170
    ("🧅 TOR ON: gateway con TOR: {arg1}", "🧅 TOR ON: gateway with TOR: {arg1}"),  # 171
    ("🧅 TOR ON: usando gateway con TOR: {arg1}",
     "🧅 TOR ON: using gateway with TOR: {arg1}"),  # 172
    ("🧅 TOR attivo su localhost:{arg1}", "🧅 TOR active on localhost:{arg1}"),  # 173
    ("🧅 TOR attivo: proxy su {proxy}", "🧅 TOR active: proxy on {proxy}"),  # 174
    ("🧅 TOR: OFF", "🧅 TOR: OFF"),  # 175
    ("🪙 Crypto impostata a: {saved_crypto}", "🪙 Crypto set to: {saved_crypto}"),  # 176
    ("🪙 Crypto: {saved_crypto}", "🪙 Crypto: {saved_crypto}"),  # 177
]


def main():
    it = json.loads(IT_PATH.read_text(encoding="utf-8"))
    en = json.loads(EN_PATH.read_text(encoding="utf-8"))
    backend = it.get("backend", {})

    already = sum(
        1
        for sec, entries in backend.items()
        for slug, text in entries.items()
        if en.get("backend", {}).get(sec, {}).get(slug) != text
    )
    if already:
        raise SystemExit("❌ Traduzioni già applicate (script one-shot).")

    texts = sorted({t for sec in backend.values() for t in sec.values()})
    if len(texts) != len(PAIRS):
        raise SystemExit(f"❌ Allineamento: testi={len(texts)} pairs={len(PAIRS)}")
    mapping = dict(zip(texts, PAIRS))

    applied = skipped = bad = missing = 0
    for sec, entries in backend.items():
        for slug, current in list(entries.items()):
            pair = mapping.get(current)
            if pair is None:
                missing += 1
                continue
            it_text, en_text = pair
            if it_text == "__SKIP__" and en_text == "__SKIP__":
                skipped += 1
                continue
            if set(PLACEHOLDER_RE.findall(it_text)) != set(PLACEHOLDER_RE.findall(en_text)):
                bad += 1
                print(f"⚠️ placeholder mismatch: {sec}.{slug}")
                continue
            it["backend"][sec][slug] = it_text
            en["backend"][sec][slug] = en_text
            applied += 1

    IT_PATH.write_text(
        json.dumps(it, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8"
    )
    EN_PATH.write_text(
        json.dumps(en, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(f"applicate={applied} skip={skipped} placeholder_errati={bad} senza_mapping={missing}")


if __name__ == "__main__":
    main()



