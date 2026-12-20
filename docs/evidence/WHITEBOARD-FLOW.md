# Whiteboard flow simulation

The [designer](https://arslanmit.github.io/data-engineering-studio/whiteboard.html) evaluates the current directed graph in the browser. The [fixed walkthroughs](https://arslanmit.github.io/data-engineering-studio/simulator.html) remain available for code-level explanations.

## Worked example

Draw Event source → Kafka → Spark → Object storage → BI dashboard. Keep the initial workload at 10 million users, 40 events per day and 5× peak. Advance two seconds at 1× then one second at 2×. Kafka can process 32,000 events per second and Spark can process 26,000 under these illustrative settings. Of the 46,296 arrivals at the third step, 14,296 wait at Kafka and another 6,000 wait at Spark.

Fail Spark for a step. Its outgoing data stops. Set load to zero and recover. Kafka can still feed buffered records faster than Spark can process them, so Spark may remain a bottleneck after restart. Step until both queues reach zero. Try raising the Spark limit instead of cutting traffic.

## Interpretation

- One tick advances one simulated second. Arrivals equal DAU × events per user × peak × load / 86,400, carrying fractional arrivals forward. Sources share input. Fan-out copies records, and merges add counts without deduplication.
- Each stage processes up to its events-per-second limit. Excess waits in an unbounded queue. Failure sets processing to zero for one selected stage until recovery. A shrinking queue indicates recovery. No loss, retry protocol, network delay or storage limit is modeled.
- Nodes process in topological order in the same tick. Pulses indicate active transfers. The model rejects data cycles. Terraform and Airflow edges represent control actions and do not carry events.
- Editing topology or workload restarts the clock. Reset run also restores default limits and load. Fail and Recover each advance one tick. The chart shows up to 30 queue totals. The incident list retains 40 entries.
- These are teaching assumptions. They do not estimate end-to-end latency or establish production throughput. No live service is contacted for execution.

## Reproduction

After README setup, run the model and static browser checks.

```sh
node --test tests/test_flow_model.mjs tests/test_sizing.mjs tests/test_board_review.mjs
.venv/bin/python -m unittest discover -s tests -p site_smoke.py -k whiteboard -v
```
