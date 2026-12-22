"""Compare three retrieval methods on the same 50 labelled examples."""

import csv
import json
from pathlib import Path

from .index import Index


def evaluate():
    index = Index(False)
    with Path(__file__).with_name("questions.csv").open(encoding="utf8") as f:
        questions = list(csv.DictReader(f))
    results = {}
    for mode in ("dense", "keyword", "hybrid"):
        rows = []
        for case in questions:
            q, target, phrase = case.values()
            claims, hits = index.evidence(q, mode)
            answer = " ".join(c["quote"] for c in claims)
            rank = next(
                (i for i, h in enumerate(hits, 1) if h["title"] == target), None
            )
            rows.append(
                dict(
                    **case,
                    rank=rank,
                    first=hits[0]["title"] if hits else "",
                    answer=answer,
                    passed=(rank == 1 and phrase.lower() in answer.lower())
                    if target
                    else not claims,
                    verified=all(
                        c["quote"] in index.by_id[c["id"]]["text"] for c in claims
                    ),
                )
            )
        known = [r for r in rows if r["document"]]
        unknown = [r for r in rows if not r["document"]]
        metrics = {
            "documents": index.count,
            "chunks": len(index.rows),
            "questions": len(rows),
            "known": len(known),
            "top1": sum(r["rank"] == 1 for r in known),
            "top3": sum((r["rank"] or 99) <= 3 for r in known),
            "answer_checks": sum(r["passed"] for r in known),
            "unknown": len(unknown),
            "refusals": sum(r["passed"] for r in unknown),
            "answered": sum(bool(r["answer"]) for r in rows),
            "verbatim": sum(bool(r["answer"]) and r["verified"] for r in rows),
        }
        results[mode] = dict(metrics=metrics, rows=rows)
        print(mode, metrics)
    return results


if __name__ == "__main__":
    Path("results").mkdir(exist_ok=True)
    Path("results/retrieval.json").write_text(
        json.dumps(evaluate(), indent=2), encoding="utf8"
    )
