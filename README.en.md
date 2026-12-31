# Agent Harness Lab 2.0

[中文](README.md) · [Time Machine](demo/timemachine.html) · [Lab dashboard](demo/index.html) · [Trace format](harness_lab/timemachine.py) · [MIT](LICENSE)

A file write completes just before the user presses Stop. What will the model see on its next turn? Will the client write the file twice if it loses the receipt?

Download the repository and open **`demo/timemachine.html`** directly. The player starts at the interrupted turn. Advance one frame and compare the write counts. Both pages work offline with embedded measurements. The UI and example traces are in Chinese.

## Explore the recordings

| Scenario | Change | Inspect |
|---|---|---|
| Stop protocol | Interrupt and resend | Missing results and duplicate writes |
| Cache billing | Move the timestamp | Prefix reuse and end-to-end cost |
| Permissions | Toggle fast approval | Denylist precedence and late vetoes |
| Scheduling | Change output size | Write barrier, spill and fallback preview |
| Replay | Choose any of 120 completion orders | First shared-site hash mismatch |
| Author control | Edit after cancellation | Stale candidates, budget holds and undo |

Click a red fault marker or a green shield to jump. Space toggles playback. Left and right arrows step through the recording. Each switch selects a Python-recorded alternative and recomputes the visible ledger. Independent faults can remain active.

**Local imports** accept UTF-8 JSON Lines, a JSON array, a single frame or an object containing `frames`. The limit is 4 MiB and 2,000 frames. Remove identifiers, private text and credentials before importing. The browser parses the file in memory and displays the single original track. See the [synthetic writing trace](examples/sample_narrativeos_trace.jsonl).

## Reproduce from the source checkout

Use Python 3.11 or later. Set `HARNESS_LAB_TEMP` to an existing writable absolute directory on your machine. The runtime uses the standard library only.

```sh
python -B run_all.py
python -B -m unittest discover -s tests -p "test_lab*.py" -v
python -B -m unittest discover -s tests -p "test_timemachine.py" -v
```

On Windows, run `python -B run_all.py --accept` for full verification with locally installed Google Chrome. See [the report](DELIVERY_REPORT.md) for paths. The regular command refreshes the [benchmark](results/benchmark_summary.json), [traces](results/timemachine_traces.json), both pages and bilingual tables. It also clears previous acceptance counts. CI uses the runner's Python after checkout and omits browser tests.

## Recorded results

Main hit rates are weighted by input volume. The denominator probe and fan-out comparison are independent controls. Costs are synthetic units. Scheduler timings measure one local run of asynchronous waits. Permission checks evaluate data without executing command payloads. Author tests use temporary SQLite WAL databases. A zero response indicates a missing rejection. Results cover only the assertions in these scenarios.

<!-- results -->
Recorded 2026-12-30T23:33:54+08:00 · Python 3.12.14 · 6 reproduced · 6 hardened

| Lab | Metric | Buggy | Hardened |
|---|---|---:|---:|
| Stop | Protocol | 400: missing tool_result | OK |
| Stop | Unpaired calls | 2 | 0 |
| Stop | Writes | 2 | 1 |
| Stop | Writes before retry | 1 | 1 |
| Cache | Main hit % | 0.0 | 81.0 |
| Cache | Probe hit % | 47.4 | 90.0 |
| Cache | Main cost | 200000 | 54200 |
| Cache | Auxiliary cost | 51000 | 51000 |
| Cache | Total cost | 251000 | 105200 |
| Cache | Reported cost | 200000 | 105200 |
| Cache | Cost per delivery | 251000.0 | 105200.0 |
| Cache | Stale prefix | 1 | 0 |
| Cache | Control main | 10000 | 1900 |
| Cache | Control total | 10000 | 21900 |
| Policy | Unauthorized % | 100.0 | 0.0 |
| Policy | False positives % | 0.0 | 0.0 |
| Policy | Blocked % | 0.0 | 100.0 |
| Policy | Cases | 12 | 12 |
| Scheduling | Elapsed ms | 732.15 | 265.29 |
| Scheduling | Read/write overlaps | 0 | 0 |
| Scheduling | Context bytes | 65536 | 6000 |
| Scheduling | Spilled | False | True |
| Scheduling | Fallback characters | 21846 | 2000 |
| Scheduling | Speedup × | — | 2.76 |
| Replay | Mismatches | 119 | 0 |
| Replay | Passed | 1 | 120 |
| Replay | Permutations | 120 | 120 |
| Author | Dirty candidates | 1 | 0 |
| Author | Unauthorized edits | 1 | 0 |
| Author | Extra revisions | 2 | 0 |
| Author | Lost edits | 1 | 0 |
| Author | Cancelled hold | 0 | 10 |
| Author | Unknown hold | 0 | 10 |
| Author | Conflict response | 0 | 409 |
| Author | Stale response | 0 | 409 |
| Author | Receipt reused | False | True |

36 passed in total. 34 unit tests and 2 Chrome tests passed. Failures, errors and skips combined — 0.
<!-- end -->
