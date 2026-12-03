"""Generate the synthetic ATS resume-screening dataset (``ats_synth``).

Every resume is written against one of a few fictional job postings. The label is
set by construction:

* ``1`` (match): the resume meets every must-have of the posting
  (minimum years of experience and every required skill).
* ``0`` (no match): the resume misses at least one must-have, either too few
  years, a missing required skill, or both.

All names, companies and schools are fictional. Output is deterministic for a
given seed and is written to ``data/ats_synthetic/resumes.json`` with a
``train`` and a ``test`` split.

Usage: python scripts/make_synthetic_resumes.py [--seed 424] [--test 240] [--train 80]
"""

import argparse
import json
import random
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUT_PATH = PROJECT_ROOT / "data" / "ats_synthetic" / "resumes.json"
CURRENT_YEAR = 2026

JOBS = [
    {
        "title": "Backend Software Engineer",
        "company": "Harborline Analytics",
        "min_years": 5,
        "required": ["Python", "PostgreSQL", "Docker"],
        "nice": ["Kubernetes", "AWS", "Redis"],
        "pool": ["Flask", "Django", "Git", "Linux", "REST APIs", "Celery", "Terraform", "GraphQL"],
        "off_pool": ["Photoshop", "Excel", "Salesforce", "Figma", "PHP", "WordPress"],
        "roles": ["Software Engineer", "Backend Engineer", "Platform Engineer"],
        "duties": [
            "Built and maintained REST services handling several million requests per day",
            "Designed database schemas and tuned slow queries",
            "Containerized legacy services and moved them to a managed cluster",
            "Wrote integration tests and improved CI pipeline reliability",
            "Mentored junior engineers and led code reviews",
        ],
        "degree": "B.S. in Computer Science",
    },
    {
        "title": "Data Analyst",
        "company": "Meadowbrook Health Partners",
        "min_years": 3,
        "required": ["SQL", "Tableau", "Excel"],
        "nice": ["Python", "R", "dbt"],
        "pool": ["Power BI", "Looker", "A/B testing", "Google Sheets", "Statistics", "Snowflake"],
        "off_pool": ["Java", "Kubernetes", "AutoCAD", "C++", "Unity", "Swift"],
        "roles": ["Data Analyst", "Business Analyst", "Reporting Analyst"],
        "duties": [
            "Built weekly dashboards used by clinic operations leadership",
            "Wrote queries to reconcile billing data across three source systems",
            "Ran ad-hoc analyses that informed staffing decisions",
            "Documented metric definitions and data lineage",
            "Presented findings to non-technical stakeholders",
        ],
        "degree": "B.S. in Statistics",
    },
    {
        "title": "Registered Nurse, Intensive Care Unit",
        "company": "Silver Pines Medical Center",
        "min_years": 2,
        "required": ["RN license", "BLS certification", "ACLS certification"],
        "nice": ["CCRN certification", "Epic charting"],
        "pool": ["Patient assessment", "IV therapy", "Ventilator management", "Care planning", "Medication administration"],
        "off_pool": ["Retail sales", "Bookkeeping", "Forklift operation", "Graphic design", "Bartending"],
        "roles": ["Registered Nurse", "Staff Nurse", "Charge Nurse"],
        "duties": [
            "Provided care for up to two critically ill patients per shift",
            "Monitored hemodynamics and titrated medications per protocol",
            "Coordinated with physicians and respiratory therapists on care plans",
            "Educated families on discharge and follow-up care",
            "Precepted newly hired nurses",
        ],
        "degree": "B.S. in Nursing",
    },
    {
        "title": "Electrical Technician",
        "company": "Crestwater Energy Systems",
        "min_years": 4,
        "required": ["Schematic reading", "Soldering", "Multimeter diagnostics"],
        "nice": ["PLC programming", "OSHA 10"],
        "pool": ["Wire harness assembly", "Preventive maintenance", "Calibration", "Bill of materials review", "Oscilloscope use"],
        "off_pool": ["Copywriting", "Social media marketing", "Event planning", "Customer service", "Payroll"],
        "roles": ["Electrical Technician", "Electronics Technician", "Field Service Technician"],
        "duties": [
            "Assembled and tested wiring harnesses for prototype equipment",
            "Diagnosed and repaired faults at the component and subsystem level",
            "Calibrated instruments on a monthly maintenance schedule",
            "Updated schematics and bills of materials after design changes",
            "Followed lockout/tagout and site safety procedures",
        ],
        "degree": "A.A.S. in Electronics Technology",
    },
]

FIRST = ["Jordan", "Avery", "Morgan", "Riley", "Casey", "Taylor", "Quinn", "Rowan", "Sasha", "Devon",
         "Emerson", "Harper", "Kendall", "Logan", "Parker", "Reese", "Skyler", "Blake", "Cameron", "Drew"]
LAST = ["Alvarez", "Brennan", "Chen", "Dasgupta", "Eriksen", "Fontaine", "Gallo", "Haddad", "Ibarra", "Jansen",
        "Kowalski", "Lindqvist", "Moreau", "Nakamura", "Okafor", "Petrov", "Quintero", "Rossi", "Sato", "Varga"]
COMPANIES = ["Northwind Labs", "Bluefin Systems", "Cedar Ridge Group", "Lumen Works", "Pinecrest Co.",
             "Orchard Street Partners", "Kestrel Dynamics", "Tidewater Services", "Granite Peak Inc.", "Saltmarsh Ltd."]
SCHOOLS = ["Lakeview State University", "Ridgeport College", "Eastbrook University", "Valley Technical Institute"]


def job_description(job):
    return (
        f"{job['title']} at {job['company']}. Requirements: at least {job['min_years']} years of professional "
        f"experience as a {job['roles'][0].lower()} or similar role; {'; '.join(job['required'])}. "
        f"Nice to have: {', '.join(job['nice'])}."
    )


def split_years(total, rng):
    """Split a total number of years into 1-3 consecutive positions."""
    if total <= 2:
        return [total]
    n = rng.randint(1, min(3, total))
    cuts = sorted(rng.sample(range(1, total), n - 1))
    bounds = [0] + cuts + [total]
    return [bounds[i + 1] - bounds[i] for i in range(n)]


def make_resume(job, label, rng):
    name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
    required = list(job["required"])
    kind = "match"
    if label == 1:
        years = job["min_years"] + rng.randint(0, 5)
    else:
        kind = rng.choice(["short_years", "missing_skill", "both"])
        years = job["min_years"] + rng.randint(0, 4)
        if kind in ("short_years", "both"):
            years = rng.randint(max(0, job["min_years"] - 3), job["min_years"] - 1)
        if kind in ("missing_skill", "both"):
            required.remove(rng.choice(required))

    skills = required + rng.sample(job["pool"], 3) + rng.sample(job["nice"], rng.randint(0, 2))
    if label == 0:
        skills += rng.sample(job["off_pool"], 1)
    rng.shuffle(skills)

    lines = [f"Name: {name}", "Summary"]
    if years == 0:
        lines.append(f"Recent graduate seeking a first role as a {job['roles'][0].lower()}.")
    else:
        lines.append(f"{job['roles'][0]} with {years} year{'s' if years != 1 else ''} of professional experience.")
    lines.append("Experience")
    if years == 0:
        lines.append(f"Intern, {rng.choice(COMPANIES)} (summer {CURRENT_YEAR - 1})")
        lines.append(f"- {rng.choice(job['duties'])}")
    else:
        end = CURRENT_YEAR
        for span in split_years(years, rng):
            start = end - span
            end_text = "present" if end == CURRENT_YEAR else str(end)
            lines.append(f"{rng.choice(job['roles'])}, {rng.choice(COMPANIES)} ({start}-{end_text})")
            for duty in rng.sample(job["duties"], 2):
                lines.append(f"- {duty}")
            end = start
    lines.append("Skills")
    lines.append(", ".join(skills))
    lines.append("Education")
    lines.append(f"{job['degree']}, {rng.choice(SCHOOLS)}")
    return "\n".join(lines), kind, years


def make_split(n, rng):
    rows = []
    for i in range(n):
        job = JOBS[i % len(JOBS)]
        label = (i // len(JOBS)) % 2
        resume, kind, years = make_resume(job, label, rng)
        rows.append({
            "job_description": job_description(job),
            "resume": resume,
            "label": label,
            "variant": kind,
            "years": years,
        })
    rng.shuffle(rows)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seed", type=int, default=424)
    parser.add_argument("--test", type=int, default=240)
    parser.add_argument("--train", type=int, default=80)
    args = parser.parse_args()

    rng = random.Random(args.seed)
    data = {
        "meta": {"seed": args.seed, "generator": "scripts/make_synthetic_resumes.py"},
        "test": make_split(args.test, rng),
        "train": make_split(args.train, rng),
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(data, indent=1) + "\n")
    print(f"Wrote {len(data['test'])} test and {len(data['train'])} train rows to {OUT_PATH}")


if __name__ == "__main__":
    main()
