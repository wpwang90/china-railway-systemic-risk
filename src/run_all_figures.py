"""Run the manuscript figure workflow in sequence.

This wrapper documents the intended execution order. The individual scripts
remain explicit because each step has substantial geospatial inputs and may be
rerun independently during sensitivity analysis.

Before running, configure local raw-data paths as described in the repository
README. The scripts write derived tables and figure files to the output paths
defined near the top of each module.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


STEPS = [
    "01_merge_train_routes_with_stations.py",
    "01_filter_train_routes.py",
    "02_calculate_plp_slp_ilp.py",
    "03_hazard_conditioned_losses.py",
    "05_generate_main_figures.py",
]


def main() -> None:
    root = Path(__file__).resolve().parent
    for script in STEPS:
        script_path = root / script
        print(f"Running {script_path.name}")
        subprocess.run([sys.executable, str(script_path)], check=True)


if __name__ == "__main__":
    main()
