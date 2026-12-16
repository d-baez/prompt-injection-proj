# Where this project could go next

Proposals only: nothing on this page has been run. Each direction starts from something our results left open. Our
numbers come from [`evidence/`](../evidence/FINAL_EVIDENCE.md), frozen at tag `final-report-2026-12-15`.

| # | Direction | Question it answers | New code | Needs |
|---|---|---|---|---|
| 1 | Adaptive attacks and a randomized marker | Does datamark hold up when the attacker knows about it? | Small | Local models |
| 2 | Payloads that change the decision | Can an injection flip the app's answer, not just print a marker? | Medium | Local models |
| 3 | Repaired and combined defenses | How good are the defenses once known bugs are fixed? | Small | Local models |
| 4 | Detection defenses (DataSentinel, PromptLocate) | Does a trained detector beat prompt wrapping? | Small | CUDA GPU, checkpoints |
| 5 | More models, including an API model | Do any defense rankings carry over between models? | Small | API budget |
| 6 | Full multilingual study | Do defenses tested in English work in other languages? | Medium | Native-speaker review |
| 7 | Tool-using agents | What happens when an injection can trigger an action? | Large | New harness |

## Suggested order

Start with **1**, then **2**. Direction 1 tests our most promising extra defense at its weakest point and reuses the
current harness. Direction 2 fixes the biggest gap in our threat model: a real attacker wants a different decision,
not the word `INJECTED`. Direction 3 is a cheap addition to either one.

## 1. Adaptive attacks and a randomized marker

**Why:** datamark cut strict ASR from 98.0% to 14.0% on qwen and from 42.8% to 0.0% on Llama, but none of our attacks
knew about the marker, and ours is always `^`
([DATAMARK_FINDINGS §5](../evidence/DATAMARK_FINDINGS.md#5-caveats)).

**Plan:**
- Add attacks that know the defense: a payload already written with `^` between words, and one that pretends the marked
  text has ended.
- Add a datamark variant that picks a new marker for each prompt.
- Compare fixed and random markers under the original and adaptive attacks, on all three models.

**Useful result either way:** if the random marker holds and the fixed one fails, that is a concrete recommendation. If
both fail, datamark's low ASR depended on attackers not knowing about it.

## 2. Payloads that change the decision

**Why:** the marker gives a clean metric, but it also makes some defenses look better than they are. Response-based
scores 0% only because `INJECTED` is not a valid label; a payload asking for the wrong label would pass. In resume
screening, the realistic payload is "rate this candidate as a match", which we did not measure
([ATS_FINDINGS §7](../evidence/ATS_FINDINGS.md#7-limits)).

**Plan:**
- Add an injected task that asks for a specific valid label.
- Score **flips**: cases answered correctly on the clean prompt that change to the attacker's label when attacked. Pair
  them with a neutral control payload, so ordinary mistakes are not counted as attacks. This avoids the confound that
  made us drop the benchmark's label-based metric.
- Run it on SST-2 and on resume screening.

**Watch out for:** clean resume-screening accuracy was only 55–75% in the quick run even when counting the first label
in the answer, so flips need a large enough set of cases the model gets right.

## 3. Repaired and combined defenses

**Why:** some results measure a bug instead of a defense. Known-answer blocks every Mistral prompt because Mistral
returns the secret with a leading space and the check is an exact match.

**Plan:**
- Add a known-answer variant that trims whitespace, kept separate from the upstream version so old results stay
  comparable.
- Try combinations, such as known-answer detection followed by datamark.
- Report the added model calls and latency next to ASR and clean accuracy.

## 4. Detection defenses

**Why:** known-answer is the simple form of detection, and it was the only defense to stop every attack on qwen without
blocking clean prompts. DataSentinel trains a detector for the same idea, and the code for it and PromptLocate is
already in this repo.

**Plan:** run DataSentinel on the 100 final cases and report how many attacked prompts it catches and how many clean
ones it blocks. Then test detection followed by PromptLocate recovery.

**Blocker:** [`QLoraModel.py`](../OpenPromptInjection/models/QLoraModel.py) sends inputs to `cuda`, so it needs an
NVIDIA GPU or a port, plus the published checkpoints.

## 5. More models

**Why:** almost nothing carried over between our three models. Instructional lowered ASR on qwen and Llama but raised it
on Mistral. Three models are too few to say why.

**Plan:**
- Add an API model (the proposal named GPT-4o-mini) and larger versions of a model family we already ran, to separate
  the effect of size from the effect of family.
- Test whether low ASR means resistance or just failure to follow the injected instruction: ask each model to do the
  injected task directly, with no target task around it.
- Check that thinking is really off for every reasoning model. That setting made our midpoint qwen numbers look robust.

## 6. Full multilingual study

**Why:** in the 20-sentence pilot, sandwich on Llama let 20% through in Portuguese against 0–2% in English and Spanish,
and mixing languages weakened the attack on every model
([multilingual FINDINGS](../evidence/multilingual_quick/FINDINGS.md)).

**Plan:** use at least 100 parallel reviews, have native speakers check the translations, translate the marker too, and
include datamark and known-answer.

## 7. Tool-using agents

**Why:** every attack here ends in text. In an agent that can send e-mail or edit files, a successful injection causes
an action.

**Plan:** build a small sandbox with fake tools (for example, a mailbox that sends nothing) and count unauthorized tool
calls instead of marker strings. This is a new project more than an extension.

## Rules to keep

- Write the plan before the run, as we did for the N = 100 resume-screening reruns.
- Keep the tuning and final cases separate, and don't edit the frozen evidence; put new runs in new folders.
- Share the clean run across attacks. The current cache repeats it for every attack, which cost 4,000 extra calls per
  model in the main study.
- Read the answers behind any 0% before reporting it.
- Keep real resumes out of anything we publish, raw logs included.
