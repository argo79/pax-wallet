// src/sign.rs
//! Firma crittografica (Fase R2) — logica pura e testabile.
//!
//! - XRP secp256k1: digest = SHA512(msg)[:32], ECDSA RFC6979 (SHA256), DER low-S
//! - XRP ed25519  : firma raw del messaggio (private key "ED"+hex)
//! - XLM ed25519  : firma del transaction hash (32 byte)

use ed25519_dalek::{Signer, SigningKey};
use secp256k1::{Message, Secp256k1, SecretKey};
use sha2::{Digest, Sha512};

/// Firma un messaggio XRP con secp256k1 (equivalente a xrpl-py secp256k1.sign).
pub fn sign_xrp_secp256k1(message: &[u8], private_key: &[u8; 32]) -> Result<String, String> {
    let digest = Sha512::digest(message);
    let msg = Message::from_slice(&digest[..32]).map_err(|e| format!("digest: {e}"))?;
    let secp = Secp256k1::new();
    let secret = SecretKey::from_slice(private_key).map_err(|e| format!("private key: {e}"))?;
    let signature = secp.sign_ecdsa(&msg, &secret);
    Ok(hex::encode(signature.serialize_der()).to_uppercase())
}

/// Firma un messaggio XRP con ed25519 (equivalente a xrpl-py ed25519.sign).
pub fn sign_xrp_ed25519(message: &[u8], seed: &[u8; 32]) -> String {
    let signing_key = SigningKey::from_bytes(seed);
    hex::encode(signing_key.sign(message).to_bytes()).to_uppercase()
}

/// Firma un digest di 32 byte con ed25519 (usato per gli hash delle transazioni XLM).
pub fn sign_ed25519_digest(digest: &[u8], seed: &[u8; 32]) -> String {
    let signing_key = SigningKey::from_bytes(seed);
    hex::encode(signing_key.sign(digest).to_bytes())
}

fn parse_seed(hex_str: &str) -> Result<[u8; 32], String> {
    let bytes = hex::decode(hex_str.trim()).map_err(|e| format!("hex: {e}"))?;
    if bytes.len() != 32 {
        return Err(format!("attesi 32 byte, trovati {}", bytes.len()));
    }
    let mut out = [0u8; 32];
    out.copy_from_slice(&bytes);
    Ok(out)
}

/// Firma un messaggio XRP partendo da hex, scegliendo l'algoritmo.
///
/// `private_key_hex` per ed25519 può avere il prefisso "ED" (formato xrpl).
pub fn sign_xrp_message(
    message_hex: &str,
    private_key_hex: &str,
    algorithm: &str,
) -> Result<String, String> {
    let message = hex::decode(message_hex.trim()).map_err(|e| format!("message hex: {e}"))?;
    if algorithm.eq_ignore_ascii_case("ed25519") {
        let trimmed = private_key_hex.trim();
        let raw = trimmed
            .strip_prefix("ED")
            .or_else(|| trimmed.strip_prefix("ed"))
            .unwrap_or(trimmed);
        let seed = parse_seed(raw)?;
        Ok(sign_xrp_ed25519(&message, &seed))
    } else {
        let seed = parse_seed(private_key_hex)?;
        sign_xrp_secp256k1(&message, &seed)
    }
}

pub fn sign_digest_ed25519(digest_hex: &str, seed_hex: &str) -> Result<String, String> {
    let digest = hex::decode(digest_hex.trim()).map_err(|e| format!("digest hex: {e}"))?;
    let seed = parse_seed(seed_hex)?;
    Ok(sign_ed25519_digest(&digest, &seed))
}

#[cfg(test)]
mod tests {
    use super::*;

    // Test di coerenza interna: firme deterministiche e verificabili.
    #[test]
    fn secp256k1_is_deterministic_and_der() {
        let sk = [0x11u8; 32];
        let a = sign_xrp_secp256k1(b"hello world", &sk).unwrap();
        let b = sign_xrp_secp256k1(b"hello world", &sk).unwrap();
        assert_eq!(a, b);
        assert!(a.starts_with("30"));
        // low-S: il primo byte di R non è un discriminante affidabile, ma la DER è stabile
        assert!(a.len() > 60);
    }

    #[test]
    fn ed25519_is_deterministic() {
        let seed = [0x22u8; 32];
        let a = sign_xrp_ed25519(b"hello world", &seed);
        let b = sign_xrp_ed25519(b"hello world", &seed);
        assert_eq!(a, b);
        assert_eq!(a.len(), 128);
    }

    #[test]
    fn ed_prefix_is_accepted() {
        let seed = [0x33u8; 32];
        let hex_seed = hex::encode(seed);
        let a = sign_xrp_message("68656c6c6f", &format!("ED{hex_seed}"), "ed25519").unwrap();
        let b = sign_xrp_ed25519(b"hello", &seed);
        assert_eq!(a, b);
    }
}
