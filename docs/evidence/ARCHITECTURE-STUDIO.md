# Architecture Studio · interview guide

[Public simulator](https://arslanmit.github.io/data-engineering-studio/architecture.html) · [Sizing model](../../site/sizing.js) · [Worked examples](../../site/design-lessons.js)

## Five-minute demonstration

1. Open Global game telemetry. Ask whether the priority is reliable daily retention, rapid incident detection or corrected revenue. Change daily players and inspect the effect on planned peak rate.
2. Save the design, switch to the regional launch and compare the hourly path with streaming. Click Airflow to discuss UTC closures. Choose Lambda and explain why serving two paths requires reconciliation.
3. Choose the live store event and inspect both recovery shortfalls. Change the assumed restore and replication lag independently. Ask what a recovery drill must measure before promising either target.
4. Use Presenter view to hide setup inputs. Select individual components, then open Engineering notes to examine the SQL grain, replay safety, Terraform module and release checks. Escape restores the controls.
5. Switch to Interview challenge. There are eight questions with a separate 90-second timer per question. Leaving the challenge ends the attempt. Answers are local practice content, visible in the source. No candidate scoring service is invoked.

## Model boundaries

The scenario, deployment and failure objectives are hypothetical. Recovery is an assumption check. The measured evidence card reads a separate, recorded Spark file-stream recovery from [the resilience capture](resilience.json). No measured rate from that experiment is extrapolated to the proposed architecture. The simulated topology describes intended data movement. No provider APIs are called.

| Default global scenario | Derived value |
| --- | ---: |
| 10 million DAU × 40 events × 800 bytes | 400 million events and 320 GB raw per day |
| Daily average × 5 peak × 1.3 headroom | 30,092.59 provisioned events/s |
| Kafka ingress and consumption bounds | 7 and 13 partitions, select 13 |
| Spark requirement and allocation | 26 required cores, 7 executors, 28 allocated cores, 112 GiB |
| Hot and archive lake tiers | 1,568 and 39,312 decimal GB |
| Replicated Kafka disk | 1,920 GB |
| Monthly compute + lake + broker disk | USD 1,022 + 196.448 + 172.80 = 1,391.25 rounded |

A balanced key distribution and linear scaling are assumptions. Spark CPU and memory are planning inputs. Lambda budgets two equivalent processing paths. Batch removes the Kafka disk charge and assumes each peak hour drains in an hour. Adjust runtime independently. The estimate excludes warehouse credits, memory, broker compute, managed services, standby, transfer, tax and other costs. Rates are editable examples with no claim to current provider pricing. Cloud choice switches service names without changing the price sheet. Use measured workload tests and supplier quotes before making a purchase.

## Reproduce

Run from the repository root with CI dependencies and Chromium installed.

```sh
node --test tests/test_sizing.mjs
python -m unittest discover -s tests -p site_smoke.py -k architecture -v
python -m unittest discover -s tests -p browser_smoke.py -k architecture -v
```

On 2026-12-19 the seven calculation tests passed. Chromium covered the public project subpath, invalid-input handling, configuration comparison, both processing paths, recovery gaps, presenter exit, timer expiry and quiz completion. The local Studio route linked to the recorded Kafka/Spark comparison. The DuckDB modeling example returned two daily players and 798 USD cents. The Snowflake MERGE is an illustrative snippet and was not executed against a cloud warehouse.
