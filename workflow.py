"""
workflow.py
Multi-stage AI workflow for the AI Study Pack Generator.

Stages:
1. Planning
2. Content generation
3. Assessment generation
4. Review / quality assurance
5. Refinement / final assembly
"""

import json
import os
import re
import time
from typing import Any, Callable, Dict, Optional

from groq import Groq

DEFAULT_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
MAX_SOURCE_CHARS = 22000
MAX_TOKENS = 7000


class WorkflowError(RuntimeError):
    """Raised when an AI workflow stage cannot complete safely."""


def get_groq_client(api_key: Optional[str] = None) -> Groq:
    key = (api_key or "").strip()
    if not key:
        key = os.getenv("GROQ_API_KEY", "").strip()
    if not key:
        raise WorkflowError(
            "Groq API key is missing. Add GROQ_API_KEY to Streamlit Secrets "
            "or enter it in the application sidebar."
        )
    return Groq(api_key=key)


def call_groq(
    client: Groq,
    stage: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.25,
    max_tokens: int = MAX_TOKENS,
    retries: int = 2,
) -> str:
    """Call Groq with bounded retries and stage-specific error messages."""
    last_error = None

    for attempt in range(retries + 1):
        try:
            response = client.chat.completions.create(
                model=DEFAULT_MODEL,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=temperature,
                max_tokens=max_tokens,
            )

            result = response.choices[0].message.content
            if not result or not result.strip():
                raise ValueError("The model returned an empty response.")

            return result.strip()

        except Exception as exc:
            last_error = exc
            if attempt < retries:
                time.sleep(1.5 * (attempt + 1))

    raise WorkflowError(
        f"{stage} stage failed after {retries + 1} attempts. "
        f"Check your Groq key, model availability, connection, and rate limits. "
        f"Details: {last_error}"
    )


def parse_json(text: str, stage: str) -> Dict[str, Any]:
    """Parse a JSON object, including responses wrapped in code fences."""
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)

    try:
        parsed = json.loads(cleaned)
        if not isinstance(parsed, dict):
            raise ValueError("Expected a JSON object.")
        return parsed
    except Exception as exc:
        raise WorkflowError(
            f"{stage} stage returned invalid JSON. Please retry. Details: {exc}"
        )


def planning_stage(
    client: Groq,
    learner: Dict[str, Any],
    source_text: str,
) -> Dict[str, Any]:
    """Create learning objectives, content outline, and assessment blueprint."""
    source_rule = (
        "Use the provided source as the primary reference. Do not claim that "
        "missing details are present in it."
        if source_text
        else "Use reliable general knowledge and define a sensible scope."
    )

    prompt = f"""
Create a personalized learning plan. Return ONLY valid JSON with these keys:
{{
  "title": "study pack title",
  "scope": "what the pack covers",
  "learning_objectives": ["4 to 6 measurable objectives"],
  "topic_outline": ["ordered sections"],
  "difficulty_strategy": "how to explain this at the learner's level",
  "assessment_blueprint": {{
    "mcq_count": {learner["mcq_count"]},
    "short_question_count": 5,
    "long_question_count": 3,
    "flashcard_count": 8
  }},
  "study_schedule": ["sessions that fit the requested duration"],
  "assumptions": ["assumptions or limitations"]
}}

LEARNER PROFILE:
{json.dumps(learner, ensure_ascii=False)}

SOURCE RULE:
{source_rule}

SOURCE MATERIAL:
{source_text[:MAX_SOURCE_CHARS] if source_text else "[No source material supplied.]"}
"""
    raw = call_groq(
        client,
        "Planning",
        "You are an instructional designer. Create structured, realistic learning plans. Return valid JSON only.",
        prompt,
        temperature=0.2,
        max_tokens=2200,
    )
    return parse_json(raw, "Planning")


def content_generation_stage(
    client: Groq,
    learner: Dict[str, Any],
    plan: Dict[str, Any],
    source_text: str,
) -> str:
    """Generate study notes using the approved plan and source material."""
    prompt = f"""
Create the study-content draft. Follow the plan and learner profile.

LEARNER:
{json.dumps(learner, ensure_ascii=False)}

APPROVED PLAN:
{json.dumps(plan, ensure_ascii=False)}

SOURCE MATERIAL:
{source_text[:MAX_SOURCE_CHARS] if source_text else "[No source supplied; use general knowledge.]"}

Return Markdown with:
# Study Pack: [title]
## Topic overview
## Detailed study notes
Follow the planned outline. Define key terms, explain concepts step by step,
and include examples, comparisons, and common mistakes.
## Important terms and definitions
## Quick revision summary
## Common misconceptions

Be accurate, clear, and appropriate for the learner's level. Prioritize supplied
source material. Clearly label additional background knowledge when relevant.
Do not create quizzes or flashcards in this stage.
"""
    return call_groq(
        client,
        "Content generation",
        "You are an expert tutor. Write accurate, student-friendly notes with clear explanations.",
        prompt,
        temperature=0.35,
    )


def assessment_stage(
    client: Groq,
    learner: Dict[str, Any],
    plan: Dict[str, Any],
    content: str,
) -> str:
    """Generate questions and flashcards aligned with the plan and notes."""
    prompt = f"""
Create the assessment material for this study pack.

LEARNER:
{json.dumps(learner, ensure_ascii=False)}

PLAN:
{json.dumps(plan, ensure_ascii=False)}

CONTENT DRAFT:
{content[:18000]}

Return Markdown with:
## Multiple-choice questions
Create exactly {learner["mcq_count"]} MCQs. Each must have four options A-D,
one correct answer, and a brief explanation.
## Short-answer questions
Create exactly 5 questions with concise model answers.
## Long-answer / exam questions
Create exactly 3 questions with structured answer outlines.
## Flashcards
Create exactly 8 flashcards in **Q:** / **A:** format.
## Self-assessment checklist
Create 5-8 checkable statements.

Questions must test the learning objectives and supplied notes. Make answer keys
consistent. Do not add unrelated topics.
"""
    return call_groq(
        client,
        "Assessment",
        "You are an assessment designer. Create fair, unambiguous questions and verify answers against the supplied notes.",
        prompt,
        temperature=0.25,
    )


def review_stage(
    client: Groq,
    learner: Dict[str, Any],
    plan: Dict[str, Any],
    content: str,
    assessment: str,
) -> Dict[str, Any]:
    """Review the drafts and return structured quality feedback."""
    prompt = f"""
Review the draft study pack. Do not rewrite it yet.
Return ONLY valid JSON with this structure:
{{
  "status": "pass or needs_revision",
  "score_out_of_10": 0,
  "coverage_gaps": [],
  "accuracy_concerns": [],
  "clarity_issues": [],
  "assessment_issues": [],
  "consistency_issues": [],
  "required_changes": [],
  "summary": "short review summary"
}}

Check objective coverage, level, clarity, factual consistency, question counts,
and whether answers agree with the content. Be specific. Do not invent issues.

LEARNER:
{json.dumps(learner, ensure_ascii=False)}

PLAN:
{json.dumps(plan, ensure_ascii=False)}

CONTENT:
{content[:15000]}

ASSESSMENT:
{assessment[:15000]}
"""
    raw = call_groq(
        client,
        "Review",
        "You are a strict educational quality reviewer. Return valid JSON only.",
        prompt,
        temperature=0.1,
        max_tokens=2500,
    )
    return parse_json(raw, "Review")


def refinement_stage(
    client: Groq,
    learner: Dict[str, Any],
    plan: Dict[str, Any],
    content: str,
    assessment: str,
    review: Dict[str, Any],
) -> str:
    """Apply review feedback and assemble the final study pack."""
    prompt = f"""
Create the final complete study pack by refining the drafts.
Apply the review feedback, fix inconsistencies, preserve correct material,
and improve clarity. Do not add unsupported facts.

LEARNER:
{json.dumps(learner, ensure_ascii=False)}

PLAN:
{json.dumps(plan, ensure_ascii=False)}

REVIEW FEEDBACK:
{json.dumps(review, ensure_ascii=False)}

CONTENT DRAFT:
{content[:17000]}

ASSESSMENT DRAFT:
{assessment[:17000]}

Return one complete Markdown document with:
# AI Study Pack: [title]
## 1. Learning objectives
## 2. Topic overview
## 3. Detailed study notes
## 4. Important terms and definitions
## 5. Quick revision summary
## 6. Multiple-choice questions
## 7. Short-answer questions
## 8. Long-answer / exam questions
## 9. Flashcards
## 10. Personalized study plan
## 11. Self-assessment checklist
## 12. Review notes and limitations

Ensure questions have answers and explanations. Never claim that questions are
guaranteed to appear in an exam. Return only the final study pack.
"""
    return call_groq(
        client,
        "Refinement",
        "You are a senior educational editor. Apply review feedback and assemble a polished final study pack.",
        prompt,
        temperature=0.2,
    )


def run_study_pack_workflow(
    learner: Dict[str, Any],
    source_text: str,
    api_key: Optional[str] = None,
    progress_callback: Optional[Callable[[int, str], None]] = None,
) -> Dict[str, Any]:
    """
    Run all five stages in sequence.
    Each stage receives explicit context from previous stages.
    Raises WorkflowError if any stage fails; no incomplete result is returned.
    """
    if not learner.get("topic") and not source_text.strip():
        raise WorkflowError("Enter a topic or provide study material.")

    if len(source_text) > MAX_SOURCE_CHARS:
        source_text = source_text[:MAX_SOURCE_CHARS]

    client = get_groq_client(api_key)
    result: Dict[str, Any] = {
        "learner": learner,
        "model": DEFAULT_MODEL,
        "source_characters": len(source_text),
    }

    stages = [
        ("Planning", "Designing learning objectives and study outline..."),
        ("Content generation", "Writing personalized notes and explanations..."),
        ("Assessment", "Creating MCQs, exam questions, and flashcards..."),
        ("Review", "Checking coverage, clarity, and answer consistency..."),
        ("Refinement", "Applying review feedback and assembling the final pack..."),
    ]

    def update(index: int):
        if progress_callback:
            progress_callback(index, stages[index][0], stages[index][1])

    update(0)
    result["plan"] = planning_stage(client, learner, source_text)

    update(1)
    result["content_draft"] = content_generation_stage(
        client, learner, result["plan"], source_text
    )

    update(2)
    result["assessment_draft"] = assessment_stage(
        client, learner, result["plan"], result["content_draft"]
    )

    update(3)
    result["review"] = review_stage(
        client,
        learner,
        result["plan"],
        result["content_draft"],
        result["assessment_draft"],
    )

    update(4)
    result["final_pack"] = refinement_stage(
        client,
        learner,
        result["plan"],
        result["content_draft"],
        result["assessment_draft"],
        result["review"],
    )

    return result
