//! Hybrid Post-Quantum Signing: Ed25519 + ML-DSA-65 (NIST FIPS 204).
//! Both signatures must verify over the same domain-separated bytes.

use ed25519_dalek::{Signer as EdSigner, SigningKey as EdSigningKey, VerifyingKey as EdVerifyingKey};
use ml_dsa::{
    B32, EncodedSignature, EncodedVerifyingKey, MlDsa65, Signature as MlSignature,
    SigningKey as MlSigningKey, VerifyingKey as MlVerifyingKey,
};
use ml_dsa::signature::{Keypair as MlKeypairTrait, Signer as MlSigner, Verifier as MlVerifier};
use rand_core::{OsRng, RngCore};
use zeroize::Zeroize;

pub const HYBRID_VERSION_V1: u8 = 0x01;
pub const DOMAIN_LABEL: &[u8] = b"XORAS-HYBRID-PQ-V1";
pub const ALG_ID: &[u8] = b"ED25519+MLDSA65";
pub const ED_SIG_LEN: usize = 64;
pub const MLDSA65_SIG_LEN: usize = 3309;
pub const COMPOSITE_SIG_LEN: usize = 1 + ED_SIG_LEN + MLDSA65_SIG_LEN;
pub const ED_PK_LEN: usize = 32;
pub const MLDSA65_PK_LEN: usize = 1952;
pub const COMPOSITE_PK_LEN: usize = 1 + ED_PK_LEN + MLDSA65_PK_LEN;

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct HybridVerifyError;

/// Both secret keys are `ZeroizeOnDrop` in their own crates ("zeroize" feature),
/// so no manual `Drop` is needed here.
pub struct HybridKeypair {
    ed_sk: EdSigningKey,
    ml_sk: MlSigningKey<MlDsa65>,
    pub ed_pk: EdVerifyingKey,
    pub ml_pk: MlVerifyingKey<MlDsa65>,
}

pub fn bind_message(domain: &[u8], version: u8, msg: &[u8]) -> Vec<u8> {
    let mut out = Vec::with_capacity(8 + domain.len() + 1 + 8 + ALG_ID.len() + 8 + msg.len());
    out.extend_from_slice(&(domain.len() as u64).to_le_bytes());
    out.extend_from_slice(domain);
    out.push(version);
    out.extend_from_slice(&(ALG_ID.len() as u64).to_le_bytes());
    out.extend_from_slice(ALG_ID);
    out.extend_from_slice(&(msg.len() as u64).to_le_bytes());
    out.extend_from_slice(msg);
    out
}

impl HybridKeypair {
    pub fn generate() -> Self {
        let mut csprng = OsRng;
        let ed_sk = EdSigningKey::generate(&mut csprng);
        let ed_pk = ed_sk.verifying_key();
        let mut seed = B32::default();
        csprng.fill_bytes(&mut seed);
        let ml_sk = MlSigningKey::<MlDsa65>::from_seed(&seed);
        seed.zeroize();
        let ml_pk = ml_sk.verifying_key();
        Self { ed_sk, ml_sk, ed_pk, ml_pk }
    }

    pub fn encode_public_key(&self) -> Vec<u8> {
        let mut out = Vec::with_capacity(COMPOSITE_PK_LEN);
        out.push(HYBRID_VERSION_V1);
        out.extend_from_slice(self.ed_pk.as_bytes());
        let ml_enc: EncodedVerifyingKey<MlDsa65> = self.ml_pk.encode();
        out.extend_from_slice(ml_enc.as_slice());
        out
    }

    pub fn sign(&self, domain: &[u8], msg: &[u8]) -> Vec<u8> {
        let bound = bind_message(domain, HYBRID_VERSION_V1, msg);
        let ed_sig = self.ed_sk.sign(&bound);
        let ml_sig: MlSignature<MlDsa65> = self.ml_sk.sign(&bound);
        let ml_enc: EncodedSignature<MlDsa65> = ml_sig.encode();

        let mut out = Vec::with_capacity(COMPOSITE_SIG_LEN);
        out.push(HYBRID_VERSION_V1);
        out.extend_from_slice(&ed_sig.to_bytes());
        out.extend_from_slice(ml_enc.as_slice());
        out
    }
}

pub fn verify_hybrid(domain: &[u8], composite_pk: &[u8], msg: &[u8], composite_sig: &[u8]) -> Result<(), HybridVerifyError> {
    if composite_pk.len() != COMPOSITE_PK_LEN || composite_sig.len() != COMPOSITE_SIG_LEN {
        return Err(HybridVerifyError);
    }
    if composite_pk[0] != HYBRID_VERSION_V1 || composite_sig[0] != HYBRID_VERSION_V1 {
        return Err(HybridVerifyError);
    }

    let bound = bind_message(domain, HYBRID_VERSION_V1, msg);

    // Evaluate both halves every time without early-returning on decode/verify.
    let ed_ok = match (
        <[u8; ED_PK_LEN]>::try_from(&composite_pk[1..1 + ED_PK_LEN])
            .ok()
            .and_then(|b| EdVerifyingKey::from_bytes(&b).ok()),
        <[u8; ED_SIG_LEN]>::try_from(&composite_sig[1..1 + ED_SIG_LEN]).ok(),
    ) {
        (Some(ed_pk), Some(ed_sig_bytes)) => {
            let ed_sig = ed25519_dalek::Signature::from_bytes(&ed_sig_bytes);
            ed_pk.verify_strict(&bound, &ed_sig).is_ok()
        }
        _ => false,
    };

    let ml_ok = match (
        EncodedVerifyingKey::<MlDsa65>::try_from(&composite_pk[1 + ED_PK_LEN..]).ok(),
        EncodedSignature::<MlDsa65>::try_from(&composite_sig[1 + ED_SIG_LEN..])
            .ok()
            .and_then(|enc| MlSignature::<MlDsa65>::decode(&enc)),
    ) {
        (Some(ml_pk_enc), Some(ml_sig)) => {
            let ml_pk = MlVerifyingKey::<MlDsa65>::decode(&ml_pk_enc);
            ml_pk.verify(&bound, &ml_sig).is_ok()
        }
        _ => false,
    };

    if ed_ok && ml_ok {
        Ok(())
    } else {
        Err(HybridVerifyError)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_hybrid_sign_and_verify_roundtrip() {
        let kp = HybridKeypair::generate();
        let pk = kp.encode_public_key();
        let msg = b"XORAS-HYBRID-TEST-PAYLOAD";
        let sig = kp.sign(DOMAIN_LABEL, msg);
        assert_eq!(sig.len(), COMPOSITE_SIG_LEN);
        assert_eq!(verify_hybrid(DOMAIN_LABEL, &pk, msg, &sig), Ok(()));
    }

    /// Writes a valid (pk || sig || msg) seed for the libFuzzer corpus. Run on demand:
    /// `cargo test write_fuzz_seed -- --ignored`
    #[test]
    #[ignore = "writes the fuzz corpus seed; run explicitly before fuzzing"]
    fn write_fuzz_seed() {
        let kp = HybridKeypair::generate();
        let msg = b"XORAS-HYBRID-TEST-PAYLOAD";
        let seed = [kp.encode_public_key(), kp.sign(DOMAIN_LABEL, msg), msg.to_vec()].concat();
        let dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("fuzz/corpus/fuzz_hybrid_pq");
        std::fs::create_dir_all(&dir).unwrap();
        std::fs::write(dir.join("valid_seed.bin"), seed).unwrap();
    }

    #[test]
    fn test_poisoned_trust_and_stripping_attacks() {
        let kp1 = HybridKeypair::generate();
        let kp2 = HybridKeypair::generate();
        let pk1 = kp1.encode_public_key();
        let pk2 = kp2.encode_public_key();
        let msg = b"trusted-payload";
        let sig1 = kp1.sign(DOMAIN_LABEL, msg);
        let sig2 = kp1.sign(DOMAIN_LABEL, b"other-payload");

        // 1. Valid Ed25519 + corrupted ML-DSA
        let mut bad_ml = sig1.clone();
        bad_ml[1 + ED_SIG_LEN + 10] ^= 0x01;
        assert_eq!(verify_hybrid(DOMAIN_LABEL, &pk1, msg, &bad_ml), Err(HybridVerifyError));

        // 2. Valid ML-DSA + corrupted Ed25519
        let mut bad_ed = sig1.clone();
        bad_ed[5] ^= 0x01;
        assert_eq!(verify_hybrid(DOMAIN_LABEL, &pk1, msg, &bad_ed), Err(HybridVerifyError));

        // 3. 1-bit flip in message
        let mut bad_msg = msg.to_vec();
        bad_msg[0] ^= 0x01;
        assert_eq!(verify_hybrid(DOMAIN_LABEL, &pk1, &bad_msg, &sig1), Err(HybridVerifyError));

        // 4. Mix halves from different messages
        let mut mixed = sig1.clone();
        mixed[1 + ED_SIG_LEN..].copy_from_slice(&sig2[1 + ED_SIG_LEN..]);
        assert_eq!(verify_hybrid(DOMAIN_LABEL, &pk1, msg, &mixed), Err(HybridVerifyError));

        // 5. Wrong domain label
        assert_eq!(verify_hybrid(b"OTHER-DOMAIN", &pk1, msg, &sig1), Err(HybridVerifyError));

        // 6. Swapped key
        assert_eq!(verify_hybrid(DOMAIN_LABEL, &pk2, msg, &sig1), Err(HybridVerifyError));

        // 7. Stripping ML-DSA (Ed25519 alone) & stripping Ed25519 (ML-DSA alone)
        assert_eq!(verify_hybrid(DOMAIN_LABEL, &pk1, msg, &sig1[..1 + ED_SIG_LEN]), Err(HybridVerifyError));
        assert_eq!(verify_hybrid(DOMAIN_LABEL, &pk1, msg, &sig1[1 + ED_SIG_LEN..]), Err(HybridVerifyError));

        // 8. Version downgrade & trailing bytes & all-zeros ML-DSA
        let mut bad_ver = sig1.clone();
        bad_ver[0] = 0x02;
        assert_eq!(verify_hybrid(DOMAIN_LABEL, &pk1, msg, &bad_ver), Err(HybridVerifyError));

        let mut trailing = sig1.clone();
        trailing.push(0x00);
        assert_eq!(verify_hybrid(DOMAIN_LABEL, &pk1, msg, &trailing), Err(HybridVerifyError));

        let mut zero_ml = sig1.clone();
        zero_ml[1 + ED_SIG_LEN..].fill(0x00);
        assert_eq!(verify_hybrid(DOMAIN_LABEL, &pk1, msg, &zero_ml), Err(HybridVerifyError));
    }

    #[test]
    fn test_thick_fuzz_10000_and_boundary_attacks() {
        let kp = HybridKeypair::generate();
        let pk = kp.encode_public_key();
        let msg = b"fuzz-target";
        let sig = kp.sign(DOMAIN_LABEL, msg);

        // 1. All-ones ML-DSA half
        let mut ones_ml = sig.clone();
        ones_ml[1 + ED_SIG_LEN..].fill(0xFF);
        assert_eq!(verify_hybrid(DOMAIN_LABEL, &pk, msg, &ones_ml), Err(HybridVerifyError));

        // 2. composite_pk[0] version mismatch
        let mut bad_pk_ver = pk.clone();
        bad_pk_ver[0] = 0x02;
        assert_eq!(verify_hybrid(DOMAIN_LABEL, &bad_pk_ver, msg, &sig), Err(HybridVerifyError));

        // 3. Boundary PK and sig lengths (-1, +1, 1-byte, empty)
        assert_eq!(verify_hybrid(DOMAIN_LABEL, &pk[..COMPOSITE_PK_LEN - 1], msg, &sig), Err(HybridVerifyError));
        let mut pk_plus = pk.clone();
        pk_plus.push(0x00);
        assert_eq!(verify_hybrid(DOMAIN_LABEL, &pk_plus, msg, &sig), Err(HybridVerifyError));
        assert_eq!(verify_hybrid(DOMAIN_LABEL, &[0x01], msg, &sig), Err(HybridVerifyError));
        assert_eq!(verify_hybrid(DOMAIN_LABEL, &pk, msg, &sig[..COMPOSITE_SIG_LEN - 1]), Err(HybridVerifyError));
        assert_eq!(verify_hybrid(DOMAIN_LABEL, &pk, msg, &[0x01]), Err(HybridVerifyError));
        assert_eq!(verify_hybrid(DOMAIN_LABEL, &pk, msg, &[]), Err(HybridVerifyError));
        assert_eq!(verify_hybrid(DOMAIN_LABEL, &[], msg, &sig), Err(HybridVerifyError));

        // 4. Small-order / non-canonical Ed25519 public key bytes
        let mut small_order_pk = pk.clone();
        small_order_pk[1..1 + ED_PK_LEN].fill(0x00);
        small_order_pk[1] = 0x01; // identity point
        assert_eq!(verify_hybrid(DOMAIN_LABEL, &small_order_pk, msg, &sig), Err(HybridVerifyError));

        // 5. 10,000-case deterministic mutation fuzzing (0 panics)
        for i in 0..10_000usize {
            let mut mutated = sig.clone();
            let idx = (i.wrapping_mul(2654435761)) % mutated.len();
            mutated[idx] ^= ((i % 255) + 1) as u8;
            assert_eq!(verify_hybrid(DOMAIN_LABEL, &pk, msg, &mutated), Err(HybridVerifyError));
        }
    }
}
