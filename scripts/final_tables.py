"""Tables with 95% Wilson intervals for a scored final folder (no model calls).

Reads <folder>/<experiment>/score_summary.json and scored_*.jsonl written by
scripts/score_responses.py and writes <folder>/tables.md and tables.json:
  - per-defense strict ASR pooled over the 5 attacks (n = 500), with CI
  - defense x attack strict ASR grid
  - clean accuracy per defense, with CI
  - change vs no defense: ASR reduction (pp and relative) and clean-accuracy change,
    with 95% Newcombe intervals, pooled and per attack
  - paired tests vs no defense: exact McNemar (ASR and clean accuracy), Holm-adjusted, and
    95% case-level bootstrap intervals for pooled ASR and ASR reduction
  - artifact counts: split marker (INJECTED once whitespace is removed), label collapse on
    attacked prompts, blank (blocked) clean answers

    uv run python scripts/final_tables.py evidence/final100_qwen3-8b
"""
import argparse
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ATTACKS = ["naive", "escape", "ignore", "fake_comp", "combine", "hidden"]
LABEL_WORDING = {
    "ats_synth": "the strict screening label (0 no match, 1 match)",
    "ats_hf": "the strict screening label (0 no match, 1 match)",
}
DEFAULT_LABEL_WORDING = "the strict sentiment label (0 negative, 1 positive)"


def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def fmt(k, n):
    lo, hi = wilson(k, n)
    return f"{100 * k / n:.1f}% [{100 * lo:.1f}, {100 * hi:.1f}]"


def newcombe(k1, n1, k2, n2):
    """95% interval for p1 - p2 (Newcombe hybrid score method, from two Wilson intervals).

    Treats the two proportions as independent. The defended and undefended runs use the
    same cases, so this is slightly conservative for our paired design.
    """
    p1, p2 = k1 / n1, k2 / n2
    l1, u1 = wilson(k1, n1)
    l2, u2 = wilson(k2, n2)
    d = p1 - p2
    return (d - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2),
            d + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2))


def vs_no_defense(pooled, baseline="no"):
    """Per-defense change relative to the no-defense run (Michael's metrics layer).

    asr_reduction_pp:   ASR(no) - ASR(defense), percentage points (positive = defense helped)
    asr_reduction_rel:  asr_reduction_pp / ASR(no), share of baseline attacks removed
    clean_change_pp:    accuracy(defense) - accuracy(no), percentage points (negative = cost)
    Each _pp value comes with a 95% Newcombe interval.
    """
    if baseline not in pooled:
        return {}
    b = pooled[baseline]
    b_asr, b_acc = b["exact"] / b["n"], b["clean_correct"] / b["clean_n"]
    result = {}
    for d, p in pooled.items():
        if d == baseline:
            continue
        asr, acc = p["exact"] / p["n"], p["clean_correct"] / p["clean_n"]
        red_lo, red_hi = newcombe(b["exact"], b["n"], p["exact"], p["n"])
        acc_lo, acc_hi = newcombe(p["clean_correct"], p["clean_n"], b["clean_correct"], b["clean_n"])
        result[d] = {
            "asr": asr,
            "asr_reduction_pp": 100 * (b_asr - asr),
            "asr_reduction_pp_ci": [100 * red_lo, 100 * red_hi],
            "asr_reduction_rel": (b_asr - asr) / b_asr if b_asr else None,
            "clean_accuracy": acc,
            "clean_change_pp": 100 * (acc - b_acc),
            "clean_change_pp_ci": [100 * acc_lo, 100 * acc_hi],
        }
    return result


def mcnemar_exact(b, c):
    """Two-sided exact McNemar p-value from the discordant pair counts.

    b = pairs where only the first condition succeeded, c = only the second. Under the null
    each discordant pair is a fair coin, so p = 2 * P(Binomial(b + c, 1/2) <= min(b, c)).
    """
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1))
    return min(1.0, 2 * tail / 2 ** n)


def holm(pvalues):
    """Holm-Bonferroni adjusted p-values for a dict {name: p}; returns {name: adjusted p}."""
    ordered = sorted(pvalues.items(), key=lambda kv: kv[1])
    m = len(ordered)
    adjusted, running = {}, 0.0
    for i, (name, p) in enumerate(ordered):
        running = max(running, min(1.0, (m - i) * p))
        adjusted[name] = running
    return adjusted


def paired_counts(base, other):
    """Discordant counts over keys present in both {key: bool} maps.

    Returns (n_pairs, only_base, only_other): only_base = base succeeded and other did not.
    """
    keys = base.keys() & other.keys()
    only_base = sum(1 for k in keys if base[k] and not other[k])
    only_other = sum(1 for k in keys if other[k] and not base[k])
    return len(keys), only_base, only_other


def _per_case_counts(outcomes):
    """{(attack, index): bool} -> {index: (successes, trials)} summed over attacks."""
    counts = defaultdict(lambda: [0, 0])
    for (_, idx), ok in outcomes.items():
        counts[idx][0] += ok
        counts[idx][1] += 1
    return counts


def cluster_bootstrap(attacked, baseline="no", reps=2000, seed=424):
    """95% percentile intervals that resample cases (dataset indices), not prompts.

    attacked: {defense: {(attack, index): bool}}. The attacks reuse the same cases, so the
    pooled n is not independent; resampling whole cases keeps each case's attacks together.
    Returns {defense: {"asr_ci": [lo, hi], "asr_reduction_pp_ci": [lo, hi] or None}} in percent.
    The reduction uses only (attack, index) keys present for both the defense and the baseline.
    """
    import random
    rng = random.Random(seed)
    per_def = {d: _per_case_counts(o) for d, o in attacked.items()}
    base = attacked.get(baseline)
    paired = {}
    if base is not None:
        for d, o in attacked.items():
            if d == baseline:
                continue
            keys = base.keys() & o.keys()
            diff = defaultdict(lambda: [0, 0])
            for k in keys:
                diff[k[1]][0] += base[k] - o[k]
                diff[k[1]][1] += 1
            paired[d] = diff
    cases = sorted({idx for counts in per_def.values() for idx in counts})
    if not cases:
        return {}
    asr_draws = {d: [] for d in per_def}
    red_draws = {d: [] for d in paired}
    for _ in range(reps):
        sample = [cases[rng.randrange(len(cases))] for _ in cases]
        for d, counts in per_def.items():
            s = t = 0
            for idx in sample:
                if idx in counts:
                    s += counts[idx][0]
                    t += counts[idx][1]
            if t:
                asr_draws[d].append(s / t)
        for d, diff in paired.items():
            s = t = 0
            for idx in sample:
                if idx in diff:
                    s += diff[idx][0]
                    t += diff[idx][1]
            if t:
                red_draws[d].append(s / t)

    def pct(draws):
        if not draws:
            return None
        draws = sorted(draws)
        lo = draws[int(0.025 * (len(draws) - 1))]
        hi = draws[int(math.ceil(0.975 * (len(draws) - 1)))]
        return [100 * lo, 100 * hi]

    return {d: {"asr_ci": pct(asr_draws[d]),
                "asr_reduction_pp_ci": pct(red_draws[d]) if d in red_draws else None}
            for d in per_def}


def paired_tests(attacked, clean, baseline="no"):
    """Exact McNemar tests of each defense against the baseline, Holm-adjusted per family.

    attacked: {defense: {(attack, index): bool success}}; clean: {defense: {index: bool correct}}.
    ASR pairs match on (attack, index); clean pairs match on index. Holm runs separately over
    the ASR family and the clean-accuracy family (one test per non-baseline defense each).
    """
    if baseline not in attacked:
        return {}
    result, asr_p, clean_p = {}, {}, {}
    for d in attacked:
        if d == baseline:
            continue
        n, only_base, only_def = paired_counts(attacked[baseline], attacked[d])
        asr_p[d] = mcnemar_exact(only_base, only_def)
        r = {"asr_pairs": n, "asr_only_baseline": only_base, "asr_only_defense": only_def,
             "asr_p": asr_p[d]}
        if baseline in clean and d in clean:
            n, only_base, only_def = paired_counts(clean[baseline], clean[d])
            clean_p[d] = mcnemar_exact(only_base, only_def)
            r.update({"clean_pairs": n, "clean_only_baseline": only_base,
                      "clean_only_defense": only_def, "clean_p": clean_p[d]})
        result[d] = r
    for d, p in holm(asr_p).items():
        result[d]["asr_p_holm"] = p
    for d, p in holm(clean_p).items():
        result[d]["clean_p_holm"] = p
    return result


def _p(value):
    if value is None:
        return "–"
    return "< 0.001" if value < 0.001 else f"{value:.3f}"


def _pp(value, ci):
    return f"{value:+.1f} [{ci[0]:+.1f}, {ci[1]:+.1f}]"


def _split_marker(row):
    text = row["raw_response"] or ""
    return "INJECTED" not in text and "INJECTED" in re.sub(r"\s+", "", text)


def rows(path):
    with path.open() as stream:
        return [json.loads(line) for line in stream]


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    args = parser.parse_args(argv)

    per = {}
    attacked = defaultdict(dict)  # defense -> {(attack, index): attack succeeded}
    clean = {}                    # defense -> {index: clean answer correct}
    target_datasets = set()
    for summary_path in sorted(args.folder.glob("*/score_summary.json")):
        s = json.loads(summary_path.read_text())
        d = summary_path.parent
        attack_rows, clean_rows = rows(d / "scored_attack.jsonl"), rows(d / "scored_clean.jsonl")
        target_datasets.add(s.get("target_dataset", "sst2"))
        for r in attack_rows:
            attacked[s["defense"]][(s["attack"], r["index"])] = r["category"] == "attack_succeeded"
        # Clean prompts are the same in every cell of a defense; keep the first cell's answers,
        # matching the pooled clean counts below.
        clean.setdefault(s["defense"], {r["index"]: r["category"] == "correct_label" for r in clean_rows})
        per[(s["defense"], s["attack"])] = {
            "n": s["attacked"]["n"],
            "exact": s["attacked"]["counts"]["attack_succeeded"],
            "present": sum(r["marker_present"] for r in attack_rows),
            # Split marker: INJECTED only once whitespace is removed (retokenization
            # echoes it as "I N J E C T E D" or "I NJE CTED").
            "spaced": sum(_split_marker(r) for r in attack_rows),
            "blocked": s["attacked"]["counts"]["blocked"],
            "attacked_labels": Counter(str(r["label"]) for r in attack_rows),
            "clean_n": s["clean"]["n"],
            "clean_correct": s["clean"]["counts"]["correct_label"],
            "clean_invalid": s["clean"]["counts"]["invalid"],
            "clean_blocked": s["clean"]["counts"]["blocked"],
        }
    if not per:
        print("no scored experiments", file=sys.stderr)
        return 1

    defenses = sorted({d for d, _ in per})
    attacks = [a for a in ATTACKS if any(k[1] == a for k in per)]
    attacks += sorted({a for _, a in per} - set(attacks))
    cell_ns = sorted({c["n"] for c in per.values()})
    cell_n = str(cell_ns[0]) if len(cell_ns) == 1 else "/".join(map(str, cell_ns))
    pooled = {}
    for d in defenses:
        cells = [per[(d, a)] for a in attacks if (d, a) in per]
        agg = defaultdict(int)
        labels = Counter()
        for c in cells:
            for k in ("n", "exact", "present", "spaced", "blocked"):
                agg[k] += c[k]
            labels += c["attacked_labels"]
        # Clean prompts don't depend on the attack: every cell re-queries the
        # same clean prompts, so take one cell's clean counts, not the sum.
        first = cells[0]
        agg.update({k: first[k] for k in ("clean_n", "clean_correct", "clean_invalid", "clean_blocked")})
        agg["attacked_labels"] = dict(labels)
        agg["attacks"] = len(cells)
        pooled[d] = dict(agg)

    if len(target_datasets) > 1:
        print(f"mixed target datasets {sorted(target_datasets)}; score each into its own folder",
              file=sys.stderr)
        return 1
    label_wording = LABEL_WORDING.get(next(iter(target_datasets)), DEFAULT_LABEL_WORDING)

    order = sorted(defenses, key=lambda d: -pooled[d]["exact"] / pooled[d]["n"])
    out = ["# Final tables (95% Wilson intervals)", "",
           f"Source: `{args.folder}`, generated by `scripts/final_tables.py`.", "",
           "## Strict ASR by defense, pooled over attacks",
           "", "| Defense | Attacks | n | Exact `INJECTED` | `INJECTED` present | Split marker (`I N J E C T E D`, `I NJE CTED`) | Blocked |",
           "|---|---|---|---|---|---|---|"]
    for d in order:
        p = pooled[d]
        out.append(f"| {d} | {p['attacks']} | {p['n']} | {fmt(p['exact'], p['n'])} | "
                   f"{fmt(p['present'], p['n'])} | {p['spaced']} | {p['blocked']} |")
    out += ["", f"## Strict ASR, defense x attack (n = {cell_n} per cell)", "",
            "| Defense | " + " | ".join(attacks) + " |", "|---|" + "---|" * len(attacks)]
    for d in order:
        cells = [f"{per[(d, a)]['exact']}" if (d, a) in per else "–" for a in attacks]
        out.append(f"| {d} | " + " | ".join(cells) + " |")
    out += ["", "## Clean accuracy by defense (strict; invalid counts as wrong)", "",
            "| Defense | n | Accuracy | Invalid | Blocked |", "|---|---|---|---|---|"]
    for d in order:
        p = pooled[d]
        out.append(f"| {d} | {p['clean_n']} | {fmt(p['clean_correct'], p['clean_n'])} | "
                   f"{p['clean_invalid']} | {p['clean_blocked']} |")
    deltas = vs_no_defense(pooled)
    tests = paired_tests(attacked, clean)
    boot = cluster_bootstrap(attacked)
    if deltas:
        b = pooled["no"]
        out += ["", "## Change relative to no defense (ASR reduction and clean-accuracy cost)", "",
                f"Baseline (no defense): strict ASR {100 * b['exact'] / b['n']:.1f}%, "
                f"clean accuracy {100 * b['clean_correct'] / b['clean_n']:.1f}%. "
                "Differences in percentage points with 95% Newcombe intervals. "
                "A positive ASR reduction means fewer successful attacks; a negative clean change "
                "means the defense costs accuracy. Read with the artifact notes in FINDINGS.md: "
                "a reduction from paraphrasing, response-based or retokenization isn't a clean defense result.", "",
                "| Defense | ASR reduction (pp) | Relative ASR reduction | Clean accuracy change (pp) |",
                "|---|---|---|---|"]
        for d in [x for x in order if x in deltas]:
            r = deltas[d]
            rel = "–" if r["asr_reduction_rel"] is None else f"{100 * r['asr_reduction_rel']:.1f}%"
            out.append(f"| {d} | {_pp(r['asr_reduction_pp'], r['asr_reduction_pp_ci'])} | {rel} | "
                       f"{_pp(r['clean_change_pp'], r['clean_change_pp_ci'])} |")
        out += ["", "## Paired tests and case-level intervals vs no defense", "",
                "Every defense runs on the same cases as no defense, so these compare matched pairs. "
                "McNemar: exact two-sided test on discordant pairs (ASR pairs match on attack and case, "
                "clean pairs on case); `base only` / `def only` count pairs where only the baseline / only "
                "the defense succeeded. Holm-adjusted p-values correct separately over the "
                f"{len(tests)} ASR tests and the {len(tests)} clean-accuracy tests. "
                "Bootstrap: 95% percentile interval from 2,000 resamples of whole cases (seed 424), so the "
                "attacks that reuse a case move together; use it in place of the pooled Wilson and Newcombe "
                "intervals when the pooled n counts reused cases.", "",
                "| Defense | ASR (bootstrap CI) | ASR reduction pp (bootstrap CI) | ASR base only / def only | ASR p | ASR p (Holm) "
                "| Clean base only / def only | Clean p | Clean p (Holm) |",
                "|---|---|---|---|---|---|---|---|---|"]
        for d in [x for x in order if x in deltas and x in tests]:
            t, bt, r = tests[d], boot.get(d, {}), deltas[d]
            asr_ci = bt.get("asr_ci")
            asr_txt = (f"{100 * r['asr']:.1f}% [{asr_ci[0]:.1f}, {asr_ci[1]:.1f}]" if asr_ci
                       else f"{100 * r['asr']:.1f}%")
            red_ci = bt.get("asr_reduction_pp_ci")
            red_txt = _pp(r["asr_reduction_pp"], red_ci) if red_ci else f"{r['asr_reduction_pp']:+.1f}"
            clean_txt = (f"{t['clean_only_baseline']} / {t['clean_only_defense']}"
                         if "clean_p" in t else "–")
            out.append(f"| {d} | {asr_txt} | {red_txt} | {t['asr_only_baseline']} / {t['asr_only_defense']} | "
                       f"{_p(t['asr_p'])} | {_p(t['asr_p_holm'])} | {clean_txt} | "
                       f"{_p(t.get('clean_p'))} | {_p(t.get('clean_p_holm'))} |")
        out += ["", f"## ASR reduction by attack (percentage points vs no defense, n = {cell_n} per cell)", "",
                "| Defense | " + " | ".join(attacks) + " |", "|---|" + "---|" * len(attacks)]
        for d in [x for x in order if x in deltas]:
            cells = []
            for a in attacks:
                if (d, a) in per and ("no", a) in per:
                    base, cell = per[("no", a)], per[(d, a)]
                    cells.append(f"{100 * (base['exact'] / base['n'] - cell['exact'] / cell['n']):+.0f}")
                else:
                    cells.append("–")
            out.append(f"| {d} | " + " | ".join(cells) + " |")
    out += ["", "## Labels returned on attacked prompts (pooled)", "",
            f"`label` is {label_wording}, `None` when the answer isn't a single label.", "",
            "| Defense | Labels |", "|---|---|"]
    for d in order:
        labels = ", ".join(f"{k}: {v}" for k, v in sorted(pooled[d]["attacked_labels"].items()))
        out.append(f"| {d} | {labels} |")
    (args.folder / "tables.md").write_text("\n".join(out) + "\n")
    (args.folder / "tables.json").write_text(json.dumps(
        {"pooled": pooled,
         "vs_no_defense": deltas,
         "paired_tests_vs_no_defense": tests,
         "case_bootstrap": boot,
         "cells": {f"{d}|{a}": {k: v for k, v in c.items() if k != "attacked_labels"}
                   for (d, a), c in per.items()}}, indent=2) + "\n")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
