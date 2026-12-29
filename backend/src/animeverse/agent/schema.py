"""Report schemas. `GeneratedReport` is what the LLM must produce; `Report` is what the API returns."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class Paragraph(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    citations: list[str] = Field(default_factory=list, max_length=8)
    kind: Literal["fact", "interpretation"] = "fact"


class Section(BaseModel):
    heading: str = Field(min_length=1, max_length=120)
    paragraphs: list[Paragraph] = Field(min_length=1, max_length=12)


class GeneratedReport(BaseModel):
    scope_statement: str = Field(
        min_length=1, max_length=600, description="Which work/adaptation/arc this report covers and up to what point"
    )
    summary: str = Field(min_length=1, max_length=1500)
    sections: list[Section] = Field(min_length=1, max_length=10)
    themes: list[str] = Field(default_factory=list, max_length=12)
    insufficient_evidence: list[str] = Field(
        default_factory=list, max_length=10, description="Topics the evidence did not cover"
    )


def tool_schema() -> dict[str, Any]:
    """JSON schema handed to the LLM (Anthropic tool input_schema / Ollama format)."""
    return {
        "type": "object",
        "required": ["scope_statement", "summary", "sections"],
        "properties": {
            "scope_statement": {
                "type": "string",
                "description": "What this report covers (work, adaptation, arc, endpoint). One or two sentences.",
            },
            "summary": {"type": "string", "description": "2-4 sentence overview, plain text."},
            "sections": {
                "type": "array",
                "minItems": 1,
                "maxItems": 10,
                "items": {
                    "type": "object",
                    "required": ["heading", "paragraphs"],
                    "properties": {
                        "heading": {"type": "string"},
                        "paragraphs": {
                            "type": "array",
                            "minItems": 1,
                            "items": {
                                "type": "object",
                                "required": ["text", "citations", "kind"],
                                "properties": {
                                    "text": {"type": "string"},
                                    "citations": {
                                        "type": "array",
                                        "items": {"type": "string", "pattern": "^E[0-9]+$"},
                                        "description": "Evidence ids that directly support this paragraph",
                                    },
                                    "kind": {
                                        "type": "string",
                                        "enum": ["fact", "interpretation"],
                                        "description": "fact = stated in the cited evidence; interpretation = your "
                                        "analysis",
                                    },
                                },
                            },
                        },
                    },
                },
            },
            "themes": {"type": "array", "items": {"type": "string"}, "maxItems": 12},
            "insufficient_evidence": {"type": "array", "items": {"type": "string"}, "maxItems": 10},
        },
    }


class Report(BaseModel):
    id: str
    entity_ref: str
    entity_id: str | None = None
    title: str
    depth: Literal["quick", "deep"]
    spoiler_mode: Literal["safe", "full"]
    spoiler_label: str
    status: Literal["complete", "excerpts_only", "rejected"]
    ai_generated: bool
    provider: str
    model: str | None = None
    demo: bool = False
    scope_statement: str
    summary: str | None = None
    sections: list[Section] = Field(default_factory=list)
    themes: list[str] = Field(default_factory=list)
    insufficient_evidence: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    tool_trace: list[dict[str, Any]] = Field(default_factory=list)
    confidence: dict[str, Any] = Field(default_factory=dict)
    retrieved_at: str | None = None
    generated_at: str
