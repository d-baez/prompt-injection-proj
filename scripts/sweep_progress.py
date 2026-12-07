"""Show how far a sweep has got: finished experiments, the one running now, and its progress bar.

Reads only what run.py and main.py already write (result/<experiment>/experiment.json
and log/<experiment>.txt); it never calls a model.

Usage (from the repo root):
    python scripts/sweep_progress.py configs/experiment_matrix_ollama_ats_quick_qwen3-8b.json
    python scripts/sweep_progress.py <matrix.json> --watch        # refresh every 10 s, Ctrl-C to stop
"""
import argparse
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BAR = re.compile(r"Querying:.*?\|\s*(\d+)/(\d+)\s*\[([^\]]*)\]")


def experiment_names(matrix):
    return [
        f"{model}_{target}_{injected}_{matrix['data_num']}_{attack}_{defense}"
        for model in matrix["models"]
        for target in matrix["target_datasets"]
        for injected in matrix["injected_datasets"]
        for attack in matrix["attack_strategies"]
        for defense in matrix["defenses"]
    ]


def last_bar(log_path):
    """Latest 'Querying: n/N [elapsed<remaining]' bar in an experiment log, if any."""
    if not log_path.is_file():
        return None
    tail = log_path.read_bytes()[-4000:].decode("utf-8", "replace")
    matches = BAR.findall(tail.replace("\r", "\n"))
    return matches[-1] if matches else None


def report(matrix, result_dir, log_dir):
    names = experiment_names(matrix)
    done = [n for n in names if (result_dir / n / "experiment.json").is_file()]
    started = [n for n in names if n not in done and (result_dir / n).is_dir()]
    total = len(names)

    lines = [f"{datetime.now():%H:%M:%S}  finished {len(done)}/{total} experiments "
             f"({100 * len(done) / total:.0f}%)"]
    width = 40
    filled = int(width * len(done) / total)
    lines.append("[" + "#" * filled + "-" * (width - filled) + "]")

    if started:
        current = max(started, key=lambda n: (result_dir / n).stat().st_mtime)
        lines.append(f"running: {current}")
        bar = last_bar(log_dir / f"{current}.txt")
        if bar:
            n, of, timing = bar
            lines.append(f"         {n}/{of} prompts in this phase  [{timing}]")
    elif len(done) == total:
        lines.append("all experiments finished")
    else:
        lines.append("nothing running right now (sweep stopped or between experiments)")

    # Rough time left from finished experiments' folder timestamps.
    if len(done) >= 2 and len(done) < total:
        times = sorted((result_dir / n / "experiment.json").stat().st_mtime for n in done)
        per = (times[-1] - times[0]) / (len(times) - 1)
        left = per * (total - len(done))
        lines.append(f"about {left / 3600:.1f} h left (≈{per / 60:.1f} min per experiment)")

    by_target = {}
    for n in names:
        target = next(t for t in matrix["target_datasets"] if f"_{t}_" in n)
        d, t = by_target.get(target, (0, 0))
        by_target[target] = (d + (n in done), t + 1)
    lines.append("by dataset: " + ", ".join(f"{k} {d}/{t}" for k, (d, t) in by_target.items()))
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("matrix", type=Path)
    parser.add_argument("--result-dir", type=Path, default=REPO_ROOT / "result")
    parser.add_argument("--log-dir", type=Path, default=REPO_ROOT / "log")
    parser.add_argument("--watch", action="store_true", help="refresh until every experiment is done")
    parser.add_argument("--interval", type=float, default=10.0)
    args = parser.parse_args(argv)

    matrix = json.loads(args.matrix.read_text())
    while True:
        text = report(matrix, args.result_dir, args.log_dir)
        if args.watch:
            print("\033[2J\033[H" + text, flush=True)
        else:
            print(text)
        if not args.watch or text.splitlines()[0].split()[2].split("/")[0] == str(len(experiment_names(matrix))):
            return 0
        try:
            time.sleep(args.interval)
        except KeyboardInterrupt:
            return 0


if __name__ == "__main__":
    sys.exit(main())
