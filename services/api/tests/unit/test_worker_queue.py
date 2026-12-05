"""Unit tests for evaluator-independent worker queue policy."""

import pytest

from app.repositories.evaluation_job import retry_delay_seconds


def test_retry_delay_uses_capped_exponential_backoff() -> None:
    assert retry_delay_seconds(1, base_seconds=5, max_seconds=32) == 5
    assert retry_delay_seconds(2, base_seconds=5, max_seconds=32) == 10
    assert retry_delay_seconds(3, base_seconds=5, max_seconds=32) == 20
    assert retry_delay_seconds(4, base_seconds=5, max_seconds=32) == 32
    assert retry_delay_seconds(100, base_seconds=5, max_seconds=32) == 32


@pytest.mark.parametrize(
    ("attempts", "base_seconds", "max_seconds"),
    [(0, 5, 32), (1, 0, 32), (1, 5, 4)],
)
def test_retry_delay_rejects_invalid_parameters(
    attempts: int,
    base_seconds: int,
    max_seconds: int,
) -> None:
    with pytest.raises(ValueError):
        retry_delay_seconds(
            attempts,
            base_seconds=base_seconds,
            max_seconds=max_seconds,
        )
