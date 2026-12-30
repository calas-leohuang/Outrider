#!/usr/bin/env python3
"""loop/operators.py — search-operator candidate scoping (LOOP_PROTOCOL §5.1, §6 step1).

An operator does NOT generate or rank designs and NEVER bypasses a guardrail. It only **scopes** the
deduped candidate pool that `_diverse_select` then picks N from (LOOP_PROTOCOL §5.3): it returns the
subset of candidates the operator searches over, and selection / forbid / diversity / real-synth all
still apply on top. So a wrong operator choice can waste part of a round but cannot collapse it (S5).

Pure logic on pre-computed replication `copies` (system-python testable; no torch / Config needed).

R2 menu:
  - OP-B        sweet-spot-bracket — interior-optimal: candidates within a copies window on BOTH sides
                of the current best (non-monotone optimum can lie either way, I6).
  - OP-C        broad-explore      — whole pool (R0/R1 behaviour); boundary / fallback.
  - OP-EXPLORE  structural re-sweep — COLLAPSE (best=baseline) or converged + high-headroom structural local optimum:
                whole pool, but build_round sets explore=True → _diverse_take structural diversity (farthest-first across groups).
  - OP-T        bottleneck-target  — assigned by the LLM after reading the vitis-log diag (bottleneck loop/II/bind_resource/warnings):
                whole pool; targeting is done at rerank time by the LLM-written "attack that loop" promote rule (not a mechanical
                scope here — the vitis_loop→pragma_label mapping is too fragile). Replaces the old "low-headroom freeze": if there is an
                attackable lever, OP-T, no freeze.
OP-A (boundary-push) routed to OP-C until R3; OP-D (freeze) handled upstream by `saturation.frozen_kernels`
(freeze only when the log confirms no lever; a frozen kernel is skipped outright, never reaches an operator). OP-EXPLORE/OP-T scope=broad (default branch).
"""
from __future__ import annotations

# OP-B window half-width as a multiplicative factor around the elite's copies.
# copies in [best/BRACKET, best*BRACKET] brackets both the more- and less-parallel side of the
# interior sweet spot while staying local (≈ ±3 unroll doublings).
BRACKET = 8

VALID_OPERATORS = ("OP-A", "OP-B", "OP-C", "OP-D", "OP-EXPLORE", "OP-T")


def bracket_range(best_copies: int, factor: int = BRACKET):
    """Inclusive [lo, hi] copies window for OP-B around the current best."""
    lo = max(1, best_copies // factor)
    hi = best_copies * factor
    return lo, hi


def scope_candidates(operator: str, cands, best_copies, factor: int = BRACKET):
    """Return the subset of `cands` the operator searches over.

    `cands`       : list of (item, copies). `item` is opaque (a (config, pred) pair in build_round;
                    anything in tests). `copies` is the design's replication cost (int) or None.
    `best_copies` : the kernel's current best-USABLE copies (None ⇒ no USABLE yet ⇒ fall back broad).

    Never returns empty: if an operator's window selects nothing it falls back to the whole pool, so
    the kernel always has candidates for `_diverse_select`.
    """
    if not cands:
        return cands

    if operator == "OP-B" and best_copies:
        lo, hi = bracket_range(best_copies, factor)
        sub = [(it, c) for it, c in cands if c is not None and lo <= c <= hi]
        return sub or cands                                   # empty bracket → broad fallback

    if operator == "OP-A" and best_copies:                    # deferred (routed to OP-C in MVP)
        sub = [(it, c) for it, c in cands if c is not None and c > best_copies]
        return sub or cands

    # OP-C broad (and any unknown / OP-D-that-slipped-through): the whole pool.
    return cands
