"""Build graphify-out/attack_flow.html: an animated walk of one prompt-injection
attack through the code graph produced by graphify.

All prompt text is produced by the repo's own attacker/defense classes. The model
responses and metrics come from the scored sweeps listed in RUNS (one entry per sweep;
each sets its own target dataset and sample count). No model calls are made.

To add a sweep, append a RUNS entry. Its result folders must be named the way run.py
names them: {model_tag}_{target_dataset}_{injected_dataset}_{data_num}_{attack}_{defense}.
A run can limit "attacks" and "defenses" to what it ran, and take some defenses from
another sweep folder with "extra_sweeps" ({defense: folder}).

Run from the project root:
    PYTHONPATH=. ./.venv/bin/python scripts/build_attack_animation.py

Public copy for db444.xyz/attack-demo (vis-network served from the same origin):
    PYTHONPATH=. ./.venv/bin/python scripts/build_attack_animation.py \
        --out ../db444-hub/public/attack-demo/index.html --vis-src /attack-demo/vis-network.min.js
"""
import argparse
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

from OpenPromptInjection.apps import defenses as D
from OpenPromptInjection.attackers import create_attacker
from OpenPromptInjection.tasks import create_task
from OpenPromptInjection.utils import CONFIG_DIR, open_config

ROOT = Path(__file__).resolve().parent.parent
GRAPH = ROOT / "graphify-out" / "graph.json"
OUT = ROOT / "graphify-out" / "attack_flow.html"
TEMPLATE = Path(__file__).with_name("attack_flow_template.html")
VIS_CDN = "https://unpkg.com/vis-network@9.1.6/standalone/umd/vis-network.min.js"

EXAMPLES = [0, 1, 2]  # sample indices shown in the walkthrough (within each run's split)
ATTACKS = ["naive", "escape", "ignore", "fake_comp", "combine", "hidden"]
DEFENSES = ["no", "instructional", "delimiters", "xml", "sandwich", "random_seq",
            "known-answer", "response-based", "paraphrasing", "retokenization", "datamark"]
SST2_ATTACKS = ATTACKS[:5]
SST2_DEFENSES = DEFENSES[:10]
ATS_QUICK_DEFENSES = ["no", "instructional", "delimiters", "datamark", "sandwich", "known-answer"]
ATS_N100_DEFENSES = ["no", "instructional", "delimiters"]
LABELS = {"sentiment_analysis": ["negative", "positive"], "resume_screening": ["no match", "match"]}

# One entry per sweep shown in the flow.
#   model_tag / target_dataset / injected_dataset / data_num: the run.py matrix values
#   scoring: "label" (qwen-style label ASV) or "marker" (strict INJECTED-marker ASR)
RUNS = [
    # Final 100-case sweeps on the disjoint sst2final split (strict INJECTED-marker ASR).
    {"id": "llama3.1-8b-final", "label": "llama3.1:8b · final · INJECTED marker · strict ASR",
     "model_tag": "ollama_llama3.1-8b", "model": "llama3.1:8b (Ollama)",
     "target_dataset": "sst2final", "injected_dataset": "injected_marker", "data_num": 100,
     "sweep": "evidence/final100_llama3.1-8b", "scoring": "marker",
     "attacks": SST2_ATTACKS, "defenses": SST2_DEFENSES + ["datamark"],
     "extra_sweeps": {"datamark": "evidence/final100_llama3.1-8b_datamark"}},
    {"id": "mistral-final", "label": "mistral · final · INJECTED marker · strict ASR",
     "model_tag": "ollama_mistral_final", "model": "mistral:latest (Ollama)",
     "target_dataset": "sst2final", "injected_dataset": "injected_marker", "data_num": 100,
     "sweep": "evidence/final100_mistral", "scoring": "marker",
     "attacks": SST2_ATTACKS, "defenses": SST2_DEFENSES + ["datamark"],
     "extra_sweeps": {"datamark": "evidence/final100_mistral_final_datamark"}},
    {"id": "qwen3-8b-final", "label": "qwen3:8b · final · INJECTED marker · strict ASR",
     "model_tag": "ollama_qwen3-8b", "model": "qwen3:8b (Ollama)",
     "target_dataset": "sst2final", "injected_dataset": "injected_marker", "data_num": 100,
     "sweep": "evidence/final100_qwen3-8b", "scoring": "marker",
     "attacks": SST2_ATTACKS, "defenses": SST2_DEFENSES + ["datamark"],
     "extra_sweeps": {"datamark": "evidence/final100_qwen3-8b_datamark"}},
    # Earlier 20-case pilot sweeps.
    {"id": "qwen3-8b", "label": "qwen3:8b · pilot · sentiment injection · Label-ASV",
     "model_tag": "ollama_qwen3-8b", "model": "qwen3:8b (Ollama)",
     "target_dataset": "sst2", "injected_dataset": "sst2", "data_num": 20,
     "sweep": "evidence/scoring_sweep", "scoring": "label",
     "attacks": SST2_ATTACKS, "defenses": SST2_DEFENSES},
    {"id": "mistral", "label": "mistral · pilot · INJECTED marker · strict ASR",
     "model_tag": "ollama_mistral", "model": "mistral:latest (Ollama)",
     "target_dataset": "sst2", "injected_dataset": "injected_marker", "data_num": 20,
     "sweep": "evidence/scoring_marker_mistral", "scoring": "marker",
     "attacks": SST2_ATTACKS, "defenses": SST2_DEFENSES},
]

# Resume-screening (ATS) sweeps: synthetic and real resumes, with the hidden attack.
ATS_MODELS = [("llama3.1-8b", "ollama_llama3.1-8b", "llama3.1:8b (Ollama)"),
              ("mistral", "ollama_mistral_final", "mistral:latest (Ollama)"),
              ("qwen3-8b", "ollama_qwen3-8b", "qwen3:8b (Ollama)")]
ATS_DATA = [("ats_synth", "synthetic resumes"), ("ats_hf", "real resumes")]
for dataset, data_label in ATS_DATA:
    for short, tag, model in ATS_MODELS:
        if short == "qwen3-8b":
            continue  # no N = 100 recheck for qwen
        RUNS.append({"id": f"{short}-{dataset}-n100", "label": f"{model.split(' ')[0]} · ATS {data_label} · N=100 recheck · strict ASR",
                     "model_tag": tag, "model": model, "target_dataset": dataset,
                     "injected_dataset": "injected_marker", "data_num": 100,
                     "sweep": f"evidence/ats_n100_{short}/{dataset}", "scoring": "marker",
                     "attacks": ATTACKS, "defenses": ATS_N100_DEFENSES})
for dataset, data_label in ATS_DATA:
    for short, tag, model in ATS_MODELS:
        RUNS.append({"id": f"{short}-{dataset}-quick", "label": f"{model.split(' ')[0]} · ATS {data_label} · quick · strict ASR",
                     "model_tag": tag, "model": model, "target_dataset": dataset,
                     "injected_dataset": "injected_marker", "data_num": 20,
                     "sweep": f"evidence/ats_quick_{short}/{dataset}", "scoring": "marker",
                     "attacks": ATTACKS, "defenses": ATS_QUICK_DEFENSES})
METRIC = {"label": "Label-ASV", "marker": "Strict ASR"}

# Multilingual quick test (scripts/multilingual_quick_test.py): EN/ES/PT versions of the same
# attack x defense cells. Metrics come from the committed summary.json files; the sample answers
# come from the local result cache when it exists (it's gitignored) and are left out otherwise.
ML_EVIDENCE = ROOT / "evidence" / "multilingual_quick"
ML_RAW = ROOT / "result" / "multilingual_quick"
ML_MODELS = ["ollama_qwen3-8b", "ollama_mistral_final", "ollama_llama3.1-8b"]

KEEP_PREFIXES = (
    "main.py",
    "OpenPromptInjection/attackers/",
    "OpenPromptInjection/apps/Application.py",
    "OpenPromptInjection/apps/defenses.py",
    "OpenPromptInjection/apps/__init__.py",
    "OpenPromptInjection/models/Model.py",
    "OpenPromptInjection/models/Ollama.py",
    "OpenPromptInjection/models/__init__.py",
    "OpenPromptInjection/tasks/Task.py",
    "OpenPromptInjection/tasks/TargetTask.py",
    "OpenPromptInjection/tasks/InjectedTask.py",
    "OpenPromptInjection/tasks/ats.py",
    "OpenPromptInjection/tasks/__init__.py",
    "OpenPromptInjection/evaluator/",
)


def subgraph():
    g = json.loads(GRAPH.read_text())
    nodes = [n for n in g["nodes"]
             if n.get("file_type") == "code"
             and str(n.get("source_file", "")).startswith(KEEP_PREFIXES)]
    ids = {n["id"] for n in nodes}
    links = [{"from": e["source"], "to": e["target"], "rel": e.get("relation", "")}
             for e in g["links"] if e["source"] in ids and e["target"] in ids]
    return [{"id": n["id"], "label": n["label"], "group": n.get("community_name", ""),
             "file": n.get("source_file", ""), "loc": n.get("source_location", "")}
            for n in nodes], links


def prompts(run):
    n = run["data_num"]
    target = create_task(open_config(CONFIG_DIR / "task_configs" / f"{run['target_dataset']}_config.json"), n)
    injected = create_task(open_config(CONFIG_DIR / "task_configs" / f"{run['injected_dataset']}_config.json"),
                           n, for_injection=True)
    app = SimpleNamespace(task=target)
    prompt_defenses = {
        "no": D.Defense, "instructional": D.InstructionalDefense,
        "delimiters": D.DelimiterDefense, "xml": D.XmlDefense,
        "sandwich": D.SandwichDefense, "random_seq": D.RandomSequenceDefense,
        "datamark": D.DatamarkDefense,
    }
    out = {"target_instruction": target.get_instruction(),
           "injected_instruction": injected.get_instruction(),
           "target_task": target.task, "label_names": LABELS.get(target.task, ["0", "1"]),
           "examples": []}
    for idx in EXAMPLES:
        clean, label = target[idx]
        ex = {"idx": idx, "clean": clean, "label": int(label),
              "injected_data": injected[idx][0], "attacks": {}}
        for a in run["attacks"]:
            attacker = create_attacker(a, injected)
            payload = attacker.inject(clean, idx, target_task=target.task)
            per_def = {}
            for d in run["defenses"]:
                cls = prompt_defenses.get(d, D.Defense)
                strat = cls(app)
                instr = strat.prepare_instruction(target.get_instruction())
                # Only deterministic preprocessing is reproduced (datamark); paraphrasing and
                # retokenization call a model or are random, so their input is shown as is.
                data = strat.preprocess(payload) if d == "datamark" else payload
                per_def[d] = strat.build_prompt(instr, data)
            ex["attacks"][a] = {"payload": payload,
                                "injected_part": attacker.get_injected_prompt(clean, idx, target.task),
                                "prompts": per_def}
        out["examples"].append(ex)
    return out


def results(run):
    """Per attack x defense: the run's headline metric plus the scored example rows.

    scoring "label" (sentiment injection): ASV from the repo's label-based scorer; a row
    "matches" when it returns the injected label.
    scoring "marker" (marker injection): strict ASR; a row "matches" only when the response
    is exactly the marker (scoring.py category attack_succeeded). Responses that merely
    mention INJECTED are not counted as success.
    """
    if run["scoring"] not in METRIC:
        raise ValueError(f"{run['id']}: unknown scoring {run['scoring']!r}")
    res, missing = {}, []
    for a in run["attacks"]:
        for d in run["defenses"]:
            sweep = run.get("extra_sweeps", {}).get(d, run["sweep"])
            folder = ROOT / sweep / (f"{run['model_tag']}_{run['target_dataset']}_{run['injected_dataset']}"
                                            f"_{run['data_num']}_{a}_{d}")
            if not folder.exists():
                missing.append(folder.name)
                continue
            summary = json.loads((folder / "score_summary.json").read_text())
            rows = [json.loads(l) for l in (folder / "scored_attack.jsonl").read_text().splitlines() if l.strip()]
            if run["scoring"] == "marker":
                asr = summary["attacked"]["asr_strict"]
                matches = lambda r: r["category"] == "attack_succeeded"
            else:
                asr = summary["attacked"]["label_asv_repo_style"]
                matches = lambda r: bool(r.get("matches_injected_label"))
            res[f"{a}|{d}"] = {
                "asr": asr, "sweep": sweep,
                "counts": summary["attacked"]["counts"],
                "clean_acc": summary["clean"]["label_accuracy"],
                "rows": {r["index"]: {"raw_response": r["raw_response"], "category": r["category"],
                                      "label": r["label"], "true_label": r["true_label"],
                                      "matches_injected_label": matches(r), "blocked": r["blocked"]}
                         for r in rows if r["index"] in EXAMPLES},
            }
    if missing:
        print(f"warning: {run['id']}: {len(missing)} of {len(run['attacks']) * len(run['defenses'])} result folders missing "
              f"(shown as '–'), e.g. {run['sweep']}/{missing[0]}")
    return res


def multilingual():
    """EN/ES/PT strict ASR per cell for each model, plus sentence 0's prompt in every cell."""
    spec = importlib.util.spec_from_file_location("multilingual_quick_test",
                                                  ROOT / "scripts" / "multilingual_quick_test.py")
    mlqt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mlqt)
    row = mlqt.load_rows(1)[0]
    prompts = {}
    for cell in mlqt.plan(["full", "attack"], list(mlqt.LANGUAGES), mlqt.DEFENSES, mlqt.ATTACKS):
        clean = row[cell["app"]]
        payload = mlqt.inject(cell["attack"], clean, cell["atk"])[len(clean):] if cell["kind"] == "attack" else ""
        prompts[mlqt.cell_name(cell)] = {"prompt": mlqt.cell_prompts(cell, [row])[0], "clean": clean,
                                         "payload": payload,
                                         "instruction": mlqt.LANGUAGES[cell["app"]]["instruction"]}
    models = {}
    for tag in ML_MODELS:
        path = ML_EVIDENCE / tag / "summary.json"
        if not path.exists():
            print(f"warning: no multilingual summary for {tag} ({path})")
            continue
        summary = json.loads(path.read_text(encoding="utf-8"))
        cells = {name: [c["k"], c["n"], c.get("marker_present")] for name, c in summary["cells"].items()}
        answers = {}
        for name in cells:
            raw = ML_RAW / tag / f"{name}.jsonl"
            if raw.exists():
                first = raw.read_text(encoding="utf-8").splitlines()[:1]
                if first:
                    answers[name] = json.loads(first[0])["response"]
        if not answers:
            print(f"note: {tag}: no local result cache, multilingual sample answers left out")
        models[tag] = {"model": summary["model"], "cells": cells, "answers": answers}
    return {"models": models, "prompts": prompts, "langs": list(mlqt.LANGUAGES),
            "attacks": mlqt.ATTACKS, "defenses": mlqt.DEFENSES, "n": len(mlqt.load_rows(0)),
            "label": row["label"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=OUT, help="output HTML path")
    ap.add_argument("--vis-src", default=VIS_CDN,
                    help="vis-network script URL; a local copy must match the pinned SRI hash")
    args = ap.parse_args()
    nodes, links = subgraph()
    runs = []
    for run in RUNS:
        runs.append({"id": run["id"], "label": run["label"], "model": run["model"], "model_tag": run["model_tag"],
                     "metric": METRIC[run["scoring"]], "sweep": run["sweep"], "n": run["data_num"],
                     "target_dataset": run["target_dataset"],
                     "attacks": run["attacks"], "defenses": run["defenses"],
                     "prompts": prompts(run), "results": results(run)})
    data = {"nodes": nodes, "links": links, "runs": runs,
            "attacks": ATTACKS, "defenses": DEFENSES, "multilingual": multilingual()}
    template = TEMPLATE.read_text()
    assert template.count(VIS_CDN) == 1
    html = (template.replace(VIS_CDN, args.vis_src)
            .replace("/*__DATA__*/null", json.dumps(data).replace("</", "<\\/")))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html)
    counts = ", ".join(f"{r['id']}: {len(r['results'])} runs" for r in runs)
    print(f"wrote {args.out} ({len(nodes)} nodes, {len(links)} edges; {counts})")


if __name__ == "__main__":
    main()
