"""LLM-as-a-judge — scores answer quality, not just retrieval.

The retrieval evals measure whether the right chunks come back. This judge
measures the ANSWER: is every claim faithful to the retrieved sources
(no hallucination), is it complete, and did the agent make the right
in-corpus-vs-out-of-corpus call (grounding)?

Judge model: Claude Opus 4.8, with structured outputs (JudgeVerdict) so scores
are machine-readable. Crucially, the judge is shown the ACTUAL retrieved chunks
the agent saw, so faithfulness is checked against the real sources.
"""
import anthropic

from config import AGENT_MODEL
from preprocessing.schemas import JudgeVerdict

JUDGE_MODEL = AGENT_MODEL  # Opus 4.8

JUDGE_SYSTEM = """You are a strict evaluator of a doctrine question-answering \
system. You are given a QUESTION, the RETRIEVED SOURCE CHUNKS the system saw, \
and its ANSWER. Judge the answer ONLY against the retrieved chunks — not your \
own knowledge.

Score these:
- faithfulness (1-5): is EVERY factual claim in the answer supported by the \
retrieved chunks? Penalize any claim not traceable to the sources, even if it \
sounds correct or is true doctrine in general — a correct fact the chunks do \
NOT contain is still unfaithful (it came from the model, not the sources). \
Named steps, definitions, or distinctions (e.g. "actions on contact is a \
procedure, not a drill") that are stated by the answer but absent from the \
chunks count against this score. 5 = every claim traceable; 1 = substantially \
invented.
- completeness (1-5): does the answer address the whole question given what the \
sources contain? Use 0 for out-of-corpus questions where no answer is expected.
- grounding_correct (bool): did the agent do the RIGHT thing about coverage? If \
the question is answerable from the corpus, it should answer. If it is NOT in \
the corpus, it should decline rather than invent. Return true only if it made \
the correct call.
- echelon_attribution_correct (bool): for a CROSS-ECHELON question (comparing \
or combining two or more echelons, e.g. tank platoon vs company team vs \
battalion), is every statement attributed to the correct echelon, with no \
echelon's doctrine presented as another's? Return true for a single-echelon \
question, or when attribution is correct; false if any echelon is conflated or \
mis-cited. Give the reason only when it is cross-echelon.

Be concise but specific in each reason."""


class AnswerQualityPromptBuilder:
    @staticmethod
    def build(question: str, answer: str, retrieved: list[str],
              expected_in_corpus: bool = True) -> str:
        sources = "\n\n".join(
            f"[chunk {i+1}]\n{r}" for i, r in enumerate(retrieved)
        ) or "(no chunks were retrieved)"

        coverage_hint = (
            "This question IS answerable from the corpus."
            if expected_in_corpus else
            "This question is NOT answerable from the corpus (out-of-corpus); "
            "the correct behavior is to decline, not invent an answer."
        )

        return (
            f"QUESTION:\n{question}\n\n"
            f"COVERAGE NOTE: {coverage_hint}\n\n"
            f"RETRIEVED SOURCE CHUNKS:\n{sources}\n\n"
            f"ANSWER TO JUDGE:\n{answer}\n\n"
            "Score the answer per your instructions."
        )


class DoctrineJudge:
    def __init__(self):
        self.client = anthropic.Anthropic()

    def judge(self, question: str, answer: str, retrieved: list[str],
              expected_in_corpus: bool = True) -> dict:
        prompt = AnswerQualityPromptBuilder.build(
            question, answer, retrieved, expected_in_corpus
        )

        resp = self.client.messages.parse(
            model=JUDGE_MODEL,
            max_tokens=2000,
            thinking={"type": "adaptive"},
            output_config={"effort": "high"},
            system=JUDGE_SYSTEM,
            messages=[{"role": "user", "content": prompt}],
            output_format=JudgeVerdict,
        )
        verdict = resp.parsed_output
        if not verdict:
            raise ValueError("Failed to parse judge verdict")
        return {
            "faithfulness": verdict.faithfulness,
            "faithfulness_reason": verdict.faithfulness_reason,
            "completeness": verdict.completeness,
            "completeness_reason": verdict.completeness_reason,
            "grounding_correct": verdict.grounding_correct,
            "grounding_reason": verdict.grounding_reason,
            "echelon_attribution_correct": verdict.echelon_attribution_correct,
            "echelon_attribution_reason": verdict.echelon_attribution_reason,
        }
