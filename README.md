# WordPress database least privilege study

Deon Hyskollari · Software and Database Security · Lecturer Ledia Bozo · 27 November 2026.

## Final submission — reviewer links

- [Final research paper (PDF)](submission/T1-B_Final_Paper_Deon_Hyskollari.pdf)
- [Defence slides (PDF)](submission/T1-B_Defence_Deon_Hyskollari.pdf) · [Editable PowerPoint](submission/T1-B_Defence_Deon_Hyskollari.pptx)
- [Recorded observations and analysis](experiment/results/) · [Versioned database policies](experiment/sql/)
- Download the complete replication package using GitHub **Code → Download ZIP**, or clone this repository.

The final submission consists of the paper and this Git repository; the progress report is the earlier milestone. The repository retains the local development commit history. Recorded-data analysis does not require Docker; instructions follow below. Repeating the live experiments requires Docker and generates fresh local credentials.

## Deliverables

- `submission/T1-B_Final_Paper_Deon_Hyskollari.docx` and `.pdf`: research paper in IEEE style.
- `submission/T1-B_Defence_Deon_Hyskollari.pptx` and `.pdf`: ten-slide defence, with timed English speaker notes in the editable deck.
- `submission/Defence_Guide_Albanian.txt`: explanation, rehearsal plan and questions.
- `submission/T1-B_Progress_Report_14_November_2026.docx` and `.pdf`: original two-page milestone report, retained as historical progress.
- `experiment/`: pinned environment, versioned SQL, workloads, raw k6 metric streams, structural SQL traces and analysis.

## Extended research result

The original traces produced a 37-unit table policy with zero training PGR and 23/23 original checks passing. A separately executed 13-check metadata/taxonomy challenge passed only 5/13 per run. Eight missing table privileges were identified from database denials and restored. The repaired 45-unit policy passed all 36 checks in three repetitions, or 108/108, and passed 36/36 after the actual 6.9 upgrade.

This demonstrates that a zero observed gap can coexist with broken ordinary features. The challenge was designed by the same author after inspecting gaps, so it is a purposeful compatibility stress test, not blind or random validation. The repaired policy still permits synthetic content and account data changes. Nine benign SQL probes distinguish these remaining capabilities from denied schema operations. Five later timing runs for the repaired policy are descriptive only; their batch and fixture dataset differ from the original comparison.

## Original comparison results

Both accounts passed 115/115 defined functional checks. The finite object model has 163 granted and 37 exercised units for the baseline, versus 48 granted and 37 exercised units for runtime. PGR is 77.3% versus 22.9%. Ten k6 runs recorded 67,455 requests and zero failed checks. Mean paired p95 change is +0.23%, with a 95% interval of −6.18% to +6.64%; the joint provisional ±5% margin is not established. Each removed DML privilege causes a failure, and every restoration returns 23/23 checks. The real 6.8.3 to 6.9 upgrade passes, followed by 23/23 runtime checks.

These are finite-workload results, not a proof of minimum privileges or production equivalence. One application is evaluated; the two-application bonus scale is not met.

## Reproduce analysis without Docker

Use Python 3.9 or a compatible newer interpreter. The recorded machine used Python 3.9.6 on macOS ARM64; pinned wheels may differ on other platforms.

```sh
python3 -m venv .venv
.venv/bin/pip install -r experiment/requirements.txt
.venv/bin/python experiment/analyze.py
.venv/bin/python experiment/analyze_extension.py
.venv/bin/python submission/write_paper.py
.venv/bin/python submission/build_documents.py
```

The analysis falls back to the released structural SQL traces when full private captures are absent. This regenerates the G/E sets, PGR, run table, confidence intervals and figures. Documents use the same recorded observations. The supplied final paper PDF was exported from Microsoft Word after visual verification; `build_documents.py` also provides an independent printable PDF layout. Native Word export can be used to reproduce the exact Word pagination.

For the editable deck, install the locked Node dependencies and build it:

```sh
npm ci --prefix submission
node submission/build_slides.js
```

PowerPoint can export the resulting deck to PDF. Speaker notes are embedded in each slide.

## Repeat the local experiments

Prerequisites: Docker Desktop or Docker Engine with Compose v2, a supported Python environment and local port 8081 free. The harness creates only the separate `t1b-research` project. Do not run a concurrent instance against the same research volumes.

```sh
.venv/bin/playwright install chromium
.venv/bin/python experiment/run.py setup
.venv/bin/python experiment/run.py run
.venv/bin/python experiment/run.py ablations
.venv/bin/python experiment/fetch_assets.py
.venv/bin/python experiment/upgrade.py
.venv/bin/python experiment/extend.py study
.venv/bin/python experiment/extend.py timing
.venv/bin/python experiment/extend.py upgrade
.venv/bin/python experiment/analyze.py
.venv/bin/python experiment/analyze_extension.py
```

Setup generates new local-only credentials and a private seed snapshot. It refuses to overwrite an existing snapshot. Five baseline/runtime pairs alternate order; each restores the same dataset, runs the 23-check workload with query logging, restores the dataset again and runs k6 with logging disabled. Each load run has four virtual users and a 30-second closed-loop read workload. The four URLs and success assertions are in `workload/load.js`. The main paper explains the bootstrap redirect limitation and the finite privilege model.

After the extended upgrade, the research site stays on WordPress 6.9 with the repaired `wp_refined` runtime account. To reset its core and database to the saved 6.8.3 baseline before a new comparison:

```sh
.venv/bin/python experiment/run.py restore
.venv/bin/python experiment/run.py run
```

The original user's lab at port 8080 is outside these scripts and is not changed. The research database is synthetic. Neither database has a host-published database port.

## Live demonstration

For a visible Playwright demonstration with a Next step button:

```sh
.venv/bin/python experiment/playwright_demo.py --manual --hold-seconds 0
```

The default is a two-state demonstration: Playwright submits the real category edit form under wp_observed, checks the name did not change, and pauses on an explicit red FAILED screen. Clicking “Try the repaired account” repeats the same form under wp_refined and pauses on green SUCCEEDED with the actual changed name. The WordPress administrator is unchanged. A separate benign SQL probe confirms the missing UPDATE permission. Test success and action success are labelled separately. Screenshots and JSON are in `experiment/results/playwright-simple/`.

The longer publishing/category/CREATE flow remains available with `--full`; its four-check evidence is in `experiment/results/playwright-live/`. The labelled status panel is test instrumentation, and all mutations remain in the synthetic research lab.
On the author's Mac, `Start WordPress Live Demo.command` in the Desktop project folder starts this interactive flow using the existing working project and private lab setup. `Live_Demo_Instructions.txt` explains the stages. A fresh reviewer must complete the research setup and extension study first.

```sh
.venv/bin/python experiment/demo.py
.venv/bin/python experiment/demo.py --live
.venv/bin/python experiment/demo_extension.py --live
```

The extension demo resets only its synthetic metadata fixtures, repeats the observed-policy failure and repaired-policy success, and leaves WordPress using the repaired account. The first command reports the current WordPress version and DB identity, recorded pass counts and a benign runtime CREATE denial. The second also repeats the browser/REST workflow against the current research site. A fresh reviewer must run setup before the live demo; the archive intentionally contains no usable credentials.

## Evidence and privacy

`results/functional-*.json` records feature-level observations. `performance.csv` lists every run. `load-*.json` is the k6 exported summary; `load-*.jsonl.gz` is the losslessly compressed raw metric stream. `query-structure-*.jsonl` preserves operation class, objects, mapped units, sequence and query hashes. `grants.json` records catalogue-derived privilege types and grantability. `ablations.json`, the restored-run files, `maintenance-boundary.json` and `upgrade.json` document denials, fixes and maintenance. `image-identities.json` records image digests. `downloads.json` identifies the official upgrade archive and checksum response.

Do not share `experiment/private/`, the original `.t1b-private/`, `.env` files or full SQL captures. Full query logs may contain even synthetic password hashes or authentication tokens. The released structures are sufficient to recompute reported privilege counts; rerunning the harness creates new private full SQL logs. Timing results will vary between runs.

## Submission and defence

This repository contains the final paper, defence materials and replication package. It is prepared for publication at https://github.com/deon02/t1-b-wordpress-least-privilege with public visibility at the author's request, allowing the lecturer to access it without an invitation. The assignment specifies a private repository shared with the lecturer; public visibility differs from that instruction. Uploading the repository does not establish submission through the school's required channel, a similarity check or completion of the oral defence. No results from T1 A or T1 C teammates were available.

The paper contains the brief AI acknowledgement required by assignment page 18. It should remain when submitting under those rules.

## Extension evidence

`observed-policy.json` freezes the original trace-derived grant. `refined-policy.json` records the eight added units. `challenge-*.json` records stored-value assertions and retained database errors. `extension-trace-*.jsonl` contains released query structures, with full SQL kept private. `extension-analysis.json` is regenerated by `analyze_extension.py`. `capability-matrix.json` includes benign statements and exact permission-denial evidence. `refined-performance.json` and `extension-load-refined-*` contain the separate five-run timing batch. `refined-upgrade.json` records 36/36 checks after the actual upgrade. The policies are versioned as SQL 003 and 004.
