import json
import os

from foodscan.__main__ import main

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_mock_run_on_placeholder_data(tmp_path):
    assert main(["run", os.path.join(HERE, "datasets", "placeholder"), "--mock", "--repeats", "2", "--out", str(tmp_path)]) == 0
    (run_dir,) = list(tmp_path.iterdir())
    summary = (run_dir / "summary.md").read_text()
    assert "NOT REAL RESULTS" in summary
    data = json.loads((run_dir / "summary.json").read_text())
    assert data["summary"]["scans"] == 8
    assert data["summary"]["identification"]["f1"] is not None
    assert (run_dir / "items.csv").exists() and (run_dir / "photos.csv").exists()
    # re-scoring saved predictions gives the same numbers
    assert main(["score", str(run_dir), "--dataset", os.path.join(HERE, "datasets", "placeholder")]) == 0
    again = json.loads((run_dir / "summary.json").read_text())
    assert again["summary"] == data["summary"]


def test_check_placeholder_dataset():
    assert main(["check", os.path.join(HERE, "datasets", "placeholder")]) == 0
