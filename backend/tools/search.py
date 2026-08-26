from __future__ import annotations

import json
import logging
import os
import re
from abc import ABC, abstractmethod
from typing import Optional
import httpx
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)


class SearchResult(dict):
    """A single normalised result returned by any SearchTool."""


def make_search_result(
    source: str,
    title: str,
    content: str,
    score: float = 0.0,
) -> SearchResult:
    return SearchResult(source=source, title=title, content=content, score=score)


class SearchTool(ABC):
    @abstractmethod
    def search(self, query: str, max_results: int = 5) -> list[SearchResult]:
        pass


class StubSearchTool(SearchTool):
    def search(self, query: str, max_results: int = 5) -> list[SearchResult]:
        results = [
            make_search_result(
                source="https://stub-source-1.example.com/article",
                title=f"[STUB] Evidence related to: {query[:60]}",
                content=f"Stub result for '{query}'. Replace with a real provider.",
            ),
            make_search_result(
                source="https://stub-source-2.example.com/report",
                title=f"[STUB] Secondary reference for: {query[:60]}",
                content=f"Secondary stub result for '{query}'.",
            ),
        ]
        return results[:max_results]


class GeminiSearchTool(SearchTool):
    """Google Gemini Native Grounding Search Tool.
    Uses Google's official search grounding with only the GEMINI_API_KEY.
    Requires no Tavily or Exa accounts.
    """

    def __init__(self, api_key: Optional[str] = None, model: str = "gemini-2.5-flash-lite") -> None:
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        self.model = model or os.environ.get("GEMINI_MODEL", "gemini-2.5-flash-lite")
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY is missing. Please set GEMINI_API_KEY in .env.")

    def search(self, query: str, max_results: int = 5) -> list[SearchResult]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent?key={self.api_key}"
        
        # Enable Google Search Grounding tool in Gemini REST payload
        payload = {
            "contents": [{
                "parts": [{
                    "text": (
                        f"Search the web and provide 3-5 authoritative factual evidence summaries about: '{query}'. "
                        "Return a JSON array of objects strictly in this format: "
                        '[{"title": "...", "source": "https://...", "content": "..."}]'
                    )
                }]
            }],
            "tools": [{"google_search": {}}],
            "generationConfig": {
                "temperature": 0.1,
                "maxOutputTokens": 2048,
            }
        }

        try:
            with httpx.Client(timeout=8.0) as client:
                response = client.post(url, json=payload)
                if response.status_code != 200:
                    raise RuntimeError(f"Gemini search failed ({response.status_code}): {response.text}")

                data = response.json()
                results: list[SearchResult] = []
                
                # 1. Extract grounding metadata sources if returned by Google
                candidates = data.get("candidates", [])
                if candidates:
                    candidate = candidates[0]
                    grounding_metadata = candidate.get("groundingMetadata", {})
                    grounding_chunks = grounding_metadata.get("groundingChunks", [])
                    for chunk in grounding_chunks:
                        web = chunk.get("web", {})
                        if web:
                            results.append(
                                make_search_result(
                                    source=web.get("uri", "https://google.com"),
                                    title=web.get("title", "Google Search Reference"),
                                    content=web.get("snippet", query),
                                    score=0.9,
                                )
                            )

                    # 2. Extract text synthesis
                    text_parts = candidate.get("content", {}).get("parts", [])
                    raw_text = "".join(p.get("text", "") for p in text_parts).strip()
                    
                    # If JSON array was returned in text
                    if "[" in raw_text and "]" in raw_text:
                        json_match = re.search(r"\[.*\]", raw_text, re.DOTALL)
                        if json_match:
                            try:
                                items = json.loads(json_match.group(0))
                                for item in items:
                                    results.append(
                                        make_search_result(
                                            source=item.get("source", "https://news.google.com"),
                                            title=item.get("title", "Web Evidence"),
                                            content=item.get("content", ""),
                                            score=0.95,
                                        )
                                    )
                            except Exception:
                                pass

                    if not results and raw_text:
                        results.append(
                            make_search_result(
                                source="https://google.com/search",
                                title=f"Google Grounded Evidence: {query[:50]}",
                                content=raw_text[:800],
                                score=0.85,
                            )
                        )

                return results[:max_results] if results else []
        except Exception as e:
            raise RuntimeError(f"GeminiSearchTool exception: {e}")


class ExaSearchTool(SearchTool):
    """Exa Neural Search Tool implementation."""

    def __init__(self, api_key: Optional[str] = None) -> None:
        self.api_key = api_key or os.environ.get("EXA_API_KEY")
        if not self.api_key:
            raise ValueError("Exa API token is missing. Please set EXA_API_KEY in .env.")

        try:
            from exa_py import Exa
            self.client = Exa(api_key=self.api_key)
        except ImportError:
            raise ImportError("The 'exa-py' package is required for ExaSearchTool.")

    def search(self, query: str, max_results: int = 5) -> list[SearchResult]:
        try:
            response = self.client.search_and_contents(
                query=query,
                num_results=max_results,
                text=True,
                highlights=True,
            )
            results = []
            for r in getattr(response, "results", []):
                highlights = getattr(r, "highlights", None) or []
                snippet = " ".join(highlights) if highlights else (getattr(r, "text", "") or "")[:1000]
                score = getattr(r, "score", 0.0) or 0.0
                results.append(
                    make_search_result(
                        source=getattr(r, "url", "Unknown") or "Unknown",
                        title=getattr(r, "title", "No title") or "No title",
                        content=snippet,
                        score=float(score),
                    )
                )
            return results
        except Exception as e:
            raise RuntimeError(f"Exa search failed: {e}")


class TavilySearchTool(SearchTool):
    """Tavily Search Tool implementation."""

    def __init__(self, api_key: Optional[str] = None) -> None:
        self.api_key = api_key or os.environ.get("TAVILY_API_KEY")
        if not self.api_key:
            raise ValueError("Tavily token is missing. Please set TAVILY_API_KEY in .env.")

        try:
            from tavily import TavilyClient
            self.client = TavilyClient(api_key=self.api_key)
        except ImportError:
            raise ImportError("The 'tavily-python' package is required for TavilySearchTool.")

    def search(self, query: str, max_results: int = 5) -> list[SearchResult]:
        try:
            response = self.client.search(
                query=query,
                max_results=max_results,
                search_depth="advanced",
            )
            results = []
            for r in response.get("results", []):
                results.append(
                    make_search_result(
                        source=r.get("url", "Unknown"),
                        title=r.get("title", "No title"),
                        content=r.get("content", ""),
                        score=r.get("score", 0.0),
                    )
                )
            return results
        except Exception as e:
            raise RuntimeError(f"Tavily search failed: {e}")


class SmartFallbackSearchTool(SearchTool):
    """Orchestrates a smart fallback chain: Exa -> Tavily -> Gemini -> Stub"""
    
    def search(self, query: str, max_results: int = 5) -> list[SearchResult]:
        # 1. Exa (Primary)
        if os.environ.get("EXA_API_KEY"):
            try:
                logger.info("Attempting search with Exa...")
                return ExaSearchTool().search(query, max_results)
            except Exception as e:
                logger.warning(f"Exa search failed: {e}. Falling back to Tavily.")
        
        # 2. Tavily (Secondary)
        if os.environ.get("TAVILY_API_KEY"):
            try:
                logger.info("Attempting search with Tavily...")
                return TavilySearchTool().search(query, max_results)
            except Exception as e:
                logger.warning(f"Tavily search failed: {e}. Falling back to Gemini.")
                
        # 3. Gemini Native Grounding (Tertiary)
        if os.environ.get("GEMINI_API_KEY"):
            try:
                logger.info("Attempting search with Gemini Native Grounding...")
                results = GeminiSearchTool().search(query, max_results)
                if results:
                    return results
                logger.warning("Gemini returned empty results. Falling back to Stub.")
            except Exception as e:
                logger.warning(f"Gemini search failed: {e}. Falling back to Stub.")
                
        # 4. Stub (Last Resort)
        logger.warning("All search providers exhausted or unavailable. Using Stub.")
        return StubSearchTool().search(query, max_results)


def get_default_search_tool() -> SearchTool:
    """Returns the smart fallback search tool based on the new rules."""
    return SmartFallbackSearchTool()
