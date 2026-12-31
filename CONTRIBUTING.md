# Contributing

Contributions should make token or context overhead measurable and the result independently reproducible. Focused benchmark requests can start with the [benchmark request form](https://github.com/Auu34tt/agent-token-benchmarks/issues/new?template=request-benchmark.yml).

## Submit a benchmark

1. Add a numbered directory under `benchmarks/` with a standard-library Python script and representative fixed inputs.
2. Measure a baseline and an optimized result against the same workload. Report exact bytes, characters, and lines; label any token estimate and its method.
3. Save the full machine-readable output as `results.json`. Include environment details, the measured scope, and comparisons.
4. Audit information loss explicitly: preserve relevant failures, source locations, schema contracts, and other decision-critical output. Document any deliberate losses and limitations.
5. Add the benchmark to `run_bench.py` and `tests/test_benchmarks.py` so it runs through the zero-dependency CLI and CI.
6. Run `python3 run_bench.py --benchmark <ID>` and `python3 -m unittest discover -s tests -v`, then submit a pull request describing what the measurement does and does not establish.

Keep scripts deterministic, network-independent, and free of third-party dependencies. Never include secrets, private user data, or claims about an entire API bill based only on a narrow output measurement.
