# Evaluation guide

## Concepts

| Term | Meaning |
|---|---|
| Dataset | A named set of cases |
| Case | Question, category, expected behaviour (`answer` or `abstain`), graded relevant documents, verbatim evidence snippets, optional reference answer, and `access_role` (the minimum role that may see the evidence) |
| Run | A dataset executed against one pipeline version, **as a role**, optionally with answer generation and an LLM judge. The configuration is snapshotted, so later pipeline edits don't rewrite history. |
| Experiment | Several runs (arms) over the same dataset, with computed findings |

## Label-based metrics

These are implemented in `backend/app/evaluation/metrics.py`. Each has a unit test.

Ranking is evaluated at **document** level: ranked chunks are collapsed to documents by first occurrence. Labels therefore stay valid when chunking changes, which is what makes chunk-size experiments fair. Passage-level quality is measured separately by *evidence hit@k*.

- `hit@k` = 1 if any relevant document ∈ top-k
- `recall@k` = |relevant ∩ top-k| / |relevant|
- `precision@k` = |relevant ∩ top-k| / k
- `mrr@10` = 1 / rank of the first relevant document (0 if none in the top 10)
- `ndcg@k` = DCG@k / IDCG@k with gain 2^grade − 1 and discount log2(rank + 1)
- `evidence_hit@k`: a normalised evidence snippet is contained in one of the top-k chunks
- `citation_precision`: |cited documents ∩ labelled relevant| / |cited documents|
- `citation_support`: mean lexical support of answer sentences by their cited passage
- `answer_f1`: token-level F1 against the reference answer (SQuAD style)
- `false_abstention`: abstained on an `answer` case
- `correct_abstention`: abstained on an `abstain` case

Pass criteria:
- An `answer` case passes when hit@5 = 1, the system did not abstain, and, if answers were generated, citation precision ≥ 0.5 with at least one cited source of grade ≥ 2.
- An `abstain` case passes when the system abstained.

Every failed case stores a human-readable `failure_reason`. The failure-analysis view groups cases by that reason.

## Model-judged metrics

`backend/app/evaluation/judge.py` asks an LLM for faithfulness, answer relevance, context precision and context recall, each scored from 0 to 1, plus a one-sentence rationale. These scores are:

- run only when a judge model is chosen and its provider key is configured;
- stored in a separate `judge` field per result and aggregated under `model_judged`;
- always shown in the UI with a "model-judged" label, never mixed into label-based tables.

## Writing good cases

1. Write the question as a user would ask it, not with the document's own wording. The *semantic* category exists for this.
2. Grade the relevant documents:
   - 3 = authoritative;
   - 2 = needed for a complete answer;
   - 1 = related or superseded.
3. Copy evidence **verbatim** from the source: matching is a normalised substring check.
4. For superseded content, label only the current version. Leave the old one unlabelled, or label it grade 1 when it states the same fact.
5. For restricted content, set `access_role`. Runs below that role treat the case as `abstain`.
6. Include no-evidence questions near the corpus topic (for example, a Berlin Wi-Fi password when Berlin appears only in a per-diem table). They are what test abstention.

## Importing a dataset

`POST /api/evaluations/datasets/upload` accepts **JSON** or **CSV** files of up to 2 MB. The UI has the same option under *Evaluation → Datasets → New dataset*. Document references can be UUIDs or exact document titles. Unknown references are rejected with a 422.

The JSON format looks like this:

```json
{"name": "Security policy checks", "description": "…", "cases": [
  {"question": "What is the minimum password length?", "category": "exact", "expected_behavior": "answer",
   "relevant_documents": [{"document_id": "Information Security Policy v4.2", "grade": 3}],
   "evidence": ["Passwords must be at least 14 characters long"],
   "reference_answer": "At least 14 characters."}
]}
```

The CSV format has the columns `question, reference_answer, relevant_document_ids, evidence, category, expected_behavior, access_role`. Separate multiple values in one cell with `|`.

Categories: `exact`, `semantic`, `multi_document`, `conflicting`, `outdated`, `permission`, `no_evidence`, `other`.

## Reproducing the demo numbers

```bash
docker compose exec api python -m app.seed.seed --reset
```

This rebuilds the corpus, both indexes, the dataset, the baseline runs (Owner and Member) and the five-arm experiment. Ranking metrics are deterministic for a given model version. Latency depends on the hardware.
