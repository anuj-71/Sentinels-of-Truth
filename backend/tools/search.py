from __future__ import annotations

import logging
import os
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

    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None) -> None:
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        self.model = model or os.environ.get("GEMINI_MODEL", "gemini-3.1-flash-lite")
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY is missing. Please set GEMINI_API_KEY in .env.")

    def search(self, query: str, max_results: int = 5) -> list[SearchResult]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        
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
                response = client.post(url, json=payload, headers={"x-goog-api-key": self.api_key})
                if response.status_code != 200:
                    raise RuntimeError(f"Gemini search failed ({response.status_code})")

                data = response.json()
                results: list[SearchResult] = []
                
                candidates = data.get("candidates", [])
                if candidates:
                    metadata = candidates[0].get("groundingMetadata", {})
                    chunks = metadata.get("groundingChunks", [])
                    for support in metadata.get("groundingSupports", []):
                        text = support.get("segment", {}).get("text", "").strip()
                        for index in support.get("groundingChunkIndices", []):
                            if text and isinstance(index, int) and 0 <= index < len(chunks):
                                web = chunks[index].get("web", {})
                                uri = web.get("uri", "")
                                if uri.startswith(("https://", "http://")):
                                    results.append(make_search_result(source=uri, title=web.get("title") or uri, content=text))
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
    """Try the configured providers for real evidence."""

    def search(self, query: str, max_results: int = 5) -> list[SearchResult]:
        providers = (
            ("EXA_API_KEY", ExaSearchTool),
            ("TAVILY_API_KEY", TavilySearchTool),
            ("GEMINI_API_KEY", GeminiSearchTool),
        )
        completed = False
        for key, provider in providers:
            if not os.environ.get(key):
                continue
            try:
                results = provider().search(query, max_results)
                completed = True
                if results:
                    return results
            except Exception:
                logger.warning("%s evidence search failed", provider.__name__)
        if not completed:
            raise RuntimeError("No evidence provider could complete the search.")
        return []


def get_default_search_tool() -> SearchTool:
    """Returns the smart fallback search tool based on the new rules."""
    return SmartFallbackSearchTool()
