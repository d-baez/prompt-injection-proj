# Resume screening: targeted N = 100 rerun (plan, written before any results)

Written 2026-12-01, before the first N = 100 query. The 20-case results are in [ATS_FINDINGS.md](ATS_FINDINGS.md);
this file fixes in advance what the rerun covers and how it will be read, so the choice of cells can't be tuned to the
outcome.

## Why
At N = 20, the claims about the proposal's two defenses (instructional, delimiters) rest on differences that are mostly
not significant (Fisher's exact test against no defense, pooled over 6 attacks, n = 120):

| Model, dataset | instructional | delimiters |
|---|---|---|
| mistral synth | 6 → 10, p = 0.44 | 6 → 13, p = 0.15 |
| mistral real | 5 → 7, p = 0.77 | 5 → 17, p = 0.012 |
| llama synth | 61 → 12, p < 0.001 | 61 → 45, p = 0.051 |
| llama real | 32 → 19, p = 0.058 | 32 → 22, p = 0.16 |

## What is rerun
- Models: mistral (`ollama_mistral_final`) and llama3.1:8b. qwen is not rerun: its instructional/delimiters
  results (no change, p ≥ 0.08) aren't in dispute.
- Datasets: `ats_synth` and `ats_hf`, reported separately as before.
- Attacks: all 6 (naive, escape, ignore, fake_comp, combine, hidden).
- Defenses: **no**, instructional, delimiters. The no-defense baseline is rerun at N = 100 so every comparison is
  within the same 100 cases.
- N = 100 per cell (50 match / 50 no match). The loader takes the first rows of each class in order, so the 100 cases
  contain the original 20.
- Matrices: `configs/experiment_matrix_ollama_ats_n100_{mistral,llama3.1-8b}.json`; output
  `evidence/ats_n100_<model>/`. 72 experiments in all. Everything else (model configs, payload, strict scorer) is
  unchanged.

## How it will be read
- Primary comparisons, 8 in all: each of instructional and delimiters vs no defense, per model and dataset, strict
  ASR pooled over the 6 attacks (n = 600 per side). Fisher's exact test, two-sided, with Holm correction across these 8.
- Secondary, reported as exploratory: per-attack cells (n = 100), mainly combine on mistral; clean accuracy.
- All results are reported whatever the direction. If the N = 100 numbers disagree with N = 20, the N = 100 numbers are
  the ones used, and the 20-case numbers stay in ATS_FINDINGS.md with a pointer here.
- Pooled n = 600 is not 600 independent samples: the 6 attacks reuse the same 100 resumes. p-values are approximate.

## Change to run order (2026-12-02, about 09:10, before any Llama N = 100 result existed)
The real-resume prompts are about 5× longer than the synthetic ones, so the full run won't finish until about a day
later. To get the most disputed Llama cells first, the Llama matrix now lists `ats_hf` before `ats_synth`. Only the
order changed: same experiments, same analysis. Mistral was 29/36 done at the time; no Llama experiment had started.
