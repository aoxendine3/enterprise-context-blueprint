; ==============================================================================
; MTPO NON-COMPENSABLE OPERATION COUNTEREXAMPLE (QF_ALIA)
; Logic: QF_ALIA (arrays + linear integer arithmetic)   EXPECTED: sat
;
; PURPOSE:
;   Demonstrates why compensability is a required precondition: if an
;   operation performs an unlogged destructive overwrite `S1[addr_k] := c`
;   (erasing the prior value `S0[addr_k]`), applying a fixed inverse delta
;   `inv_d` fails to recover `S0[addr_k]` (`sat` -> counterexample exists).
; ==============================================================================
(set-logic QF_ALIA)

(declare-const S0    (Array Int Int))
(declare-const S1    (Array Int Int))
(declare-const S_rec (Array Int Int))
(declare-const addr_k Int)
(declare-const c      Int)
(declare-const inv_d  Int)

; Unlogged destructive overwrite (does not depend on S0[addr_k])
(assert (= S1 (store S0 addr_k c)))
; Attempted recovery with fixed delta inv_d
(assert (= S_rec (store S1 addr_k (+ (select S1 addr_k) inv_d))))

; Witness failure to restore S0[addr_k]
(assert (distinct (select S_rec addr_k) (select S0 addr_k)))

(check-sat)
(exit)
