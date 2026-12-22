# 03 · RAG Pipeline with Hybrid Search

**Problem.** Students need checkable answers from handbooks and reference material. Exact identifiers matter for programming questions, while other queries use wording that differs from a source. This project combines both kinds of matching and shows the evidence.

```mermaid
flowchart TD
    A[Documents] --> B[Headings and overlapping chunks]
    B --> C[BM25 index]
    B --> D[Dense LSA in Qdrant]
    Q[Question] --> C
    Q --> D
    C --> E[Reciprocal rank fusion]
    D --> E
    E --> F[Rerank candidates]
    F -->|Weak overlap| G[Abstain]
    F -->|Supported| H[Select and check quotes]
    H --> I[Answer with source link]
```

## Read the implementation

1. [index.py](index.py) loads 798 Python API reference entries, 12 fictional campus records and optional local files. PDF pages and Markdown headings form sections. Windows hold at most 115 words with 22 words of overlap. The chunk ID includes the source and the text so a changed source does not silently reuse a citation.
2. BM25 scores lexical matches. TF-IDF and a 96-component truncated SVD produce dense latent semantic analysis vectors, learned locally from this corpus. Qdrant runs embedded in memory with cosine distance. The index is rebuilt on startup.
3. Each method contributes up to 45 candidates. Reciprocal rank fusion adds `1 / (60 + rank)` for each list containing the chunk. A deterministic reranker considers the best 32 candidates, combining term coverage, title, sentence matches and exact identifiers.
4. The support check requires at least half the distinct query terms and a second matching term or a sufficiently distinctive single match. A weak top result triggers a refusal. The default answer extracts one or two sentences. Optional live assistance selects quotes. [service.py](service.py) checks each quote against the retrieved chunk and rejects invented text.
5. A matching quote can still be irrelevant. The check proves that the words exist in the cited passage. It cannot establish semantic entailment or the truth of the original document.

## A reproducible experiment

Run `python -m rag.evaluate` to compare all methods using the [same questions](questions.csv) and the original documents. The expected document, expected phrase, actual answer and source rank appear in [the result file](../results/retrieval.json). Unsupported cases have empty expected fields. These are development examples, including questions used to adjust the code. Create a separate unseen set for a final report.

| Method | Top source / 45 | Source in first three / 45 | Correct source and phrase / 45 | Refused / 5 unknown |
| --- | ---: | ---: | ---: | ---: |
| Dense LSA | 30 | 38 | 26 | 5 |
| BM25 | 41 | 44 | 40 | 5 |
| Hybrid with reranker | 45 | 45 | 44 | 5 |

**Case study.** An early exact-name check treated `json.dump` as a match inside `json.dumps`. A dotted-name boundary check and a preference for the opening chunk corrected that example. A useful example for evaluation remains. The `queue.Queue.join` query retrieves the right entry but selects a passage without the expected word *processed*. The quoted answer still explains the condition correctly. This example shows the limits of checking literal phrases.

**Your extension.** Ask two classmates to each write 15 fresh questions over permitted course documents. Freeze the ranking rules before testing. Record the top source, whether every statement is supported, how often the program abstains, and one error per method. Separate development and test examples.

Read [Qdrant hybrid queries](https://qdrant.tech/documentation/concepts/hybrid-queries/) for background. This implementation computes fusion in Python. Optional paid evaluation is separate. See `python -m rag.judge --help` for details.
