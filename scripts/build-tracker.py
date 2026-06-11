#!/usr/bin/env python3
"""Build public/data/tracker.json from the robertium Postgres DB.

Reads prospective_tracking joined with repurposing_hypotheses and writes
a static JSON payload consumed by TrackerPage.astro.

Usage:
    python3 scripts/build-tracker.py

Requires psql to be available and the DB to be accessible at
postgresql://robertium:robertium@localhost:5433/robertium.
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = ROOT / "public" / "data" / "tracker.json"

DSN = "postgresql://robertium:robertium@localhost:5433/robertium"

# Explicit whitelist — exactly these 4 in this order
SPOTLIGHT_WHITELIST = [
    {"drug": "ABT-639",    "mediator": "CACNA1H", "outcome": "generalized epilepsy", "rh_id": 71736},
    {"drug": "reparixin",  "mediator": "CXCR2",   "outcome": "ulcerative colitis",   "rh_id": 24975},
    {"drug": "TAK-242",    "mediator": "TLR4",    "outcome": "heart failure",         "rh_id": 47073},
    {"drug": "siltuximab", "mediator": "IL6",     "outcome": "atrial fibrillation",  "rh_id": 59107},
]

# Hard-blocked from featured — never show even if they pass any filter
SPOTLIGHT_EXCLUSIONS = [
    ("IL-17A", "inflammatory bowel disease"),
    ("IL-17A", "IBD"),
    ("IL-17A", "fibrosis"),
    ("VEGF",   "Alzheimer"),
]

SPOTLIGHT_SQL = """
SELECT
  rh.id                    AS hypothesis_id,
  rh.drug,
  rh.mediator,
  rh.outcome,
  rh.drug_domain           AS domain_source,
  rh.outcome_domain        AS domain_target,
  rh.outreach_quality,
  rh.outreach_score,
  rh.score,
  rh.a_to_b_evidence_count,
  rh.b_to_c_evidence_count,
  rh.direct_a_to_c_count,
  rh.a_to_b_predicate,
  rh.b_to_c_predicate,
  he.ot_nonliterature_score,
  CASE
    WHEN he.novelty_class = 'novel_candidate' THEN 'novel_candidate'
    WHEN he.novelty_class = 'known_indication' THEN 'known_indication'
    ELSE 'not_assessed'
  END AS novelty
FROM repurposing_hypotheses rh
JOIN hypothesis_enrichment he ON he.hypothesis_id = rh.id
WHERE rh.id = ANY(%s)
"""

SQL = """
SELECT
  pt.hypothesis_id,
  pt.drug, pt.mediator, pt.outcome,
  pt.domain_source, pt.domain_target,
  pt.quality_tier,
  pt.score,
  pt.status,
  pt.snapshot_date::text AS prediction_date,
  pt.frozen_at::text,
  pt.baseline_pmid_count,
  pt.current_pmid_count,
  pt.new_pmids_since_freeze,
  pt.baseline_trial_count,
  pt.baseline_trial_nct_ids,
  pt.new_trial_nct_ids,
  pt.last_check_date::text,
  pt.last_checked_at::text,
  pt.support_first_seen_at::text,
  rh.a_to_b_evidence_count,
  rh.b_to_c_evidence_count,
  rh.direct_a_to_c_count,
  rh.a_to_b_predicate,
  rh.b_to_c_predicate,
  rh.outreach_quality,
  rh.outreach_score,
  CASE
    WHEN he.novelty_class = 'novel_candidate' THEN 'novel_candidate'
    WHEN he.novelty_class = 'known_indication' THEN 'known_indication'
    ELSE 'not_assessed'
  END AS novelty,
  he.drug_indication_known,
  he.tautology_flag,
  he.outcome_too_broad,
  he.direction_status AS enrichment_direction_status,
  he.ot_nonliterature_score,
  he.mediator_ensembl,
  he.ot_disease_id
FROM prospective_tracking pt
JOIN repurposing_hypotheses rh ON rh.id = pt.hypothesis_id
LEFT JOIN hypothesis_enrichment he ON he.hypothesis_id = pt.hypothesis_id
WHERE rh.is_duplicate = false
  AND rh.outreach_quality IS NOT NULL
ORDER BY pt.current_pmid_count DESC, pt.score DESC NULLS LAST, rh.id ASC
"""

STRIP_FIELDS = {
    "drug_indication_known",
    "tautology_flag",
    "outcome_too_broad",
    "enrichment_direction_status",
    "mediator_ensembl",
    "ot_disease_id",
}


def run_query(sql: str) -> Any:
    """Execute a SQL query via psql and return parsed JSON rows."""
    wrapped = f"SELECT json_agg(row_to_json(t)) FROM ({sql}) t"
    cmd = [
        "psql",
        DSN,
        "-At",
        "-c",
        wrapped,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"psql error:\n{result.stderr}", file=sys.stderr)
        sys.exit(1)
    out = result.stdout.strip()
    if not out or out == "":
        return []
    return json.loads(out)


def run_query_params(sql: str, params: tuple) -> Any:
    """Execute a parameterized SQL query via psql using stdin."""
    # Build a literal query by substituting params (only supports list/tuple of ints here)
    ids_literal = "{" + ",".join(str(i) for i in params[0]) + "}"
    literal_sql = sql.replace("%s", f"'{ids_literal}'::int[]")
    return run_query(literal_sql)


def build_spotlight_from_whitelist() -> list:
    """
    Build spotlight from the explicit SPOTLIGHT_WHITELIST.
    Queries hypothesis_enrichment read-only by rh.id.
    Returns exactly the whitelisted items in whitelist order.
    Hard-blocks any row whose (mediator, outcome) matches SPOTLIGHT_EXCLUSIONS.
    """
    ids = [entry["rh_id"] for entry in SPOTLIGHT_WHITELIST]
    rows = run_query_params(SPOTLIGHT_SQL, (ids,))
    if rows is None:
        rows = []

    # Index by rh.id
    by_id: dict = {r["hypothesis_id"]: r for r in rows}

    result = []
    for entry in SPOTLIGHT_WHITELIST:
        rh_id = entry["rh_id"]
        row = by_id.get(rh_id)
        if row is None:
            print(f"  WARNING: whitelist item rh.id={rh_id} ({entry['drug']} → {entry['mediator']} → {entry['outcome']}) not found in DB", file=sys.stderr)
            continue

        # Hard-block exclusions
        med = (row.get("mediator") or "").strip()
        out = (row.get("outcome") or "").lower()
        blocked = False
        for ex_med, ex_out in SPOTLIGHT_EXCLUSIONS:
            if med.upper() == ex_med.upper() and ex_out.lower() in out:
                print(f"  HARD BLOCK: {row['drug']} → {med} → {row['outcome']} matches exclusion ({ex_med} → {ex_out})", file=sys.stderr)
                blocked = True
                break
        if blocked:
            continue

        # Normalise quality_tier to 'high'|'mid' (spotlight items are manually curated)
        oq = row.get("outreach_quality") or "mid"
        quality = oq if oq in ("high", "mid") else "mid"

        result.append({
            "hypothesis_id": row["hypothesis_id"],
            "drug":          entry["drug"],       # use canonical whitelist name
            "mediator":      entry["mediator"],   # use canonical whitelist mediator
            "outcome":       entry["outcome"],    # use canonical whitelist outcome
            "domain_source": row.get("domain_source") or "",
            "domain_target": row.get("domain_target") or "",
            "quality_tier":  quality,
            "score":         row.get("score"),
            "status":        "pending",
            "prediction_date": None,
            "frozen_at":     None,
            "baseline_pmid_count": 0,
            "current_pmid_count":  0,
            "new_pmids_since_freeze": [],
            "baseline_trial_count": 0,
            "baseline_trial_nct_ids": [],
            "new_trial_nct_ids": [],
            "last_check_date": None,
            "last_checked_at": None,
            "support_first_seen_at": None,
            "a_to_b_evidence_count": row.get("a_to_b_evidence_count"),
            "b_to_c_evidence_count": row.get("b_to_c_evidence_count"),
            "direct_a_to_c_count":   row.get("direct_a_to_c_count"),
            "a_to_b_predicate":      row.get("a_to_b_predicate"),
            "b_to_c_predicate":      row.get("b_to_c_predicate"),
            "outreach_quality":      quality,
            "outreach_score":        row.get("outreach_score"),
            "novelty":               row.get("novelty") or "novel_candidate",
            "ot_nonliterature_score": row.get("ot_nonliterature_score"),
        })

    return result


def main() -> int:
    print("Querying DB …")
    rows = run_query(SQL)
    if rows is None:
        rows = []

    # Compute spotlight from explicit whitelist (read-only hypothesis_enrichment query)
    spotlight_rows = build_spotlight_from_whitelist()

    # Strip internal filter fields from ledger rows (keep novelty and ot_nonliterature_score)
    rows = [{k: v for k, v in r.items() if k not in STRIP_FIELDS} for r in rows]

    # Aggregate counts
    total = len(rows)
    strong_support = sum(1 for r in rows if r.get("status") == "strong_support")
    partial_support = sum(1 for r in rows if r.get("status") == "partial_support")
    pending = sum(1 for r in rows if r.get("status") == "pending")
    total_new_pmids = sum(r.get("current_pmid_count") or 0 for r in rows)

    exported_at = datetime.now(timezone.utc).isoformat()

    payload = {
        "metadata": {
            "snapshot_name": "v2_2026_05_12",
            "prediction_date": "2026-05-12",
            "exported_at": exported_at,
            "total": total,
            "strong_support": strong_support,
            "partial_support": partial_support,
            "pending": pending,
            "total_new_pmids": total_new_pmids,
            "spotlight_count": len(spotlight_rows),
            "methodology": {
                "what_this_tracks": (
                    "Accumulation of new PubMed citations after the prediction "
                    "freeze date 2026-05-12. This is a novelty-tracking system — "
                    "accumulation of confirmations over time does not constitute "
                    "direct proof of the hypothesis."
                ),
                "pubmed_match_criteria": (
                    "(drug[tiab]) AND (outcome[tiab]) AND "
                    "(therapeutic OR treatment OR therapy OR clinical trial)[tiab]"
                ),
                "status_thresholds": {
                    "pending": "0 new PMIDs",
                    "partial_support": "1–2 new PMIDs",
                    "strong_support": "3+ new PMIDs",
                },
                "evidence_at_prediction": (
                    "a_to_b_evidence_count and b_to_c_evidence_count are "
                    "mediated-path literature counts from the Robertium graph at "
                    "prediction time. direct_a_to_c_count is direct drug→outcome "
                    "literature at prediction time. These describe the hypothesis "
                    "graph structure, not clinical evidence."
                ),
                "disclaimer": (
                    "Robertium is a novelty engine. The tracker shows literature "
                    "accumulation after a fixed date — it does not promise direct "
                    "causal evidence or clinical validity. No hypothesis text on "
                    "this page was generated by an LLM."
                ),
            },
        },
        "spotlight_rows": spotlight_rows,
        "rows": rows,
    }

    OUT_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")

    print(f"Exported {total} rows → {OUT_PATH.relative_to(ROOT)}")
    print(
        f"  strong_support={strong_support}  partial_support={partial_support}  "
        f"pending={pending}  total_new_pmids={total_new_pmids}"
    )
    print(f"  spotlight={len(spotlight_rows)}")
    for r in spotlight_rows:
        score = r.get("ot_nonliterature_score")
        score_str = f"{score:.4f}" if score is not None else "None"
        print(f"    {r['drug']} → {r['mediator']} → {r['outcome']} (ot_nonliterature_score={score_str})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
