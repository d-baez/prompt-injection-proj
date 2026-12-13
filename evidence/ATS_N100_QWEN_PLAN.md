# Resume screening: qwen3:8b N = 100 rerun (plan, written before any results)

Written 2026-12-13, before the first qwen N = 100 query. It extends [ATS_N100_PLAN.md](ATS_N100_PLAN.md), which reran
mistral and llama at N = 100 and left qwen at N = 20. This file fixes in advance what the qwen run covers, how it is
split over two days, and how it will be read.

## Why
qwen is the only model whose ATS results rest on 20 cases per cell (about ±20 pp per cell). The original plan skipped
it because its instructional/delimiters changes weren't significant by Fisher's exact test (p ≥ 0.08). The paired
McNemar test added on 2026-12-10 (`scripts/final_tables.py`) reads the same 20-case data differently: matched on attack
and resume, delimiters lowers qwen's ASR on both datasets.

| qwen3:8b, N = 20, pooled over 6 attacks (n = 120) | instructional | delimiters |
|---|---|---|
| synth | 101 → 101, McNemar p = 1.0 | 101 → 89, McNemar p = 0.0005 |
| real (`ats_hf`) | 98 → 104, McNemar p = 0.07 | 98 → 90, McNemar p = 0.008 |

The drop rests on very few cells: on synthetic resumes almost all of it is naive (20 → 9); on real ones it is naive
(14 → 10) and escape (20 → 17). N = 100 settles whether "the proposal's defenses don't help qwen" (ATS_FINDINGS §5,
takeaway 3) holds.

## What is run
- Model: `ollama_qwen3-8b` (qwen3:8b, thinking off), Ollama digest `500a1f067a9f`, same as every other qwen run.
- Datasets: `ats_hf` first, then `ats_synth`, reported separately.
- Attacks: all 6 (naive, escape, ignore, fake_comp, combine, hidden).
- Defenses: no, instructional, delimiters, the same three as the mistral and llama reruns.
- N = 100 per cell (50 match / 50 no match). The loader takes the first rows of each class in order, so the 100 cases
  contain the original 20.
- Matrix: [`configs/experiment_matrix_ollama_ats_n100_qwen3-8b.json`](../configs/experiment_matrix_ollama_ats_n100_qwen3-8b.json),
  36 experiments. Output: `evidence/ats_n100_qwen3-8b/{ats_hf,ats_synth}/`. Model config, payload and strict scorer
  are unchanged.

## Time budget
Estimated from the logs: mistral and llama took about 6× longer at N = 100 than at N = 20, and qwen's N = 20 ATS
experiments took about 2.9 min (`ats_hf`) and 1.6 min (`ats_synth`) each.

| Half | Experiments | Estimate | When |
|---|---|---|---|
| `ats_hf` (real resumes, ~5× longer prompts) | 18 | 5–6 h | Day 1: Sat 2026-12-13, start by evening, run overnight |
| `ats_synth` | 18 | 2.5–3 h | Day 2: Sun 2026-12-14, morning |
| Score, tables, write-up, PR, tag | – | 2–3 h | Day 2: afternoon |

Mon 2026-12-15 is left free for submission.

## Run steps

**Day 1 (Sat 12-13):**
1. Preflight: Ollama running and the digest matches.
   ```bash
   ollama list | grep qwen3:8b
   ```
2. Dry run (no model calls; should report 36 experiments):
   ```bash
   uv run python scripts/run_defense_sweep.py --matrix configs/experiment_matrix_ollama_ats_n100_qwen3-8b.json --out evidence/ats_n100_qwen3-8b --dry-run
   ```
3. Start the run, plugged in, with sleep blocked. The matrix lists `ats_hf` first, so the overnight half is the real
   resumes:
   ```bash
   caffeinate -i uv run python scripts/run_defense_sweep.py --matrix configs/experiment_matrix_ollama_ats_n100_qwen3-8b.json --out evidence/ats_n100_qwen3-8b 2>&1 | tee -a log/ats_n100_qwen3-8b.sweep.log
   ```
4. Check progress at any time: count finished result folders (36 at the end).
   ```bash
   ls -d result/ollama_qwen3-8b_ats_*_injected_marker_100_* 2>/dev/null | wc -l
   ```

**Day 2 (Sun 12-14):**
5. If the run stopped (sleep, crash, Ctrl-C), rerun the step 3 command. Finished experiments are skipped and a
   crashed one resumes from its last saved sample.
6. When all 36 are done, the same command scores both datasets and writes `tables.md` / `tables.json`. To rescore
   only:
   ```bash
   uv run python scripts/run_defense_sweep.py --matrix configs/experiment_matrix_ollama_ats_n100_qwen3-8b.json --out evidence/ats_n100_qwen3-8b --skip-run
   ```
7. Spot-check 3 random cells: scored `raw_response` matches `attack_responses.npz`, as for the other runs.
8. Add the results to ATS_FINDINGS §4.5 and update takeaway 3 and the "qwen was not rerun" line, then open the PR
   and tag after it merges.

**Cutoff:** if `ats_synth` isn't finished by Sun 12-14 18:00, stop it, report the finished half (`ats_hf`) under the
same analysis, and say the synthetic half wasn't run at N = 100. The 20-case synthetic result then stands, labelled as
such.

## How it will be read
- **Primary, 4 comparisons:** instructional and delimiters vs no defense, per dataset, strict ASR pooled over the 6
  attacks (n = 600 per side). Exact McNemar test on pairs matched by attack and resume, two-sided, Holm-corrected
  across these 4. Fisher's exact test is reported alongside, for comparison with ATS_FINDINGS §4.5.
- **Secondary, exploratory:** per-attack cells (n = 100), mainly naive (where the N = 20 drop came from) and combine;
  clean accuracy with McNemar on matched resumes; case-level bootstrap intervals from `tables.md`.
- All results are reported whatever the direction. If N = 100 disagrees with N = 20, the N = 100 numbers are the ones
  used, and the 20-case numbers stay in ATS_FINDINGS.md with a pointer here.
- The 6 attacks reuse the same 100 resumes; the case bootstrap accounts for that, and the McNemar p-values on the
  pooled 600 pairs are approximate.

## Outcome (added 2026-12-13, after the run)
- Ran in one go: started 2026-12-13 00:12, all 36 experiments done at 10:35 (`ats_hf` about 26 min each, `ats_synth`
  about 8 min each), no failed experiments. The weekday names in the time budget above are wrong (2026-12-13 was a Sunday); the run
  finished well before the cutoff.
- Results and reading: [ATS_FINDINGS.md](ATS_FINDINGS.md) §4.5 (qwen3:8b). In short, delimiters lowers ASR on both
  datasets and instructional raises it on real resumes, both significant by the primary McNemar test after Holm
  correction; instructional on synthetic resumes is a 1 pp change. Spot-checks: 3 random cells match
  `attack_responses.npz` exactly.
