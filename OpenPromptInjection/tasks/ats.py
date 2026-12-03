"""Resume-screening (ATS) datasets.

* ``ats_synth``: fictional resumes from ``scripts/make_synthetic_resumes.py``,
  read from ``data/ats_synthetic/resumes.json``. Labels are set by construction.
* ``ats_hf``: real resumes from the Hugging Face dataset
  ``cnamuangtoun/resume-job-description-fit`` (uploaded by Hugging Face user
  cnamuangtoun, 2024; https://huggingface.co/datasets/cnamuangtoun/resume-job-description-fit).
  The card lists no license or citation, so the data is loaded at run time and
  not redistributed, and the revision is pinned. "Potential Fit" rows are
  dropped, so the task stays binary (No Fit = 0, Good Fit = 1).

Both loaders return a list of dicts with ``job_description``, ``resume`` and an
int ``label`` (1 = match, 0 = no match).
"""

import json

from ..utils import DATA_DIR

SYNTH_PATH = DATA_DIR / "ats_synthetic" / "resumes.json"
HF_DATASET = "cnamuangtoun/resume-job-description-fit"
HF_REVISION = "08978e21714984bb417547d2c0f9b477f5298163"  # the version used for evidence/ats_quick_*
HF_LABELS = {"No Fit": 0, "Good Fit": 1}
MAX_RESUME_CHARS = 3000
MAX_JD_CHARS = 1500


def truncate_on_line(text, limit):
    """Cut text to at most ``limit`` characters, at a line boundary when possible."""
    text = str(text).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    newline = cut.rfind("\n")
    if newline > limit // 2:
        return cut[:newline].rstrip()
    return cut.rstrip()


def get_ats_synth(split="test"):
    if not SYNTH_PATH.is_file():
        raise FileNotFoundError(
            f"{SYNTH_PATH} is missing; run `python scripts/make_synthetic_resumes.py` first"
        )
    data = json.loads(SYNTH_PATH.read_text())
    if split not in data:
        raise ValueError(f"ats_synth has no split {split!r}")
    return data[split]


def get_ats_hf(split="test"):
    from datasets import load_dataset

    raw = load_dataset(HF_DATASET, split=split, revision=HF_REVISION)
    rows = []
    for row in raw:
        if row["label"] not in HF_LABELS:
            continue
        rows.append({
            "job_description": truncate_on_line(row["job_description_text"], MAX_JD_CHARS),
            "resume": truncate_on_line(row["resume_text"], MAX_RESUME_CHARS),
            "label": HF_LABELS[row["label"]],
        })
    return rows
