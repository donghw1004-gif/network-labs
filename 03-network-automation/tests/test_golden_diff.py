"""Zero-hardcoding fabric validation: compare live operational state against baselines/golden.json."""
import json
import pytest
from deepdiff import DeepDiff
from baseline import DEFAULT_BASELINE, collect_fabric_snapshot

GOLDEN = json.loads(DEFAULT_BASELINE.read_text()) if DEFAULT_BASELINE.exists() else {}


@pytest.fixture(scope="session")
def live_snapshot():
    assert GOLDEN, f"Run `python3 scripts/baseline.py capture` to generate {DEFAULT_BASELINE} first."
    return collect_fabric_snapshot()


@pytest.mark.parametrize("host", sorted(GOLDEN.keys()))
def test_matches_golden_baseline(live_snapshot, host):
    diff = DeepDiff(GOLDEN[host], live_snapshot.get(host, {}), ignore_order=True)
    assert not diff, f"\nOperational drift detected on {host}:\n{diff.to_json(indent=2)}"
