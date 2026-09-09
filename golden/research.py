from __future__ import annotations

import hashlib
import html
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any

from .core import GoldenError, atomic_json, now


def make_plan(state: dict) -> dict:
    title = state["project"]["title"]
    missing = []
    for option_id, option in state["options"].items():
        for criterion_id in state["criteria"]:
            if option.get("values", {}).get(criterion_id) is None:
                missing.append({"option": option_id, "criterion": criterion_id})
    return {
        "schema_version": 1,
        "id": f"plan_{len(state['research_plans']) + 1:03d}",
        "created_at": now(),
        "decision": title,
        "queries": [
            f"{title} professional reviews",
            f"{title} owner experiences reddit",
            f"{title} manufacturer specifications",
        ],
        "questions": missing,
        "source_mix": ["manufacturer", "professional_review", "owner_review", "forum"],
        "urls": [],
        "limits": {"max_urls": 30, "timeout_seconds": 20},
    }


def _plain_text(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", raw)
    raw = re.sub(r"(?s)<[^>]+>", " ", raw)
    return re.sub(r"\s+", " ", html.unescape(raw)).strip()


def collect(project, plan: dict) -> dict:
    urls = plan.get("urls", [])
    limit = int(plan.get("limits", {}).get("max_urls", 30))
    timeout = int(plan.get("limits", {}).get("timeout_seconds", 20))
    if not urls:
        raise GoldenError(
            "no_urls", "The research plan contains no URLs.", "Add reviewed URLs to the plan first."
        )
    results = []
    for url in urls[:limit]:
        item: dict[str, Any] = {"url": url, "retrieved_at": now()}
        try:
            request = urllib.request.Request(
                url, headers={"User-Agent": "Golden/0.1 research collector"}
            )
            with urllib.request.urlopen(request, timeout=timeout) as response:
                content = response.read(3_000_000)
                mime = response.headers.get_content_type()
                text = content.decode(
                    response.headers.get_content_charset() or "utf-8", errors="replace"
                )
                sha = hashlib.sha256(content).hexdigest()
                path = project.hidden / "research" / "documents" / f"{sha}.txt"
                path.write_text(
                    _plain_text(text) if mime in {"text/html", "text/plain"} else "",
                    encoding="utf-8",
                )
                item.update(
                    {
                        "status": "retrieved",
                        "final_url": response.url,
                        "content_type": mime,
                        "sha256": sha,
                        "path": str(path.relative_to(project.root)),
                    }
                )
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            item.update({"status": "unavailable", "error": str(exc)})
        results.append(item)
    manifest = {
        "schema_version": 1,
        "plan_id": plan["id"],
        "collected_at": now(),
        "results": results,
    }
    atomic_json(project.hidden / "research" / f"{plan['id']}_collection.json", manifest)
    return manifest


def discover(plan: dict, adapter: str = "bing-rss") -> dict:
    """Resolve plan queries to a reviewed URL list using an explicit network adapter."""
    if adapter not in {"bing-rss", "duckduckgo"}:
        raise GoldenError("unknown_adapter", f"Unknown discovery adapter: {adapter}")
    found: list[str] = []
    timeout = int(plan.get("limits", {}).get("timeout_seconds", 20))
    limit = int(plan.get("limits", {}).get("max_urls", 30))
    for query in plan.get("queries", []):
        endpoint = (
            "https://www.bing.com/search?" + urllib.parse.urlencode({"format": "rss", "q": query})
            if adapter == "bing-rss"
            else "https://html.duckduckgo.com/html/?" + urllib.parse.urlencode({"q": query})
        )
        request = urllib.request.Request(
            endpoint, headers={"User-Agent": "Golden/0.1 research discovery"}
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                body = response.read(2_000_000).decode("utf-8", errors="replace")
        except (urllib.error.URLError, TimeoutError) as exc:
            raise GoldenError("discovery_failed", f"Search failed for {query}: {exc}") from exc
        if adapter == "bing-rss":
            try:
                candidates = [
                    item.findtext("link", "")
                    for item in ET.fromstring(body).findall("./channel/item")
                ]
            except ET.ParseError as exc:
                raise GoldenError("invalid_search_response", "Bing returned invalid RSS.") from exc
        else:
            if "challenge-form" in body:
                raise GoldenError(
                    "search_challenge",
                    "DuckDuckGo requested a human verification challenge.",
                    "Use --adapter bing-rss or supply reviewed URLs to research collect.",
                )
            candidates = [
                html.unescape(match.group(1))
                for match in re.finditer(r'class="result__a"[^>]+href="([^"]+)"', body)
            ]
        for target in candidates:
            parsed = urllib.parse.urlparse(target)
            if adapter == "duckduckgo" and parsed.netloc.endswith("duckduckgo.com"):
                target = urllib.parse.parse_qs(parsed.query).get("uddg", [target])[0]
            if target.startswith(("http://", "https://")) and target not in found:
                found.append(target)
                if len(found) >= limit:
                    break
        if len(found) >= limit:
            break
    result = dict(plan)
    result["urls"] = found
    result["discovery"] = {"adapter": adapter, "discovered_at": now(), "count": len(found)}
    return result


def validate_bundle(bundle: dict) -> None:
    if bundle.get("schema_version") != 1 or not isinstance(bundle.get("bundle_id"), str):
        raise GoldenError(
            "invalid_evidence_bundle", "Evidence bundle needs schema_version 1 and bundle_id."
        )
    for source in bundle.get("sources", []):
        if not source.get("id") or not source.get("url"):
            raise GoldenError("invalid_evidence_bundle", "Every source needs id and url.")
    for claim in bundle.get("claims", []):
        required = {"id", "option", "criterion", "value", "source_ids", "excerpt"}
        if missing := sorted(required - claim.keys()):
            raise GoldenError(
                "invalid_evidence_bundle",
                "Claim is incomplete.",
                context={"claim": claim.get("id"), "missing": missing},
            )
