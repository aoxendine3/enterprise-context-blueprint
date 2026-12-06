mod hybrid_pq;

use rayon::prelude::*;
use sha2::{Sha256, Digest};
use std::fs;
use std::time::Instant;

fn main() {
    let file_content = fs::read_to_string("../../../ops/scripts/agent_speak.sh")
        .expect("Failed to read target file");
    
    let swarm_size: u64 = 25_000_000;
    
    println!("Initiating Bare-Metal Cryptographic Swarm...");
    println!("Target Payload Size: {} bytes", file_content.len());
    println!("Swarm Operations: {}", swarm_size);
    
    let start = Instant::now();
    
    let assimilated: usize = (0..swarm_size).into_par_iter().map(|_| {
        let mut hasher = Sha256::new();
        hasher.update(file_content.as_bytes());
        let result = hasher.finalize();
        if result[0] != 0 { 1 } else { 0 }
    }).sum();
    
    let duration = start.elapsed();
    let throughput = swarm_size as f64 / duration.as_secs_f64();
    
    println!("========================================");
    println!("Total Execution Time: {:.5} seconds", duration.as_secs_f64());
    println!("Throughput: {:.0} hashes/sec", throughput);
    println!("Assimilated (Non-Zero Hashed Nodes): {}", assimilated);
    println!("========================================");
}

pub fn verify_ed25519_strict(
    payload: &[u8],
    sig_bytes: &[u8],
    verifying_key: &ed25519_dalek::VerifyingKey,
) -> Result<(), &'static str> {
    if sig_bytes.len() != 64 {
        return Err("ED25519_MALFORMED_SIGNATURE_LENGTH");
    }
    let arr: [u8; 64] = sig_bytes.try_into().map_err(|_| "ED25519_MALFORMED_SIGNATURE_LENGTH")?;
    let sig = ed25519_dalek::Signature::from_bytes(&arr);
    verifying_key
        .verify_strict(payload, &sig)
        .map_err(|_| "ED25519_SIGNATURE_INVALID")
}

#[cfg(test)]
mod tests {
    use super::*;
    use ed25519_dalek::{Signer, SigningKey, VerifyingKey};

    fn hex_to_bytes<const N: usize>(s: &str) -> [u8; N] {
        let mut out = [0u8; N];
        for i in 0..N {
            out[i] = u8::from_str_radix(&s[2 * i..2 * i + 2], 16).unwrap();
        }
        out
    }

    #[test]
    fn test_ed25519_rfc8032_vector1_and_tamper_wrong_key_malformed() {
        // RFC 8032 Section 7.1 Test Vector 1 (empty message)
        let sk_bytes = hex_to_bytes::<32>("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60");
        let pk_bytes = hex_to_bytes::<32>("d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a");
        let rfc_sig = hex_to_bytes::<64>(
            "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b",
        );

        let signing_key = SigningKey::from_bytes(&sk_bytes);
        let verifying_key = VerifyingKey::from_bytes(&pk_bytes).unwrap();
        assert_eq!(signing_key.sign(b"").to_bytes(), rfc_sig);
        assert_eq!(verify_ed25519_strict(b"", &rfc_sig, &verifying_key), Ok(()));

        // 1-byte tamper in payload
        assert_eq!(verify_ed25519_strict(b"\x00", &rfc_sig, &verifying_key), Err("ED25519_SIGNATURE_INVALID"));

        // 1-bit tamper in signature
        let mut bad_sig = rfc_sig;
        bad_sig[0] ^= 0x01;
        assert_eq!(verify_ed25519_strict(b"", &bad_sig, &verifying_key), Err("ED25519_SIGNATURE_INVALID"));

        // Wrong key
        let wrong_key = SigningKey::from_bytes(&[9u8; 32]).verifying_key();
        assert_eq!(verify_ed25519_strict(b"", &rfc_sig, &wrong_key), Err("ED25519_SIGNATURE_INVALID"));

        // Malformed length
        assert_eq!(verify_ed25519_strict(b"", &rfc_sig[..63], &verifying_key), Err("ED25519_MALFORMED_SIGNATURE_LENGTH"));
    }
}
