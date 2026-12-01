"""06_run_batch.py must refuse to resume a data root under a different config."""

import importlib.util
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("run_batch_script",
                                              REPO_ROOT / "scripts" / "06_run_batch.py")
rb = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rb)


def test_config_is_pinned_on_first_run_and_enforced(tmp_path):
    v1 = REPO_ROOT / "configs" / "generation_v1.json"
    dist = REPO_ROOT / "configs" / "generation_v1_dist.json"
    assert rb.pin_config(tmp_path, v1)          # first run pins v1
    assert rb.pin_config(tmp_path, v1)          # resuming with v1 is fine
    assert not rb.pin_config(tmp_path, dist)    # switching config is refused
