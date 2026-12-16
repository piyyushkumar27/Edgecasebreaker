# Edge-Case Breaker

**Question.** Among *published AI-generated solutions* that pass a benchmark's original/base tests, what share fail our generated edge probes, and which probe categories catch the most?

This repo answers that question for a bounded, reproducible slice of EvalPlus HumanEval. It does **not** make a general claim about any model's quality.

## What this project does (and does not do)

Edge-Case Breaker is a small audit harness around existing public completions and benchmark references. It selects 40 HumanEval tasks that ship with a canonical reference, a contract, and base/plus test inputs. It checks the reference against an independent, simple brute-force checker on safe bounded inputs; then it evaluates published completions in isolated child processes, gates the edge-case denominator on passing every base input, and reports failures by category/problem. A small Streamlit page shows a failing input, a shrunk input, and expected versus actual output.

This is **not a claim of novelty** and it is not a replacement for EvalPlus. EvalPlus already adds extensive tests and type-aware test generation. What is different here is the particular audit question and presentation: explicitly condition on passing the benchmark's base inputs, try a small named set of edge transformations, keep per-failure examples, and browse them interactively. The generators here are intentionally simple and are not meant to match EvalPlus's input-generation coverage.

## Data and provenance

The public artifacts were downloadable and are included under `data/` for reproducibility:

- **Problem/reference/test data:** HumanEval+ release `v0.1.10`, under `data/benchmarks/HumanEvalPlus.jsonl.gz`. Each selected task has `canonical_solution`, `contract`, `base_input`, and `plus_input`. Underlying HumanEval data retains its upstream MIT notice; EvalPlus's release is Apache-2.0. See the bundled license files.
- **Version pairing caveat:** the released completions are from EvalPlus `v0.1.0`, while the canonical references/contracts/base inputs used for scoring are from `v0.1.10`. We pair by task ID and record this explicitly; upstream task-contract or test fixes between those releases can affect comparisons. Results are for this version pairing, not a same-release rerun.
- **Published completions:** EvalPlus `v0.1.0` release assets, bundled in `data/raw/`. Completion artifacts are distributed from the EvalPlus project under its Apache-2.0 release repository. We preserve upstream filenames and asset URLs in the code and results.
- **Version transparency:** the release filenames identify some model names/checkpoint sizes but do not disclose exact checkpoint revisions. Those versions are marked **not specified**; they are not guessed. `GPT-4` is recorded as `gpt-4-1106-preview` because that exact string is in the artifact filename. `ChatGPT` is recorded as the publisher's label, with its underlying version unspecified.
- **Settings:** all sampled artifacts used here are temperature 0.8, with the publisher reporting top-p 0.95 for Hugging Face-based models; the ChatGPT artifact's top-p is not reported. The GPT-4 1106 preview artifact is greedy/temperature 0.0. The publisher says the non-greedy artifacts contain 200 samples per task. Our runs take small disjoint cohorts from those existing samples; they are **not new model generations**.
- The task prompts used for this evaluation are saved to `data/results/prompts.json` after a run. The original provider-side wrapper/system prompt was not included in the public completion artifacts, so this project does not invent one.

Selected task IDs: `HumanEval/0–31`, `HumanEval/33–38`, `HumanEval/40`, and `HumanEval/43` (40 tasks total). These cover list/string processing, parentheses, arithmetic/GCD, sorting, prime checks, and pair/triple-sum style tasks. The benchmark's repaired canonical implementations are the output reference. The independent checker uses straightforward algorithms and is exercised only on bounded inputs so its own brute force does not become the performance bottleneck.

## Method in plain English

1. **Reference check first.** For each selected task, run the canonical solution and an independent brute-force checker on the official base inputs and safe, bounded generated probes. If they disagree, stop the benchmark instead of reporting candidate failures. Audit output: `data/results/reference_audit.json`.
2. **Sample gate.** A completion is a sample pass only if it returns the reference output on *every* `base_input` case. Syntax errors, exceptions, wrong values, and timeouts do not pass this gate.
3. **Edge probes.** Try the compatible categories: empty input, single element, duplicates, negatives, zero, very large values, sorted, reverse-sorted, large sizes, Unicode, whitespace, and deterministic random fuzz. Inputs are transformed from benchmark examples while preserving argument count/type where possible. The task contract and reference are used to discard invalid/out-of-contract probes. A category can be unavailable for a task; its denominator is the number of sample-passing candidates actually tested for that category. Unavailable categories are listed in the report.
4. **Fixed variation runs.** For each of the three temperature-0.8 artifacts, select 8 published sample IDs per task for each of three fixed, disjoint cohorts (`1729`, `2718`, `31415`). Cohorts show variation across already-published completions, not variability from calling a model again. The single greedy GPT-4 1106 preview completion per task is reported separately in run 1.
5. **Failure definition.** An edge failure is a wrong value, an exception/crash, or a timeout. The headline share is: `base-passing candidate solutions with ≥1 edge failure / all base-passing candidate solutions`. Category rates use eligible candidate/category pairs as the denominator.
6. **Shrinking.** Each caught input is reduced with a bounded greedy shrink pass (lists/strings shortened; numbers moved toward zero). We keep the smallest input found within at most five rounds and 24 trial reductions per round. This is useful minimization, not a proof of globally minimal input; the original category-triggering input is kept too.
7. **Hand-check audit.** `handcheck.py` independently replays up to 20 distinct recorded failure cases against the canonical reference and the task-specific brute-force checker. Its output distinguishes a checker disagreement from a confirmed candidate mismatch. This replay is reproducible; the project README will only quote the audit count after it is actually run.

### Sandbox

Each candidate is handled in a fresh `python -I -S` child process. The runner applies CPU, address-space (512 MiB), file-size, descriptor, and core-dump limits; each function call has a 0.2-second alarm and the worker has a wall limit. Linux seccomp blocks file opens, sockets/network syscalls, process creation/exec, mounts, and ptrace. The child has a minimal environment and cannot import user site-packages. Candidate code is never executed by the Streamlit process or in the runner's main Python process. The worker is Linux-specific (x86-64 or aarch64); it stops rather than silently running without its syscall filter on unsupported platforms.

This is a strong local containment layer for benchmark completions, not a security certification against a deliberately malicious native-code exploit or kernel vulnerability. Do not use this harness as a general-purpose malware sandbox.

## Results

**Results are produced by this repository's run, not copied from a paper or leaderboard.** The detailed machine-generated report is `data/results/results.json`; it includes sample-pass rates, generated-failure shares, category rates, problem breakdowns, artifact metadata, and failure examples. `data/results/reference_audit.json` and `data/results/handcheck.json` contain the reference and hand-check audit outcomes.

> The tables below were generated from the completed benchmark run and the 20-case audit; they are not estimates. See `data/results/results.json` for exact numerators and denominators.

| Artifact label | Candidate solutions tested | Passed base inputs | Passed all generated probes / base-pass solutions | Edge-failing base-pass solutions / base-pass solutions |
|---|---:|---:|---:|---:|
| ChatGPT (publisher version unspecified) | 960 | 824 (85.8%) | 817/824 (99.2%) | 7/824 (0.8%) |
| Code Llama 7B (revision unspecified) | 960 | 592 (61.7%) | 571/592 (96.5%) | 21/592 (3.5%) |
| Mistral 7B (revision unspecified) | 960 | 428 (44.6%) | 414/428 (96.7%) | 14/428 (3.3%) |
| GPT-4 1106 preview (greedy) | 40 | 38 (95.0%) | 38/38 (100.0%) | 0/38 (0.0%) |

Across the included artifacts, **42/1882 (2.2%)** base-passing solutions failed at least one generated probe. Reference audit: **523** safe bounded cases compared, **0** disagreements; status `PASS`. Hand-check replay: **20** distinct solution/input failures, **20** confirmed candidate failures, **0** checker errors, verdicts `{"CONFIRMED_CANDIDATE_FAILURE": 20}`.

### Generated failures by category

| Edge category | Failures / eligible probes | Rate |
|---|---:|---:|
| negatives | 24/823 | 2.9% |
| random_fuzz | 24/1670 | 1.4% |
| zero | 13/771 | 1.7% |
| empty_input | 10/1389 | 0.7% |
| large_sizes | 7/1726 | 0.4% |
| single_element | 2/1569 | 0.1% |
| very_large_values | 2/885 | 0.2% |
| duplicates | 1/1385 | 0.1% |
| whitespace | 1/639 | 0.2% |
| reverse_sorted | 0/746 | 0.0% |
| sorted | 0/643 | 0.0% |
| unicode | 0/639 | 0.0% |

By raw failure count, negatives and deterministic random fuzz caught the most; category denominators differ, so compare rates as well as counts.

### Cohort variation

| Cohort | Tested | Base pass | Edge failures / base pass |
|---|---:|---:|---:|
| ChatGPT (publisher version unspecified) · run-1 | 320 | 279 | 2/279 (0.7%) |
| ChatGPT (publisher version unspecified) · run-2 | 320 | 271 | 2/271 (0.7%) |
| ChatGPT (publisher version unspecified) · run-3 | 320 | 274 | 3/274 (1.1%) |
| Code Llama 7B (revision unspecified) · run-1 | 320 | 201 | 8/201 (4.0%) |
| Code Llama 7B (revision unspecified) · run-2 | 320 | 195 | 8/195 (4.1%) |
| Code Llama 7B (revision unspecified) · run-3 | 320 | 196 | 5/196 (2.6%) |
| GPT-4 1106 preview (greedy) · run-1 | 40 | 38 | 0/38 (0.0%) |
| Mistral 7B (revision unspecified) · run-1 | 320 | 146 | 6/146 (4.1%) |
| Mistral 7B (revision unspecified) · run-2 | 320 | 141 | 3/141 (2.1%) |
| Mistral 7B (revision unspecified) · run-3 | 320 | 141 | 5/141 (3.5%) |

### Problem-level snapshot

| Problem | Tested | Base pass | Generated-edge failures / base-pass solutions |
|---|---:|---:|---:|
| HumanEval/9 · `rolling_max` | 73 | 41 | 10/41 |
| HumanEval/31 · `is_prime` | 73 | 60 | 8/60 |
| HumanEval/34 · `unique` | 73 | 68 | 5/68 |
| HumanEval/43 · `pairs_sum_to_zero` | 73 | 49 | 5/49 |
| HumanEval/11 · `string_xor` | 73 | 57 | 3/57 |
| HumanEval/13 · `greatest_common_divisor` | 73 | 67 | 2/67 |
| HumanEval/35 · `max_element` | 73 | 67 | 2/67 |
| HumanEval/40 · `triples_sum_to_zero` | 73 | 40 | 2/40 |
| HumanEval/10 · `make_palindrome` | 73 | 13 | 1/13 |
| HumanEval/18 · `how_many_times` | 73 | 46 | 1/46 |

The problem-level table above shows the ten selected tasks with the most base-pass solutions that failed at least one edge probe; **all selected tasks and per-model counts** are in `data/results/results.json`. These values are produced by this run only.

## Run it

Python 3.10+ on Linux x86-64/aarch64:

```bash
./run.sh
```

The run writes the report and saved prompts in `data/results/`. The input datasets and public completion zip files are already included. Install dependencies for the UI/tests:

```bash
python -m pip install -r requirements.txt
streamlit run app.py
python -m pytest
```

The Streamlit app is a presentation layer over the saved results; it does not run or regenerate benchmark candidate code. Search by task name or prompt text, combine problem-type/model/category/pass-fail filters, sort problem rates, compare two artifacts, and inspect original/minimized failure inputs with expected/actual outputs. The About tab documents sources, method, version caveats, and limitations. CSV downloads export the current filtered records; the one-page PDF summarizes the saved report.

## Test your own code

The **Test my code** tab embeds a browser-only Python runner. User code is typed into that frame and evaluated inside a disposable Pyodide WebAssembly worker; it is not submitted to the Streamlit app, written to storage, or sent with the bundled runtime requests. The runtime assets are served locally from `static/pyodide/` (Pyodide 314.1.0.dev0, MPL-2.0). This pinned upstream development snapshot is used because it supports the configured 128 MiB WebAssembly heap cap; replace it with a stable upstream build offering the same cap before any public release. The worker has a 6-second execution watchdog. Results can be downloaded as JSON without candidate/reference source, or failing minimized examples copied as `pytest` tests.

**How it works:** the browser builds a small fixed input set for the selected type, runs the candidate and trusted reference separately in the worker, compares their outputs, and applies bounded input reduction to failures. The code, reference, and report stay in browser memory; no app storage or server execution is involved.

[![30-second browser-mode demo](presentation/demo-30s.gif)](presentation/demo-30s.gif)

Try the three runnable examples, or provide a function name, one input type, candidate function, and an independent trusted reference. Current types are `int`, `float`, `str`, and lists of those scalar types. Generated inputs focus on empty/singleton values, signed and numeric boundaries, duplicates, ordering, whitespace, and Unicode; caught failures receive a bounded reducer pass.

**Limitations:** one pure, synchronous, single-argument Python function; no third-party packages, async code, stateful behavior, multi-argument signatures, or full fuzzing. Shrinking is bounded, and a user-supplied reference can itself be wrong. This is a convenience sandbox for ordinary code, not a security boundary for deliberately malicious programs. A passing result only means no mismatch appeared in this small generated set—it is not a correctness proof. Browser/WASM limits vary by browser and device.

Rebuild the static browser page after changing its source or the Python-side runner text:

```bash
python scripts/build_browser_lab.py
```

The local interface/tests and separate browser test tool start with:

```bash
python -m pip install -r requirements.txt
streamlit run app.py
python -m pytest
```

## Limitations

- Only 40 selected HumanEval tasks are measured; results do not generalize to other algorithms, languages, prompt formats, or production software.
- The sampled artifacts are old public outputs from one release. Some model revisions/settings are undisclosed. No fresh generation occurs.
- Public HumanEval prompts and answers may have appeared in training data. The benchmark measures this artifact set, not contamination-free capability.
- The original HumanEval base tests are not hidden; the key denominator is “passed these base inputs,” not “passed every public EvalPlus plus test.”
- Transformations are contract-filtered and produce one deterministic example per applicable category/problem. They are not exhaustive fuzzing and do not systematically generate every relevant Unicode, numeric-boundary, or asymptotic input.
- Contracts, references, and even independent brute-force checkers can be imperfect. The hand-check is bounded to 20 examples and cannot prove every test oracle is right.
- The greedy shrinker is bounded; “smallest” means smallest found by this search, not mathematically minimal.
- Runtime-dependent failures can vary by machine. The fixed limits and seeds improve repeatability but do not remove all OS/runtime variation.

## Related work

1. **EvalPlus / HumanEval+.** Liu et al., “Is Your Code Generated by ChatGPT Really Correct? Rigorous Evaluation of Large Language Models for Code Generation.” The benchmark expands HumanEval tests and studies how stronger tests change code-generation evaluation. [Paper](https://arxiv.org/abs/2305.01210) · [implementation](https://github.com/evalplus/evalplus).
2. **Published model samples.** EvalPlus v0.1.0 release: pre-generated completions, artifact names/settings, and sample archives used here. [Release](https://github.com/evalplus/evalplus/releases/tag/v0.1.0).
3. **HumanEval.** Chen et al., “Evaluating Large Language Models Trained on Code.” Original Python synthesis benchmark and base tests. [Paper](https://arxiv.org/abs/2107.03374) · [source dataset](https://github.com/openai/human-eval).
4. **MBPP.** Austin et al., “Program Synthesis with Large Language Models.” A related benchmark of short Python programming tasks. [Paper](https://arxiv.org/abs/2108.07732) · [dataset source](https://github.com/google-research/google-research/tree/master/mbpp).
5. **Mutation testing.** Zhu, Panichella, and Zaidman, “A systematic literature review of how mutation testing supports test activities.” Mutation testing evaluates tests by checking whether deliberately changed programs are caught. [Review](https://peerj.com/preprints/2483/).
6. **Fuzzing.** The *Fuzzing Book* presents practical and conceptual foundations for test generation and fuzzing. [Book](https://www.fuzzingbook.org/).
7. **Property-based testing.** Hypothesis documentation explains generated examples and shrinking/reduction. [Hypothesis strategies](https://hypothesis.readthedocs.io/en/latest/data.html).
8. **Coverage-guided fuzzing.** American Fuzzy Lop documentation describes feedback-guided mutation-based fuzzing. [AFL documentation](https://github.com/google/AFL/blob/master/docs/README.md).

## License and publication

Project code is MIT-licensed. Upstream dataset/sample licenses and notices are retained in `data/benchmarks/` and `data/raw/`. The source repository is published at [piyyushkumar27/Edgecasebreaker](https://github.com/piyyushkumar27/Edgecasebreaker). The public Streamlit deployment is intentionally on hold until the browser test runner can use a stable Pyodide build with the configured memory cap.
