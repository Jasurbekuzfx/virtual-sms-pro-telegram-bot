"""Order state machine: the single source of truth for allowed status transitions."""

from __future__ import annotations

from app.db.enums import OrderStatus as S

ALLOWED_TRANSITIONS: dict[S, frozenset[S]] = {
    S.CREATED: frozenset({S.FUNDS_RESERVED, S.FAILED}),
    S.FUNDS_RESERVED: frozenset({S.PURCHASING, S.FAILED}),
    # PURCHASING may stay ambiguous (timeout) until reconciliation decides.
    S.PURCHASING: frozenset({S.WAITING_SMS, S.FAILED}),
    S.WAITING_SMS: frozenset({S.SMS_RECEIVED, S.CANCELLED, S.EXPIRED}),
    # More SMS may arrive after the first; the order completes when finished/closed.
    S.SMS_RECEIVED: frozenset({S.COMPLETED}),
    S.CANCELLED: frozenset({S.REFUNDED}),
    S.EXPIRED: frozenset({S.REFUNDED}),
    S.COMPLETED: frozenset(),
    S.FAILED: frozenset(),
    S.REFUNDED: frozenset(),
}

# Orders the worker must keep watching (polling / expiry / reconciliation).
ACTIVE_STATUSES: frozenset[S] = frozenset(
    {S.FUNDS_RESERVED, S.PURCHASING, S.WAITING_SMS, S.SMS_RECEIVED}
)
TERMINAL_STATUSES: frozenset[S] = frozenset(s for s, nxt in ALLOWED_TRANSITIONS.items() if not nxt)
# Statuses in which the user may press "Cancel" (provider rules are checked as well).
USER_CANCELLABLE_STATUSES: frozenset[S] = frozenset({S.WAITING_SMS})


class InvalidOrderTransitionError(ValueError):
    def __init__(self, current: S, target: S) -> None:
        super().__init__(f"Order cannot move from {current.value} to {target.value}")
        self.current = current
        self.target = target


def can_transition(current: S, target: S) -> bool:
    return target in ALLOWED_TRANSITIONS[current]


def ensure_transition(current: S, target: S) -> None:
    if not can_transition(current, target):
        raise InvalidOrderTransitionError(current, target)
