# Reproduce the telemetry study

Start in the extracted archive root. Read [the consolidated paper](paper/consolidated.pdf), [claim audit](paper/audit.md) and [follow-up notes](docs/results/followup/README.md). The current release includes analyzed results, Python code, figure sources, TeX, and the two dated NOAA responses. ESA, OPS-SAT and Telemanom raw input files are separate. No network access is needed to run the tests after installing dependencies.

## Verify and test

The archive contains a SHA-256 manifest. Check it before rebuilding files. The recorded environment used Python 3.12.2 on Apple silicon. The scientific replay uses NumPy and pandas. Figure generation adds Matplotlib.

```sh
shasum -a 256 -c SHA256SUMS
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install numpy==2.5.4 pandas==2.2.3 matplotlib==3.11.2
export PYTHONPATH=python
python -m unittest discover -s python/tests
python python/snapshot_paper.py --check
```

## Regenerate tables and PDFs

These commands use archived results. The PDF targets require Tectonic with its LaTeX packages available. Generated PDFs may differ in metadata across builds.

```sh
python python/report_transfer.py
python paper/transfer_figures.py
python paper/followup_figures.py
make -C paper consolidated abstract
```

## Replay experiments

Follow the [transfer guide](docs/results/transfer/README.md) for input downloads, verification, the original development/validation replay and output comparisons. The archived [freeze](protocols/transfer.lock.json) covers the original Python sources. New work lives in a separate subdirectory so the frozen code stays intact. The [earlier research report](paper/README.md) and [root guide](README.md) document the historical experiments.

With the two original Telemanom files installed in data/telemanom, rerun the follow-up from the root. It checks source hashes and verifies that both primary experimental arms reproduce all packet digests, costs and hit sets before aggregating. Use a working copy since the scripts regenerate result files.

```sh
export PYTHONPATH=python
python -m followup.study
python -m unittest discover -s python/tests -p test_followup.py
```

The separate [batch audit](docs/results/audit/README.md) can be rerun after installing the Telemanom inputs. It reads the original arrays and independently reconstructs the two primary selections, receiver flags and comparisons. The sensitivity command alone uses included per-channel files.

```sh
export PYTHONPATH=python
python -m followup.independent
python -m followup.sensitivity
python -m unittest discover -s python/tests -p test_independent.py
```

The GOES example runs during the offline tests using the embedded snapshot. The benchmark is separate because process timing varies. The command below prints a fresh benchmark without replacing the archived reference measurements.

```sh
python -c 'from followup.benchmark import benchmark; print(benchmark().to_string(index=False))'
```

To build another local ZIP from the supplied files, run `python python/followup/package.py`. The script uses fixed ZIP metadata and emits a new manifest. It excludes raw mission directories, virtual environments and build directories. Review the contents before distributing a modified working copy.
