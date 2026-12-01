/-!
# MTPO State-Transition & Inverse-Recovery Theorem

NOTE: `lean` / `lake` is not installed in the local verification environment;
this file is provided as a Lean 4 formalization alongside the Z3-verified
`QF_ALIA` model in `core/ops/security/state_inverse_recovery.smt2`
(verified `unsat` under Z3 4.16.0). Do not cite `lake build` as having run
unless executed in an environment with Lean 4 installed.
-/

namespace Mtpo

/-- Keyed integer state store. -/
abbrev State := Nat -> Int

/-- Apply an additive compensable delta `d` at key `k`. -/
def applyDelta (s : State) (k : Nat) (d : Int) : State :=
  fun x => if x = k then s k + d else s x

/-- Apply the algebraic saga inverse `-d` at key `k`. -/
def applyInverse (s : State) (k : Nat) (d : Int) : State :=
  applyDelta s k (-d)

/-- Under non-interference (`addr_m ≠ addr_k`), applying a compensable delta
    at `addr_k`, an intervening write at `addr_m`, and then the saga inverse
    at `addr_k` restores `s0 addr_k` and preserves every key `j ≠ addr_m`. -/
theorem inverse_recovery_non_interfering
    (s0 : State) (addr_k addr_m : Nat) (d_k d_m : Int)
    (h_non_int : addr_m ≠ addr_k) :
    let s1 := applyDelta s0 addr_k d_k
    let s_mid := applyDelta s1 addr_m d_m
    let s_rec := applyInverse s_mid addr_k d_k
    forall j : Nat, j ≠ addr_m -> s_rec j = s0 j := by
  intro s1 s_mid s_rec j hj
  dsimp [s_rec, applyInverse, s_mid, s1, applyDelta]
  by_cases hjk : j = addr_k
  · subst hjk
    have hkm : addr_k ≠ addr_m := Ne.symm h_non_int
    simp [hkm, h_non_int]
    omega
  · simp [hjk, hj]

/-- Direct single-step inverse recovery when no intervening write occurs. -/
theorem inverse_recovery_direct
    (s0 : State) (addr_k : Nat) (d_k : Int) :
    let s1 := applyDelta s0 addr_k d_k
    let s_rec := applyInverse s1 addr_k d_k
    forall j : Nat, s_rec j = s0 j := by
  intro s1 s_rec j
  dsimp [s_rec, applyInverse, s1, applyDelta]
  by_cases hjk : j = addr_k
  · subst hjk
    simp
    omega
  · simp [hjk]

end Mtpo
