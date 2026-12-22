"""Optional Ragas run on the bundled public examples only. Requires a funded API account."""

import argparse
import asyncio
import csv
import json
import math
import os
from pathlib import Path

from .index import Index


async def run(limit):
    from openai import AsyncOpenAI
    from ragas.embeddings.base import embedding_factory
    from ragas.llms import llm_factory
    from ragas.metrics.collections import AnswerRelevancy, Faithfulness

    index = Index(False)
    with Path(__file__).with_name("questions.csv").open(encoding="utf8") as f:
        questions = list(csv.DictReader(f))[:limit]
    output = Path("results/optional_judge.json")
    output.parent.mkdir(exist_ok=True)
    rows = []
    async with AsyncOpenAI() as client:
        llm = llm_factory(os.environ["OPENAI_MODEL"], client=client)
        embeddings = embedding_factory(
            "openai",
            model=os.getenv("LAB_EMBED_MODEL", "text-embedding-3-small"),
            client=client,
        )
        faith = Faithfulness(llm=llm)
        relevance = AnswerRelevancy(llm=llm, embeddings=embeddings)
        for case in questions:
            q = case["question"]
            claims, hits = index.evidence(q)
            row = dict(question=q, refused=not claims)
            if claims:
                pair = dict(user_input=q, response=" ".join(c["quote"] for c in claims))
                scores = [
                    await faith.ascore(
                        **pair, retrieved_contexts=[r["text"] for r in hits[:3]]
                    ),
                    await relevance.ascore(**pair),
                ]
                for label, result in zip(("faithfulness", "relevancy"), scores):
                    val = float(result.value)
                    row[label] = val if math.isfinite(val) else None
            rows.append(row)
            output.write_text(json.dumps(rows, indent=2), encoding="utf8")
            print(len(rows), "of", len(questions))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--limit", type=int, default=1)
    p.add_argument(
        "--send-to-openai",
        action="store_true",
        help="Send public test passages to the model and incur charges",
    )
    args = p.parse_args()
    if not args.send_to_openai or not 1 <= args.limit <= 50:
        p.error("Select --send-to-openai and use a limit between 1 and 50")
    if not os.getenv("OPENAI_API_KEY") or not os.getenv("OPENAI_MODEL"):
        p.error("Missing OpenAI settings")
    asyncio.run(run(args.limit))
