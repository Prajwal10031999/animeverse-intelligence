"""Bounded report agent.

Plan → retrieve (entity bundle + Wikipedia via MCP) → filter evidence by spoiler mode → generate with the configured
LLM (Anthropic may call research tools, at most MAX_TOOL_CALLS) → validate (schema, citations, spoiler screen) →
repair once or reject → persist. Factual metadata always comes from reconciled source data, never from the LLM.
"""

from __future__ import annotations

import json
import logging
import secrets
from typing import Any

from ..db import Database, utc_now
from ..evidence.evidence import CONTEXT_SECTIONS, SPOILER_SECTIONS, EvidenceSet, collect_evidence
from ..http import SourceError
from ..llm.providers import LLMError, LLMProvider
from ..services.entities import CREATOR_ROLE_WORDS, EntityService
from ..sources.registry import SourceRegistry
from .prompts import REPAIR_PROMPT, system_prompt, user_prompt
from .schema import GeneratedReport, Paragraph, Report, Section, tool_schema
from .validation import check_citations, parse_report, spoiler_findings

log = logging.getLogger(__name__)
MAX_TOOL_CALLS = 6
MAX_GENERATIONS = 2
MAX_TURNS = MAX_TOOL_CALLS + MAX_GENERATIONS + 1
REPORT_CACHE_HOURS = 24

RESEARCH_TOOLS = [
    {
        "name": "search_wikipedia",
        "description": "Search Wikipedia for pages related to this work (e.g. an "
        "adaptation or arc). Returns titles and short intros as new evidence.",
        "input_schema": {
            "type": "object",
            "required": ["query"],
            "properties": {"query": {"type": "string", "maxLength": 200}},
        },
    },
    {
        "name": "read_wikipedia_article",
        "description": "Read a Wikipedia article by exact title. Returns its "
        "sections as new evidence (spoiler sections are withheld in spoiler-free mode).",
        "input_schema": {
            "type": "object",
            "required": ["title"],
            "properties": {"title": {"type": "string", "maxLength": 255}},
        },
    },
]


def _xml_escape(text: str) -> str:
    return text.replace("<", "‹").replace(">", "›")


def evidence_xml(items) -> str:
    return "\n".join(
        f'<evidence id="{i.id}" source="{_xml_escape(i.title)}" spoiler_risk="{i.spoiler_risk}">\n'
        f"{_xml_escape(i.text)}\n</evidence>"
        for i in items
    )


class ReportAgent:
    def __init__(self, db: Database, entities: EntityService, registry: SourceRegistry, llm: LLMProvider):
        self.db, self.entities, self.registry, self.llm = db, entities, registry, llm

    # ------------------------------------------------------------------ public
    def get(self, report_id: str) -> Report | None:
        row = self.db.one("SELECT report_json FROM reports WHERE id = ?", (report_id,))
        return Report.model_validate_json(row["report_json"]) if row else None

    def _cached(self, ref: str, depth: str, spoiler: str) -> Report | None:
        row = self.db.one(
            "SELECT report_json FROM reports WHERE entity_ref=? AND depth=? AND spoiler_mode=? AND provider=? AND "
            "status IN ('complete','excerpts_only') AND created_at >= strftime('%Y-%m-%dT%H:%M:%SZ','now',?) "
            "ORDER BY created_at DESC LIMIT 1",
            (ref, depth, spoiler, self.llm.name, f"-{REPORT_CACHE_HOURS} hours"),
        )
        return Report.model_validate_json(row["report_json"]) if row else None

    async def create(self, ref: str, depth: str, spoiler_mode: str, refresh: bool = False) -> Report:
        if not refresh and (cached := self._cached(ref, depth, spoiler_mode)):
            return cached
        trace: list[dict[str, Any]] = [
            {"step": "plan", "detail": f"depth={depth}, spoilers={spoiler_mode}, llm={self.llm.name}"}
        ]
        bundle = await self.entities.bundle(ref)
        trace.append(
            {
                "step": "retrieve",
                "tool": "entity_bundle",
                "ok": True,
                "detail": f"{len(bundle['sources'])} linked source records",
            }
        )
        article = None
        if bundle.get("wikipedia"):
            try:
                article = await self.registry.wikipedia.article(
                    pageid=bundle["wikipedia"]["pageid"],
                    intro_only=False,
                    max_chars=40000 if depth == "deep" or spoiler_mode == "full" else 15000,
                )
                trace.append(
                    {
                        "step": "retrieve",
                        "tool": "mcp:get_wikipedia_article",
                        "ok": True,
                        "detail": article.get("title"),
                    }
                )
            except SourceError as exc:
                trace.append(
                    {"step": "retrieve", "tool": "mcp:get_wikipedia_article", "ok": False, "detail": exc.message}
                )
        ev = collect_evidence(
            bundle["synopses"],
            bundle["background"],
            article,
            spoiler_mode=spoiler_mode,
            depth=depth,
            work_title=bundle["titles"]["preferred"],
        )
        trace.append({"step": "filter", "detail": f"{len(ev.items)} evidence items after spoiler filter"})

        warnings: list[str] = []
        st = self.llm.status()
        generated: GeneratedReport | None = None
        status = "excerpts_only"
        if self.llm.ai is False or not st.get("available"):
            warnings.append(
                "AI summaries are unavailable: "
                + st.get("detail", "no LLM provider configured")
                + " Showing source excerpts instead."
            )
        elif not ev.items:
            warnings.append("No narrative evidence was found for this work, so no summary can be generated.")
        else:
            try:
                generated, gen_warnings, status = await self._generate(bundle, ev, depth, spoiler_mode, trace)
                warnings.extend(gen_warnings)
            except LLMError as exc:
                warnings.append(f"AI generation failed ({exc.message}). Showing source excerpts instead.")
                trace.append({"step": "generate", "ok": False, "detail": exc.message})
                status = "excerpts_only"
        report = self._assemble(bundle, ev, depth, spoiler_mode, generated, status, warnings, trace)
        self.db.execute(
            "INSERT INTO reports(id, entity_id, entity_ref, depth, spoiler_mode, provider, model, status, report_json, "
            "created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                report.id,
                report.entity_id,
                ref,
                depth,
                spoiler_mode,
                self.llm.name,
                self.llm.model,
                report.status,
                report.model_dump_json(),
                report.generated_at,
            ),
        )
        return report

    # ------------------------------------------------------------------ generation loop
    async def _generate(self, bundle, ev: EvidenceSet, depth, spoiler_mode, trace):
        meta_lines = self._metadata_lines(bundle)
        system = system_prompt(depth, spoiler_mode)
        messages: list[dict[str, Any]] = [
            {
                "role": "user",
                "content": user_prompt(
                    bundle["titles"]["preferred"], bundle["content_label"], meta_lines, evidence_xml(ev.items)
                ),
            }
        ]
        submit = {"name": "submit_report", "description": "Submit the finished report.", "input_schema": tool_schema()}
        use_research = self.llm.supports_tools
        tools = [submit] + (RESEARCH_TOOLS if use_research else [])
        tool_calls = generations = 0
        warnings: list[str] = []
        low_risk = [i.text for i in ev.items if i.spoiler_risk == "low"]
        for _turn in range(MAX_TURNS):
            force = None if (use_research and tool_calls < MAX_TOOL_CALLS) else "submit_report"
            resp = await self.llm.chat(
                system, messages, tools=tools, force_tool=force, max_tokens=2500 if depth == "quick" else 6000
            )
            if not resp.tool_calls:
                trace.append({"step": "generate", "ok": False, "detail": "model answered without a tool call"})
                messages.append(
                    {"role": "assistant", "content": resp.raw_content or [{"type": "text", "text": resp.text or "…"}]}
                )
                messages.append({"role": "user", "content": "Call submit_report with the report now."})
                use_research = False
                continue
            results = []
            final: GeneratedReport | None = None
            errors: list[str] = []
            for call in resp.tool_calls:
                if call.name == "submit_report":
                    generations += 1
                    rep, errors = parse_report(call.input)
                    if rep is not None:
                        cit_errors, cit_warn = check_citations(rep, ev.by_id())
                        errors += cit_errors
                        if spoiler_mode == "safe" and not cit_errors:
                            findings = spoiler_findings(rep, low_risk)
                            if findings:
                                errors.append("spoiler-free mode violation in: " + " | ".join(findings[:4]))
                        if not errors:
                            warnings += cit_warn
                            final = rep
                    trace.append(
                        {
                            "step": "validate",
                            "ok": not errors,
                            "detail": "; ".join(errors)[:400] or "schema, citations and spoiler screen passed",
                        }
                    )
                    results.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": call.id,
                            "is_error": bool(errors),
                            "content": REPAIR_PROMPT.format(errors="\n".join(errors)) if errors else "OK",
                        }
                    )
                elif call.name in ("search_wikipedia", "read_wikipedia_article") and tool_calls < MAX_TOOL_CALLS:
                    tool_calls += 1
                    content = await self._research(call.name, call.input, ev, spoiler_mode, trace)
                    results.append({"type": "tool_result", "tool_use_id": call.id, "content": content})
                else:
                    results.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": call.id,
                            "is_error": True,
                            "content": "Tool budget exhausted or unknown tool. Submit the report now.",
                        }
                    )
            if final is not None:
                trace.append(
                    {
                        "step": "generate",
                        "ok": True,
                        "detail": f"{generations} attempt(s), {tool_calls} research call(s)",
                    }
                )
                return final, warnings, "complete"
            if generations >= MAX_GENERATIONS:
                # Last resort for spoiler violations: drop offending paragraphs instead of failing entirely.
                rep, _ = parse_report(resp.tool_calls[-1].input)
                if rep is not None and spoiler_mode == "safe" and not check_citations(rep, ev.by_id())[0]:
                    cleaned, removed = self._drop_spoilers(rep, low_risk)
                    if cleaned is not None:
                        warnings.append(f"The spoiler screen removed {removed} passage(s) from the AI output.")
                        return cleaned, warnings, "complete"
                trace.append({"step": "generate", "ok": False, "detail": "rejected after repair attempt"})
                warnings.append("The AI output failed validation twice and was rejected. Showing source excerpts.")
                return None, warnings, "rejected"
            messages.append(
                {
                    "role": "assistant",
                    "content": resp.raw_content
                    or [{"type": "tool_use", "id": c.id, "name": c.name, "input": c.input} for c in resp.tool_calls],
                }
            )
            messages.append({"role": "user", "content": results})
        warnings.append("The agent reached its step limit without a valid report.")
        return None, warnings, "rejected"

    @staticmethod
    def _drop_spoilers(rep: GeneratedReport, low_risk: list[str]):
        removed = 0
        sections = []
        for s in rep.sections:
            keep = []
            for p in s.paragraphs:
                probe = GeneratedReport(
                    scope_statement="x", summary="x", sections=[Section(heading="x", paragraphs=[p])]
                )
                if spoiler_findings(probe, low_risk):
                    removed += 1
                else:
                    keep.append(p)
            if keep:
                sections.append(Section(heading=s.heading, paragraphs=keep))
        probe = GeneratedReport(
            scope_statement="x",
            summary=rep.summary,
            sections=[Section(heading="x", paragraphs=[Paragraph(text="x", kind="interpretation")])],
        )
        summary = rep.summary if not spoiler_findings(probe, low_risk) else "Summary withheld by the spoiler screen."
        if not sections:
            return None, removed
        return rep.model_copy(update={"sections": sections, "summary": summary}), removed

    async def _research(self, name: str, args: dict, ev: EvidenceSet, spoiler_mode: str, trace) -> str:
        wiki = self.registry.wikipedia
        try:
            if name == "search_wikipedia":
                q = str(args.get("query", ""))[:200]
                res = await wiki.search(q, limit=5)
                new = [
                    ev.add(
                        provider="wikipedia",
                        kind="search_snippet",
                        title=f"Wikipedia: {h['title']}",
                        url=h["url"],
                        text=h.get("extract") or "(no intro text)",
                        retrieved_at=(res.get("source") or {}).get("retrieved_at", ""),
                        spoiler_risk="low",
                    )
                    for h in res.get("hits", [])
                    if not h.get("is_disambiguation")
                ]
                trace.append({"step": "tool", "tool": "mcp:search_wikipedia", "ok": True, "detail": q})
            else:
                title = str(args.get("title", ""))[:255]
                art = await wiki.article(title=title, max_chars=25000)
                new = []
                for sec in art.get("sections") or []:
                    sname, text = str(sec.get("title", "")), str(sec.get("text", "")).strip()
                    if not text:
                        continue
                    is_spoiler = bool(SPOILER_SECTIONS.match(sname))
                    if is_spoiler and spoiler_mode == "safe":
                        continue
                    if sname != "Introduction" and not is_spoiler and not CONTEXT_SECTIONS.match(sname):
                        continue
                    new.append(
                        ev.add(
                            provider="wikipedia",
                            kind="article_section",
                            title=f"Wikipedia: {art['title']} — {sname}",
                            url=art["url"] + ("" if sname == "Introduction" else "#" + sname.replace(" ", "_")),
                            text=text[:4000],
                            retrieved_at=(art.get("source") or {}).get("retrieved_at", ""),
                            spoiler_risk="high" if is_spoiler else "low",
                            section=sname,
                        )
                    )
                trace.append({"step": "tool", "tool": "mcp:get_wikipedia_article", "ok": True, "detail": title})
        except SourceError as exc:
            trace.append({"step": "tool", "tool": name, "ok": False, "detail": exc.message})
            return f"Tool failed: {exc.message}"
        return evidence_xml(new) if new else "No usable evidence found."

    # ------------------------------------------------------------------ assembly
    @staticmethod
    def _metadata_lines(bundle) -> list[str]:
        f = bundle["fields"]
        lines = [f"Type: {bundle['content_label']}"]
        for key, label in (
            ("status", "Status"),
            ("start_date", "Start"),
            ("end_date", "End"),
            ("episodes", "Episodes"),
            ("chapters", "Chapters"),
            ("volumes", "Volumes"),
        ):
            if f[key]["display"]:
                lines.append(f"{label}: {f[key]['display']}")
        creators = [
            f"{s['name']} ({s['role']})"
            for s in bundle["staff"]
            if any(w in s["role"].lower() for w in CREATOR_ROLE_WORDS)
        ][:4]
        if creators:
            lines.append("Creators: " + ", ".join(creators))
        studios = [o["name"] for o in bundle["organizations"] if o["role"] == "animation_studio"][:3]
        if studios:
            lines.append("Animation studio(s): " + ", ".join(studios))
        return lines

    def _metadata(self, bundle) -> dict[str, Any]:
        f = bundle["fields"]

        def fld(key):
            x = f[key]
            return (
                {
                    "value": x["display"],
                    "provider": x["provider"],
                    "url": x["source_url"],
                    "conflict": x["conflict"],
                    "note": x["note"],
                }
                if x["display"]
                else {"value": None, "note": x["note"] or "Not available"}
            )

        return {
            "content_type": bundle["content_label"],
            "status": fld("status"),
            "start_date": fld("start_date"),
            "end_date": fld("end_date"),
            "episodes": fld("episodes"),
            "chapters": fld("chapters"),
            "volumes": fld("volumes"),
            "creators": [
                {"name": s["name"], "role": s["role"], "provider": s["provider"], "url": s["url"]}
                for s in bundle["staff"]
                if any(w in s["role"].lower() for w in CREATOR_ROLE_WORDS)
            ][:6],
            "studios": [
                {"name": o["name"], "provider": o["provider"], "url": o["url"]}
                for o in bundle["organizations"]
                if o["role"] == "animation_studio"
            ][:4],
            "adaptations": [
                {
                    "title": a["target_title"],
                    "relation": a["relation"],
                    "format": a["target_format"],
                    "year": a["target_year"],
                    "ref": a["target_ref"],
                    "provider": a["provider"],
                }
                for a in bundle["adaptations"]
            ][:12],
        }

    def _assemble(self, bundle, ev: EvidenceSet, depth, spoiler_mode, generated, status, warnings, trace) -> Report:
        spoiler_label = "Spoiler-free: premise and setting only" if spoiler_mode == "safe" else "Contains spoilers"
        title = bundle["titles"]["preferred"]
        if generated is not None:
            sections, summary, themes, gaps = (
                generated.sections,
                generated.summary,
                generated.themes,
                generated.insufficient_evidence,
            )
            scope = generated.scope_statement
            if spoiler_mode == "full" and not scope.lower().startswith("contains spoilers"):
                scope = "Contains spoilers: " + scope
        else:
            sections = self._excerpt_sections(ev, spoiler_mode)
            summary, themes, gaps = None, [], []
            scope = f"Source excerpts for {title} ({bundle['content_label']}). " + (
                "Spoiler-free: premise-level synopses only."
                if spoiler_mode == "safe"
                else "Contains spoilers: includes the Wikipedia plot section where available."
            )
            if not any(i.kind in ("synopsis", "article_intro") for i in ev.items):
                gaps = ["No synopsis or encyclopedia text was available from the connected sources."]
        used = {c for s in sections for p in s.paragraphs for c in p.citations}
        return Report(
            id=f"r_{secrets.token_hex(8)}",
            entity_ref=bundle["ref"],
            entity_id=bundle["entity_id"],
            title=title,
            depth=depth,
            spoiler_mode=spoiler_mode,
            spoiler_label=spoiler_label,
            status=status,
            ai_generated=generated is not None and self.llm.name != "demo",
            provider=self.llm.name,
            model=self.llm.model,
            demo=self.llm.name == "demo",
            scope_statement=scope,
            summary=summary,
            sections=sections,
            themes=themes,
            insufficient_evidence=gaps,
            metadata=self._metadata(bundle),
            evidence=[
                {**i.model_dump(exclude={"text"}), "excerpt": i.text[:400], "cited": i.id in used} for i in ev.items
            ],
            warnings=warnings,
            tool_trace=trace,
            confidence=bundle["confidence"],
            retrieved_at=bundle["last_checked"],
            generated_at=utc_now(),
        )

    @staticmethod
    def _excerpt_sections(ev: EvidenceSet, spoiler_mode: str) -> list[Section]:
        sections = []
        syn = [Paragraph(text=i.text[:1500], citations=[i.id], kind="fact") for i in ev.items if i.kind == "synopsis"]
        if syn:
            sections.append(Section(heading="Source synopses (verbatim excerpts)", paragraphs=syn[:4]))
        intro = [
            Paragraph(text=i.text[:1500], citations=[i.id], kind="fact") for i in ev.items if i.kind == "article_intro"
        ]
        if intro:
            sections.append(Section(heading="Encyclopedia introduction (Wikipedia excerpt)", paragraphs=intro))
        if spoiler_mode == "full":
            plot = [
                Paragraph(text=i.text[:2500], citations=[i.id], kind="fact")
                for i in ev.items
                if i.spoiler_risk == "high"
            ]
            if plot:
                sections.append(Section(heading="Plot (Wikipedia excerpt — contains spoilers)", paragraphs=plot[:2]))
        return sections


def report_to_json(report: Report) -> str:
    return json.dumps(report.model_dump(), ensure_ascii=False)
