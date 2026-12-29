import pytest

from recovery_kit import Violation, exercise
from recovery_kit.search import reduce_failure
from tests.faults import FALSE_CONFIRMATION, OLD_FENCE, SEEDS
from tests.test_recovery import packet


@pytest.mark.parametrize(
    "seed", [*SEEDS, OLD_FENCE, FALSE_CONFIRMATION], ids=lambda s: s.adapter.__name__
)
def test_same_input_good_control_then_shortest_bad_replay(seed):
    data = packet(seed.fixture)
    exercise(data).assert_recovery_decisions()
    with pytest.raises(Violation) as bug:
        exercise(data, adapter_factory=seed.adapter).assert_recovery_decisions()
    assert bug.value.code == seed.code
    reduced = reduce_failure(data, seed.adapter)
    assert len(reduced["actions"]) == seed.shortest
    exercise(reduced).assert_recovery_decisions()
    assert reduced == reduce_failure(reduced, seed.adapter)
    with pytest.raises(Violation) as bug:
        exercise(reduced, adapter_factory=seed.adapter).assert_recovery_decisions()
    assert bug.value.code == seed.code
    assert bug.value.at == seed.shortest
