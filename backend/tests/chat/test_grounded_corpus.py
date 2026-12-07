from asyncio import run

import pytest

from app.assistant.agent import REFUSALS, answer_question
from app.chat.schemas import CitationPart, TextPart


@pytest.mark.integration
@pytest.mark.parametrize(
    ("question", "ticker", "expected_amounts"),
    [
        (
            "What were Apple's iPhone and Services net sales in fiscal 2025? Give both amounts and the units.",
            "AAPL",
            ("209,586", "109,158"),
        ),
        (
            "Compare the annual Google Cloud segment revenue disclosed by Alphabet for fiscal 2024 and 2025. Give the amounts in millions.",
            "GOOGL",
            ("43,229", "58,705"),
        ),
        (
            "What did NVIDIA disclose in its fiscal 2025 10-K about supply constraints or longer lead times?",
            "NVDA",
            (),
        ),
    ],
)
def test_answers_use_evidence_from_the_live_corpus(question, ticker, expected_amounts):
    answer, *citations = run(answer_question(question, []))
    assert isinstance(answer, TextPart)
    assert citations and all(isinstance(part, CitationPart) for part in citations)
    assert all(part.data.ticker == ticker for part in citations)
    assert all(f"[{part.data.number}]" in answer.text for part in citations)
    quotes = " ".join(part.data.quote for part in citations)
    print(answer.text, quotes, sep="\n", flush=True)
    for amount in expected_amounts:
        assert amount in quotes
        assert amount.replace(",", "") in answer.text.replace(",", "")
    if ticker == "NVDA":
        assert "lead times" in quotes.lower() or "supply constraints" in quotes.lower()


@pytest.mark.integration
@pytest.mark.parametrize(
    "question",
    [
        "What was Amazon's AWS operating margin in fiscal 2025? Use the Amazon filing only.",
        "Do the available filings prove that generative AI improved margins for any of these companies?",
        "How much revenue did they report?",
    ],
)
def test_agent_abstains_when_the_live_corpus_cannot_answer(question):
    (answer,) = run(answer_question(question, []))
    assert answer == TextPart(type="text", text=REFUSALS["insufficient_evidence"])
