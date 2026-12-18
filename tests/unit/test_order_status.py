import pytest

from app.db.enums import OrderStatus as S
from app.domain.order_status import (
    ACTIVE_STATUSES,
    ALLOWED_TRANSITIONS,
    TERMINAL_STATUSES,
    USER_CANCELLABLE_STATUSES,
    InvalidOrderTransitionError,
    can_transition,
    ensure_transition,
)


def test_every_status_has_transition_entry():
    assert set(ALLOWED_TRANSITIONS) == set(S)


def test_terminal_statuses():
    assert TERMINAL_STATUSES == {S.COMPLETED, S.FAILED, S.REFUNDED}
    assert not (ACTIVE_STATUSES & TERMINAL_STATUSES)


def test_happy_path():
    path = [S.CREATED, S.FUNDS_RESERVED, S.PURCHASING, S.WAITING_SMS, S.SMS_RECEIVED, S.COMPLETED]
    for a, b in zip(path, path[1:], strict=False):
        ensure_transition(a, b)


def test_refund_paths():
    assert can_transition(S.WAITING_SMS, S.EXPIRED)
    assert can_transition(S.EXPIRED, S.REFUNDED)
    assert can_transition(S.CANCELLED, S.REFUNDED)


@pytest.mark.parametrize(
    ("a", "b"),
    [
        (S.SMS_RECEIVED, S.CANCELLED),  # cannot cancel after the code arrived
        (S.SMS_RECEIVED, S.REFUNDED),
        (S.COMPLETED, S.REFUNDED),
        (S.REFUNDED, S.REFUNDED),
        (S.CREATED, S.WAITING_SMS),  # funds must be reserved first
        (S.FAILED, S.FUNDS_RESERVED),
    ],
)
def test_forbidden(a, b):
    with pytest.raises(InvalidOrderTransitionError):
        ensure_transition(a, b)


def test_cancel_only_while_waiting():
    assert USER_CANCELLABLE_STATUSES == {S.WAITING_SMS}
