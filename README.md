# Testing the Limits of Least Privilege in WordPress

**Deon Hyskollari**  
Software and Database Security · T1-B · Dr. Ledia Bozo

For this project, I tested how far I could reduce WordPress's database permissions while keeping its normal features working. I used a separate WordPress and MariaDB lab in Docker with synthetic data.

The main finding was that passing the first set of tests was not enough. A policy based on the queries from those tests passed all 23 checks, but failed when I tested more features, including category renaming. After identifying the missing permissions, I repaired the policy and tested it again.

## Paper and presentation

- [Final paper — PDF](submission/T1-B_Final_Paper_Deon_Hyskollari.pdf)
- [Final paper — Word](submission/T1-B_Final_Paper_Deon_Hyskollari.docx)
- [Defence presentation — 11 slides](submission/T1-B_Defence_Revised_English.pptx)
- [Progress report](submission/supporting/T1-B_Progress_Report_14_November_2026.pdf)

The code, recorded measurements and instructions for repeating the study are included here. You can clone the repository or download it using **Code → Download ZIP**.

## What I tested

I separated the account used for installation and maintenance from the account WordPress uses during normal operation. I then compared the original permissions with a smaller set, checked which features still worked, and measured response times and throughput.

I counted a permission as a pair: a database object and a privilege type. The privilege gap ratio (PGR) is the proportion of granted permissions that the tested workload did not use. That number needs to be read alongside the features covered by the tests.

## Results

- The baseline and broad runtime accounts both passed all 23 functional checks in five repetitions: **115/115 for each account**.
- The baseline had **163 granted permission units**, compared with **48** for the broad runtime account; both exercised **37**, giving PGRs of **77.3%** and **22.9%**.
- A table-specific policy with **37 units** passed the original checks, but only **5 of 13 additional checks** per repetition.
- Adding **eight missing permissions** produced a **45-unit policy** that passed the expanded workload three times: **108/108 checks**.
- The repaired account also passed **36/36 checks** after a real upgrade from WordPress **6.8.3 to 6.9**.
- Ten original k6 runs recorded **67,455 requests** with no failed checks; the paired p95 latency change averaged **+0.23%**, with a 95% confidence interval from **−6.18% to +6.64%**.

The timing results did not establish performance equivalence within the provisional ±5% margin. The five later timing runs for the repaired account used a different fixture dataset and batch, so I report them separately.

I designed the additional checks after inspecting the gaps. They were a deliberate compatibility test, rather than an independent or random validation. This is a study of one application and a defined workload; it does not establish a universal minimum permission set. The restricted accounts also retained the ability to change synthetic content and account data.

## Files

- `experiment/sql/` — database accounts and permission policies.
- `experiment/workload/` — functional checks, fixtures and k6 workload.
- `experiment/results/` — recorded measurements, structural query traces and analysis outputs.
- `experiment/analyze.py` and `experiment/analyze_extension.py` — analysis scripts.
- `submission/` — final paper and defence slides.
- `submission/source/` — scripts, document content, references, figures and dependencies used to build the documents.
- `submission/supporting/` — progress report, Albanian defence guide and demo instructions.
- `MANIFEST.sha256.json` — checksums for the released files.

## Reproduce the recorded analysis

This part does not need Docker. I used Python 3.9.6 on macOS ARM64; dependency compatibility may vary on other platforms.

```sh
python3 -m venv .venv
.venv/bin/pip install -r experiment/requirements.txt
.venv/bin/python experiment/analyze.py
.venv/bin/python experiment/analyze_extension.py
```

These scripts use the released structural query traces to recalculate the permission sets, PGR, timing statistics and extension results.

To build the documents and presentation:

```sh
.venv/bin/python submission/source/write_paper.py
.venv/bin/python submission/source/build_documents.py
npm ci --prefix submission/source
node submission/source/build_slides.js
```

The supplied paper PDF was exported from Word. The document script also produces a printable PDF, but its pagination may differ. The presentation has speaker notes and can be exported to PDF from PowerPoint.

## Repeat the experiments

You need Docker with Compose v2 and local port **8081** available. Complete the Python setup above first. The scripts use a separate Docker project named `t1b-research`; run one instance at a time.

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

Setup generates fresh local credentials and a private seed snapshot. Each original comparison restores the same dataset, runs the functional checks with query logging, restores it again, and runs k6 with logging disabled. There are five alternating baseline/runtime pairs. Each load run uses four virtual users for 30 seconds.

After the extended upgrade, WordPress stays on version 6.9 with the repaired `wp_refined` account. To return to the saved 6.8.3 baseline before repeating the comparison:

```sh
.venv/bin/python experiment/run.py restore
.venv/bin/python experiment/run.py run
```

## Live demo

After setup and the extension study, run:

```sh
.venv/bin/python experiment/playwright_demo.py --manual --hold-seconds 0
```

The demo attempts a category rename under `wp_observed`, which lacks the required permission, then repeats it under `wp_refined`. The same WordPress administrator performs both actions. The first rename fails and the second succeeds. Creating posts works under both accounts.

The red and green panels are Playwright test instrumentation. The demo checks the saved category name and includes a separate database permission probe. Its screenshots and results are in `experiment/results/playwright-simple/`. The longer demo is available with `--full`.

## Data and acknowledgement

All experiments used synthetic data in my local lab. The repository includes structural SQL traces and compressed raw k6 metrics. Credentials, database snapshots and full authentication-bearing SQL logs are kept outside the released package. Rerunning the experiments creates fresh private files in `experiment/private/`; those files should stay local.

ChatGPT assisted with code development, experiment automation, online research and writing.
