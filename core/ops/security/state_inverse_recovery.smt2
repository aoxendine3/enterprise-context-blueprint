; ==============================================================================
; MTPO STATE-TRANSITION & INVERSE-RECOVERY PROOF (QF_ALIA)
; Logic: QF_ALIA (arrays + linear integer arithmetic)   EXPECTED: unsat
;
; PURPOSE:
;   Proves that under explicit preconditions:
;     1. Compensability: the target operation on `addr_k` is an invertible
;        additive state delta `d_k` recorded in the append-only log `H[k]`.
;     2. Non-Interference: any intervening operation on `addr_m` satisfies
;        `addr_m != addr_k`.
;     3. Valid Index: `0 <= k < n`.
;   Applying the saga inverse `(- H[k])` to `addr_k` restores `S0[addr_k]`
;   and preserves every non-interfering key `j != addr_m` (`S_rec[j] = S0[j]`),
;   while keeping the trajectory log `H` strictly append-only.
;
; SCOPE:
;   Models integer-valued key-state transitions and non-interfering writes.
;   Does not claim recovery for non-compensable external side effects or
;   unlogged destructive overwrites (see state_inverse_recovery_non_compensable_cex.smt2).
; ==============================================================================
(set-logic QF_ALIA)

(declare-const S0    (Array Int Int))
(declare-const S1    (Array Int Int))
(declare-const S_mid (Array Int Int))
(declare-const S_rec (Array Int Int))

(declare-const H     (Array Int Int))
(declare-const H1    (Array Int Int))
(declare-const n     Int)
(declare-const n1    Int)
(declare-const k     Int)

(declare-const addr_k Int)
(declare-const addr_m Int)
(declare-const d_k    Int)
(declare-const d_m    Int)

; --- Preconditions ---
; 1. Valid log index k
(assert (>= n 0))
(assert (and (>= k 0) (< k n)))
; 2. Compensable delta recorded at H[k]
(assert (= (select H k) d_k))
; 3. Non-interference: intervening write targets a distinct key
(assert (distinct addr_m addr_k))

; --- Transition semantics ---
; Step 1: apply forward delta d_k at addr_k
(assert (= S1 (store S0 addr_k (+ (select S0 addr_k) d_k))))
; Step 2: intervening non-interfering write d_m at addr_m
(assert (= S_mid (store S1 addr_m (+ (select S1 addr_m) d_m))))
; Step 3: append-only saga inverse (- H[k]) to log and apply inverse to state
(assert (= H1 (store H n (- (select H k)))))
(assert (= n1 (+ n 1)))
(assert (= S_rec (store S_mid addr_k (+ (select S_mid addr_k) (- (select H k))))))

; --- Negation of recovery + log monotonicity at witness (i, j) ---
(declare-const i Int)
(declare-const j Int)
(assert (or (< n1 n)
            (and (>= i 0) (< i n) (distinct (select H1 i) (select H i)))
            (and (distinct j addr_m) (distinct (select S_rec j) (select S0 j)))))

(check-sat)
(exit)
