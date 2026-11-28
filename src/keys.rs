// src/keys.rs
//! Derivazione chiavi e indirizzi (Fase R1) — logica pura, testabile e senza FFI.
//!
//! - XRP : BIP39 -> BIP32 `m/44'/144'/0'/0/0` -> secp256k1 compresso -> base58check
//! - XLM : BIP39 -> SLIP-0010 Ed25519 `m/44'/148'/0'` -> StrKey (base32 + CRC16)
//!
//! Questa è l'unica fonte di verità per derivazione/indirizzi: i test in fondo
//! contengono i vettori "d'oro" generati dal codice Python esistente.

use bip39::{Language, Mnemonic};
use ed25519_dalek::SigningKey;
use hmac::{Hmac, Mac};
use ripemd::Ripemd160;
use secp256k1::{PublicKey, Scalar, Secp256k1, SecretKey};
use sha2::{Digest, Sha256, Sha512};

type HmacSha512 = Hmac<Sha512>;

const HARDENED: u32 = 0x8000_0000;

/// m/44'/144'/0'/0/0  (coin type 144 = XRP)
const BIP32_XRP_PATH: [u32; 5] = [44 | HARDENED, 144 | HARDENED, 0 | HARDENED, 0, 0];

/// m/44'/148'/0'  (SEP-0005, tutti gli indici hardened)
const SLIP10_XLM_PATH: [u32; 3] = [44 | HARDENED, 148 | HARDENED, 0 | HARDENED];

const STRKEY_VERSION_ACCOUNT: u8 = 0x30; // 48  -> "G..."
const STRKEY_VERSION_SEED: u8 = 0x90; // 144 -> "S..."

const B32_ALPHABET: &[u8; 32] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";

/// Alfabeto base58 di Ripple/XRPL (diverso da quello Bitcoin: per questo gli
/// indirizzi XRP iniziano con 'r' invece che con '1').
const RIPPLE_ALPHABET: &[u8; 58] = b"rpshnaf39wBUDNEGHJKLM4PQRST7VWXYZ2bcdeCg65jkm8oFqi1tuvAxyz";

fn base58_encode_alphabet(data: &[u8], alphabet: &[u8; 58]) -> String {
    if data.is_empty() {
        return String::new();
    }
    let mut input = data.to_vec();
    let zeros = input.iter().take_while(|&&b| b == 0).count();
    let mut encoded: Vec<u8> = Vec::new();
    let mut start = zeros;
    while start < input.len() {
        let mut remainder = 0u32;
        for byte in input.iter_mut().skip(start) {
            let acc = (remainder << 8) | *byte as u32;
            *byte = (acc / 58) as u8;
            remainder = acc % 58;
        }
        encoded.push(alphabet[remainder as usize]);
        while start < input.len() && input[start] == 0 {
            start += 1;
        }
    }
    for _ in 0..zeros {
        encoded.push(alphabet[0]);
    }
    encoded.reverse();
    String::from_utf8(encoded).expect("alfabeto base58 ASCII")
}

fn base58_decode_alphabet(value: &str, alphabet: &[u8; 58]) -> Option<Vec<u8>> {
    if value.is_empty() {
        return Some(Vec::new());
    }
    let mut table = [255u8; 128];
    for (index, &c) in alphabet.iter().enumerate() {
        table[c as usize] = index as u8;
    }
    let mut bytes: Vec<u8> = Vec::new(); // little-endian intermedio
    let mut zeros = 0usize;
    let mut started = false;
    for ch in value.bytes() {
        if !started && ch == alphabet[0] {
            zeros += 1;
            continue;
        }
        started = true;
        let index = ch as usize;
        if index >= table.len() || table[index] == 255 {
            return None;
        }
        let mut carry = table[index] as u32;
        for byte in bytes.iter_mut() {
            let acc = (*byte as u32) * 58 + carry;
            *byte = (acc & 0xff) as u8;
            carry = acc >> 8;
        }
        while carry > 0 {
            bytes.push((carry & 0xff) as u8);
            carry >>= 8;
        }
    }
    bytes.reverse();
    let mut out = vec![0u8; zeros];
    out.extend_from_slice(&bytes);
    Some(out)
}

// ============================================================
// PRIMITIVE
// ============================================================

fn hmac_sha512(key: &[u8], data: &[u8]) -> [u8; 64] {
    let mut mac = HmacSha512::new_from_slice(key).expect("HMAC accetta chiavi di qualsiasi lunghezza");
    mac.update(data);
    let out = mac.finalize().into_bytes();
    let mut buf = [0u8; 64];
    buf.copy_from_slice(&out);
    buf
}

fn sha256d(data: &[u8]) -> [u8; 32] {
    let first = Sha256::digest(data);
    let second = Sha256::digest(first);
    let mut out = [0u8; 32];
    out.copy_from_slice(&second);
    out
}

/// Seed BIP39 (PBKDF2-HMAC-SHA512, salt = "mnemonic" + passphrase).
pub fn bip39_seed(mnemonic: &str, passphrase: &str) -> Result<[u8; 64], String> {
    let parsed = Mnemonic::parse_in_normalized(Language::English, mnemonic)
        .map_err(|e| format!("Mnemonic non valida: {e}"))?;
    Ok(parsed.to_seed(passphrase))
}

// ---------- base58check ----------

fn base58check_encode(payload: &[u8]) -> String {
    let mut data = Vec::with_capacity(payload.len() + 4);
    data.extend_from_slice(payload);
    let checksum = sha256d(payload);
    data.extend_from_slice(&checksum[..4]);
    base58_encode_alphabet(&data, RIPPLE_ALPHABET)
}

fn base58check_decode(value: &str) -> Option<Vec<u8>> {
    let raw = base58_decode_alphabet(value, RIPPLE_ALPHABET)?;
    if raw.len() < 5 {
        return None;
    }
    let (payload, checksum) = raw.split_at(raw.len() - 4);
    if &sha256d(payload)[..4] != checksum {
        return None;
    }
    Some(payload.to_vec())
}

// ---------- base32 (RFC 4648, senza padding) ----------

fn base32_encode(data: &[u8]) -> String {
    let mut out = String::with_capacity((data.len() * 8 + 4) / 5);
    let mut buffer: u32 = 0;
    let mut bits: u32 = 0;
    for &byte in data {
        buffer = (buffer << 8) | byte as u32;
        bits += 8;
        while bits >= 5 {
            bits -= 5;
            out.push(B32_ALPHABET[((buffer >> bits) & 0x1f) as usize] as char);
        }
    }
    if bits > 0 {
        out.push(B32_ALPHABET[((buffer << (5 - bits)) & 0x1f) as usize] as char);
    }
    out
}

fn base32_decode(value: &str) -> Option<Vec<u8>> {
    let mut out = Vec::with_capacity(value.len() * 5 / 8);
    let mut buffer: u32 = 0;
    let mut bits: u32 = 0;
    for ch in value.bytes() {
        let c = ch.to_ascii_uppercase();
        let digit = match c {
            b'A'..=b'Z' => c - b'A',
            b'2'..=b'7' => c - b'2' + 26,
            _ => return None,
        } as u32;
        buffer = (buffer << 5) | digit;
        bits += 5;
        if bits >= 8 {
            bits -= 8;
            out.push(((buffer >> bits) & 0xff) as u8);
        }
    }
    Some(out)
}

// ---------- CRC16-XModem (per StrKey Stellar) ----------

fn crc16_xmodem(data: &[u8]) -> u16 {
    let mut crc: u16 = 0;
    for &byte in data {
        crc ^= (byte as u16) << 8;
        for _ in 0..8 {
            if crc & 0x8000 != 0 {
                crc = (crc << 1) ^ 0x1021;
            } else {
                crc <<= 1;
            }
        }
    }
    crc
}

fn strkey_encode(version: u8, payload: &[u8]) -> String {
    let mut data = Vec::with_capacity(1 + payload.len() + 2);
    data.push(version);
    data.extend_from_slice(payload);
    let crc = crc16_xmodem(&data);
    data.extend_from_slice(&crc.to_le_bytes());
    base32_encode(&data)
}

fn strkey_decode(value: &str) -> Option<(u8, Vec<u8>)> {
    let raw = base32_decode(value)?;
    if raw.len() < 3 {
        return None;
    }
    let (data, checksum) = raw.split_at(raw.len() - 2);
    let crc = crc16_xmodem(data);
    if &crc.to_le_bytes()[..] != checksum {
        return None;
    }
    Some((data[0], data[1..].to_vec()))
}

// ============================================================
// BIP32 (secp256k1) — XRP
// ============================================================

struct ExtKey {
    key: SecretKey,
    chain: [u8; 32],
}

fn bip32_master(seed: &[u8]) -> Result<ExtKey, String> {
    let i = hmac_sha512(b"Bitcoin seed", seed);
    let mut il = [0u8; 32];
    il.copy_from_slice(&i[..32]);
    let mut chain = [0u8; 32];
    chain.copy_from_slice(&i[32..]);
    let key = SecretKey::from_slice(&il)
        .map_err(|e| format!("Chiave master BIP32 non valida: {e}"))?;
    Ok(ExtKey { key, chain })
}

fn bip32_ckd_priv(parent: &ExtKey, index: u32) -> Result<ExtKey, String> {
    let mut data = Vec::with_capacity(37);
    if index & HARDENED != 0 {
        data.push(0u8);
        data.extend_from_slice(&parent.key.secret_bytes());
    } else {
        let secp = Secp256k1::new();
        let pubkey = PublicKey::from_secret_key(&secp, &parent.key);
        data.extend_from_slice(&pubkey.serialize());
    }
    data.extend_from_slice(&index.to_be_bytes());

    let i = hmac_sha512(&parent.chain, &data);
    let mut il = [0u8; 32];
    il.copy_from_slice(&i[..32]);
    let mut chain = [0u8; 32];
    chain.copy_from_slice(&i[32..]);

    let tweak = Scalar::from_be_bytes(il).map_err(|_| "Tweak BIP32 fuori range".to_string())?;
    let child = parent
        .key
        .add_tweak(&tweak)
        .map_err(|e| format!("Derivazione BIP32 fallita: {e}"))?;
    Ok(ExtKey { key: child, chain })
}

fn bip32_derive(seed: &[u8], path: &[u32]) -> Result<ExtKey, String> {
    let mut key = bip32_master(seed)?;
    for &index in path {
        key = bip32_ckd_priv(&key, index)?;
    }
    Ok(key)
}

// ============================================================
// SLIP-0010 (Ed25519) — XLM / SEP-0005
// ============================================================

fn slip10_derive_ed25519(seed: &[u8], path: &[u32]) -> [u8; 32] {
    let i = hmac_sha512(b"ed25519 seed", seed);
    let mut key = [0u8; 32];
    key.copy_from_slice(&i[..32]);
    let mut chain = [0u8; 32];
    chain.copy_from_slice(&i[32..]);

    for &index in path {
        let hardened_index = index | HARDENED;
        let mut data = Vec::with_capacity(37);
        data.push(0u8);
        data.extend_from_slice(&key);
        data.extend_from_slice(&hardened_index.to_be_bytes());
        let next = hmac_sha512(&chain, &data);
        key.copy_from_slice(&next[..32]);
        chain.copy_from_slice(&next[32..]);
    }
    key
}

// ============================================================
// INDIRIZZI
// ============================================================

/// Indirizzo classico XRP: base58check(0x00 || RIPEMD160(SHA256(pubkey_compresso))).
pub fn xrp_address_from_public_key(public_key: &[u8]) -> String {
    let sha = Sha256::digest(public_key);
    let ripe = Ripemd160::digest(sha);
    let mut payload = Vec::with_capacity(21);
    payload.push(0x00);
    payload.extend_from_slice(&ripe);
    base58check_encode(&payload)
}

pub fn xlm_strkey_seed(seed: &[u8; 32]) -> String {
    strkey_encode(STRKEY_VERSION_SEED, seed)
}

pub fn xlm_strkey_account(public_key: &[u8; 32]) -> String {
    strkey_encode(STRKEY_VERSION_ACCOUNT, public_key)
}

// ============================================================
// API PUBBLICA (usata dalle pyfunction e dai test)
// ============================================================

/// Mnemonic -> (private_key_hex, public_key_compresso_hex, indirizzo_XRP).
pub fn xrp_wallet_from_mnemonic(
    mnemonic: &str,
    passphrase: &str,
) -> Result<(String, String, String), String> {
    let seed = bip39_seed(mnemonic, passphrase)?;
    let ext = bip32_derive(&seed, &BIP32_XRP_PATH)?;
    let secp = Secp256k1::new();
    let pubkey = PublicKey::from_secret_key(&secp, &ext.key);
    let public_bytes = pubkey.serialize();
    let address = xrp_address_from_public_key(&public_bytes);
    Ok((
        hex::encode(ext.key.secret_bytes()),
        hex::encode(public_bytes),
        address,
    ))
}

/// Private key (32 byte hex) -> (public_key_compresso_hex, indirizzo_XRP).
pub fn xrp_wallet_from_private_key(private_key_hex: &str) -> Result<(String, String), String> {
    let bytes = hex::decode(private_key_hex.trim())
        .map_err(|e| format!("Private key non esadecimale: {e}"))?;
    let key =
        SecretKey::from_slice(&bytes).map_err(|e| format!("Private key non valida: {e}"))?;
    let secp = Secp256k1::new();
    let pubkey = PublicKey::from_secret_key(&secp, &key);
    let public_bytes = pubkey.serialize();
    let address = xrp_address_from_public_key(&public_bytes);
    Ok((hex::encode(public_bytes), address))
}

/// Mnemonic -> (secret StrKey "S...", indirizzo StrKey "G...").
pub fn xlm_wallet_from_mnemonic(
    mnemonic: &str,
    passphrase: &str,
) -> Result<(String, String), String> {
    let seed = bip39_seed(mnemonic, passphrase)?;
    let key = slip10_derive_ed25519(&seed, &SLIP10_XLM_PATH);
    Ok(wallet_from_ed25519_seed(&key))
}

/// Seed Ed25519 (32 byte hex) -> (secret StrKey "S...", indirizzo StrKey "G...").
pub fn xlm_wallet_from_seed_hex(seed_hex: &str) -> Result<(String, String), String> {
    let bytes =
        hex::decode(seed_hex.trim()).map_err(|e| format!("Seed non esadecimale: {e}"))?;
    if bytes.len() != 32 {
        return Err("Il seed Ed25519 deve essere di 32 byte".to_string());
    }
    let mut seed = [0u8; 32];
    seed.copy_from_slice(&bytes);
    Ok(wallet_from_ed25519_seed(&seed))
}

fn wallet_from_ed25519_seed(seed: &[u8; 32]) -> (String, String) {
    let signing_key = SigningKey::from_bytes(seed);
    let public_key = signing_key.verifying_key().to_bytes();
    (xlm_strkey_seed(seed), xlm_strkey_account(&public_key))
}

pub fn validate_xrp_address(address: &str) -> bool {
    match base58check_decode(address) {
        Some(payload) => payload.len() == 21 && payload[0] == 0x00,
        None => false,
    }
}

pub fn validate_xlm_address(address: &str) -> bool {
    match strkey_decode(address) {
        Some((version, data)) => version == STRKEY_VERSION_ACCOUNT && data.len() == 32,
        None => false,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    // Vettori "d'oro" generati dal codice Python esistente (venv, xrpl-py/stellar-sdk/bip32/ecdsa).
    const MN1: &str = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
    const MN2: &str = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon art";

    #[test]
    fn xrp_vector_1() {
        let (priv_hex, pub_hex, address) = xrp_wallet_from_mnemonic(MN1, "").unwrap();
        assert_eq!(
            priv_hex,
            "90802a50aa84efb6cdb225f17c27616ea94048c179142fecf03f4712a07ea7a4"
        );
        assert_eq!(
            pub_hex,
            "031d68bc1a142e6766b2bdfb006ccfe135ef2e0e2e94abb5cf5c9ab6104776fbae"
        );
        assert_eq!(address, "rHsMGQEkVNJmpGWs8XUBoTBiAAbwxZN5v3");
    }

    #[test]
    fn xrp_vector_2() {
        let (priv_hex, pub_hex, address) = xrp_wallet_from_mnemonic(MN2, "").unwrap();
        assert_eq!(
            priv_hex,
            "b6f3c1aaf5c005a2838b864c73fb00de0432a1ebb8e1c0e696f95c11c0fc6457"
        );
        assert_eq!(
            pub_hex,
            "03543b859ff40bf433302d20a322db4ead92d112f6c20f52864468262e083dc9ee"
        );
        assert_eq!(address, "rKxpJQ6hLWYbo7p1oo7WHjrcrRFv1TUQeC");
    }

    #[test]
    fn xlm_vector_1() {
        let (secret, address) = xlm_wallet_from_mnemonic(MN1, "").unwrap();
        assert_eq!(
            secret,
            "SBUV3MRWKNS6AYKZ6E6MOUVF2OYMON3MIUASWL3JLY5E3ISDJFELYBRZ"
        );
        assert_eq!(
            address,
            "GB3JDWCQJCWMJ3IILWIGDTQJJC5567PGVEVXSCVPEQOTDN64VJBDQBYX"
        );
    }

    #[test]
    fn xlm_vector_2() {
        let (secret, address) = xlm_wallet_from_mnemonic(MN2, "").unwrap();
        assert_eq!(
            secret,
            "SDJPGZWJUCCGAU7AONCQH4O2STD725OLHPO2GPJZJC2GWG35BAGK6XS5"
        );
        assert_eq!(
            address,
            "GB3TCCIC6KLYKM72PX7KA6RNYC2BHC7DQYDMEAAN7PDMUZQD7UKJGSSY"
        );
    }

    #[test]
    fn private_key_matches_mnemonic() {
        let (priv_hex, pub_hex, address) = xrp_wallet_from_mnemonic(MN1, "").unwrap();
        let (pub_from_priv, addr_from_priv) = xrp_wallet_from_private_key(&priv_hex).unwrap();
        assert_eq!(pub_hex, pub_from_priv);
        assert_eq!(address, addr_from_priv);
    }

    #[test]
    fn xlm_seed_roundtrip() {
        // Il secret "S..." decodificato deve rigenerare lo stesso indirizzo "G...".
        let (secret, address) = xlm_wallet_from_mnemonic(MN1, "").unwrap();
        let (version, payload) = strkey_decode(&secret).unwrap();
        assert_eq!(version, STRKEY_VERSION_SEED);
        assert_eq!(payload.len(), 32);
        let seed_hex = hex::encode(&payload);
        let (secret2, address2) = xlm_wallet_from_seed_hex(&seed_hex).unwrap();
        assert_eq!(secret, secret2);
        assert_eq!(address, address2);
    }

    #[test]
    fn validators() {
        let (_, _, xrp_addr) = xrp_wallet_from_mnemonic(MN1, "").unwrap();
        assert!(validate_xrp_address(&xrp_addr));
        assert!(!validate_xrp_address("rInvalidAddress"));
        assert!(!validate_xrp_address(""));

        let (_, xlm_addr) = xlm_wallet_from_mnemonic(MN1, "").unwrap();
        assert!(validate_xlm_address(&xlm_addr));
        assert!(!validate_xlm_address("GInvalid"));
        assert!(!validate_xlm_address(""));
    }
}



