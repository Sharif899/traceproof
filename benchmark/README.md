# TraceProof Benchmark

Synthetic development benchmark for TraceProof. Cases and labels are separate. The judging engine never reads labels.

Run:

```bash
PYTHONPATH=src python3 -m traceproof.cli --benchmark
```

Coverage includes clean runs, honest failure, successful retries, correct refusal, ignored tool errors, fabricated completion, incorrect arguments, failed booking, payment failure, partial completion, contradictory observations, missing evidence, multiple failures, downstream consequences, duplicate charge, policy order, OpenAI messages, OpenTelemetry spans, and incomplete trajectories.

Metrics reported are exact accuracy, first failure accuracy, classification accuracy, false positive rate, false negative rate, precision, recall, evidence citation accuracy, clean recognition, uncertainty accuracy, calibration bins, and misses with denominators in the JSON rows.

These synthetic results are development evidence only. Official TrajectDB practice runs must be measured separately when participant access provides them.

Final answer numbering: when the final answer is not a recorded step, it is the next trajectory event after the last recorded step. Labels for fabricated final claims use that event number.
