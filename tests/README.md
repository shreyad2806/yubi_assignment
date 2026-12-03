# Test Strategy

- `contract/`: API schema and frontend/backend compatibility.
- `integration/`: ingestion-to-evaluation-to-audit flows.
- `performance/`: throughput, latency percentiles, concurrency, and load behavior.
- `invariants/`: mandatory safety and consistency properties.

Test claims must map to executable tests. Performance reports must include machine/runtime, dataset size, concurrency, warm-up, measurement method, and whether inputs are synthetic.
