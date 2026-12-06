"""
XORAS Systems LLC — Real-Time SerpAPI Integration Module
Provides structured JSON web search across Google, Bing, Baidu, Yandex, Google Scholar, and Google News.
"""

import json
import os
import urllib.parse
import urllib.request
from typing import Dict, Any, List, Optional

class XORASSerpAPIClient:
    def __init__(self, api_key: Optional[str] = None):
        if api_key:
            self.api_key = api_key
        else:
            # Fail-closed: require explicit env configuration
            self.api_key = os.environ.get("XORAS_SERPAPI_KEY") or os.environ.get("SERPAPI_API_KEY")
            if not self.api_key:
                raise ValueError("XORAS_SERPAPI_KEY or SERPAPI_API_KEY is required")

    def search(self, query: str, engine: str = "google", **kwargs) -> Dict[str, Any]:
        """Executes a structured search query via SerpAPI."""
        params = {
            "engine": engine,
            "q": query,
            "api_key": self.api_key
        }
        params.update(kwargs)
        
        encoded_url = f"https://serpapi.com/search.json?{urllib.parse.urlencode(params)}"
        req = urllib.request.urlopen(encoded_url)
        return json.loads(req.read().decode("utf-8"))

    def search_news(self, query: str) -> List[Dict[str, Any]]:
        """Searches live breaking news stories via Google News engine."""
        data = self.search(query, engine="google_news")
        return data.get("news_results", [])

    def search_scholar(self, query: str) -> List[Dict[str, Any]]:
        """Searches scientific whitepapers and academic literature via Google Scholar."""
        data = self.search(query, engine="google_scholar")
        return data.get("organic_results", [])

if __name__ == "__main__":
    client = XORASSerpAPIClient()
    res = client.search("XORAS agent framework 2026")
    print("SerpAPI Test Results Found:", len(res.get("organic_results", [])))
