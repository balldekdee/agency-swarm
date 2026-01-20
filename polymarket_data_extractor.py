"""
Polymarket Data Extractor

Extracts 1 week of price history data from Polymarket markets using their official APIs.

APIs used:
- Gamma API (https://gamma-api.polymarket.com): For market discovery & metadata
- CLOB API (https://clob.polymarket.com): For price history & trading data
- The Graph Subgraph: For on-chain trade, volume, user, liquidity and market data

Documentation:
- https://docs.polymarket.com/developers/subgraph/overview
- https://docs.polymarket.com/developers/CLOB/timeseries
- https://docs.polymarket.com/developers/gamma-markets-api/overview

Usage:
    # Extract by URL
    python polymarket_data_extractor.py

    # Or use in code:
    from polymarket_data_extractor import PolymarketDataExtractor
    extractor = PolymarketDataExtractor()
    data = extractor.extract_one_week_data(market_slug="crypto/15M")

Example Output:
    {
        "extracted_at": "2025-01-20T12:00:00",
        "interval": "1 week",
        "market_info": {
            "question": "Will Bitcoin reach $100k?",
            "outcomes": ["Yes", "No"],
            "outcome_prices": ["0.65", "0.35"],
            "volume": "1500000"
        },
        "price_history": {
            "token_id_123": {
                "history": [
                    {"t": 1737331200, "p": "0.62"},
                    {"t": 1737334800, "p": "0.65"},
                    ...
                ]
            }
        }
    }
"""

import requests
import json
from datetime import datetime, timedelta
from typing import Optional, Dict, List, Any
import time


class PolymarketDataExtractor:
    """Extract data from Polymarket using their official APIs."""

    GAMMA_API_BASE = "https://gamma-api.polymarket.com"
    CLOB_API_BASE = "https://clob.polymarket.com"

    # The Graph Network subgraph endpoints
    # Main subgraph ID: Bx1W4S7kDVxs9gC3s2G6DS8kdNBJNVhMviCtin2DiBp
    SUBGRAPH_BASE = "https://gateway.thegraph.com/api"

    # Goldsky-hosted subgraphs (no API key required)
    GOLDSKY_ENDPOINTS = {
        "orders": "https://api.goldsky.com/api/public/project_cl6mb8i9h0003e201j6li0diw/subgraphs/orderbook-subgraph/prod/gn",
        "positions": "https://api.goldsky.com/api/public/project_cl6mb8i9h0003e201j6li0diw/subgraphs/positions-subgraph/0.0.7/gn",
        "activity": "https://api.goldsky.com/api/public/project_cl6mb8i9h0003e201j6li0diw/subgraphs/activity-subgraph/prod/gn",
    }

    def __init__(self, graph_api_key: Optional[str] = None):
        """
        Initialize the Polymarket data extractor.

        Args:
            graph_api_key: Optional API key for The Graph Network (for higher rate limits)
        """
        self.session = requests.Session()
        self.session.headers.update({
            "Accept": "application/json",
            "User-Agent": "PolymarketDataExtractor/1.0"
        })
        self.graph_api_key = graph_api_key

    def get_market_by_slug(self, slug: str) -> Optional[Dict[str, Any]]:
        """
        Get market information by slug.

        Args:
            slug: Market slug (e.g., "crypto/15M" or just the event slug)

        Returns:
            Market data dictionary or None if not found
        """
        # Try fetching as an event first
        url = f"{self.GAMMA_API_BASE}/events"
        params = {"slug": slug}

        try:
            response = self.session.get(url, params=params, timeout=30)
            response.raise_for_status()
            events = response.json()

            if events and len(events) > 0:
                return events[0]
        except requests.exceptions.RequestException as e:
            print(f"Error fetching event by slug: {e}")

        # Try fetching from markets endpoint
        url = f"{self.GAMMA_API_BASE}/markets"
        params = {"slug_contains": slug}

        try:
            response = self.session.get(url, params=params, timeout=30)
            response.raise_for_status()
            markets = response.json()

            if markets and len(markets) > 0:
                return markets[0]
        except requests.exceptions.RequestException as e:
            print(f"Error fetching market by slug: {e}")

        return None

    def search_markets(self, query: str, limit: int = 10) -> List[Dict[str, Any]]:
        """
        Search for markets by keyword.

        Args:
            query: Search query string
            limit: Maximum number of results

        Returns:
            List of matching markets
        """
        url = f"{self.GAMMA_API_BASE}/markets"
        params = {
            "limit": limit,
            "active": True
        }

        try:
            response = self.session.get(url, params=params, timeout=30)
            response.raise_for_status()
            markets = response.json()

            # Filter by query if provided
            if query:
                query_lower = query.lower()
                markets = [
                    m for m in markets
                    if query_lower in m.get("question", "").lower()
                    or query_lower in m.get("slug", "").lower()
                    or query_lower in str(m.get("description", "")).lower()
                ]

            return markets[:limit]
        except requests.exceptions.RequestException as e:
            print(f"Error searching markets: {e}")
            return []

    def get_market_by_id(self, market_id: str) -> Optional[Dict[str, Any]]:
        """
        Get market information by condition ID.

        Args:
            market_id: The market's condition ID

        Returns:
            Market data dictionary or None if not found
        """
        url = f"{self.GAMMA_API_BASE}/markets/{market_id}"

        try:
            response = self.session.get(url, timeout=30)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            print(f"Error fetching market by ID: {e}")
            return None

    def get_price_history(
        self,
        token_id: str,
        interval: str = "1w",
        fidelity: int = 60,
        start_ts: Optional[int] = None,
        end_ts: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Get price history for a market token.

        Args:
            token_id: The CLOB token ID (outcome token)
            interval: Time interval - "1m", "1w", "1d", "6h", "1h", "max"
            fidelity: Resolution in minutes (default: 60 = hourly)
            start_ts: Start timestamp (Unix UTC) - mutually exclusive with interval
            end_ts: End timestamp (Unix UTC) - mutually exclusive with interval

        Returns:
            Dictionary with price history data
        """
        url = f"{self.CLOB_API_BASE}/prices-history"
        params = {
            "market": token_id,
            "fidelity": fidelity
        }

        if start_ts and end_ts:
            params["startTs"] = start_ts
            params["endTs"] = end_ts
        else:
            params["interval"] = interval

        try:
            response = self.session.get(url, params=params, timeout=30)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            print(f"Error fetching price history: {e}")
            return {"history": []}

    def get_orderbook(self, token_id: str) -> Dict[str, Any]:
        """
        Get current orderbook for a token.

        Args:
            token_id: The CLOB token ID

        Returns:
            Orderbook data with bids and asks
        """
        url = f"{self.CLOB_API_BASE}/book"
        params = {"token_id": token_id}

        try:
            response = self.session.get(url, params=params, timeout=30)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            print(f"Error fetching orderbook: {e}")
            return {}

    def get_market_trades(self, token_id: str, limit: int = 100) -> List[Dict[str, Any]]:
        """
        Get recent trades for a token.

        Args:
            token_id: The CLOB token ID
            limit: Maximum number of trades to fetch

        Returns:
            List of trade records
        """
        url = f"{self.CLOB_API_BASE}/trades"
        params = {
            "token_id": token_id,
            "limit": limit
        }

        try:
            response = self.session.get(url, params=params, timeout=30)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            print(f"Error fetching trades: {e}")
            return []

    def extract_one_week_data(
        self,
        market_slug: str = None,
        condition_id: str = None,
        token_id: str = None,
        fidelity: int = 60
    ) -> Dict[str, Any]:
        """
        Extract 1 week of data for a Polymarket market.

        Args:
            market_slug: Market slug (e.g., "crypto-15m" or search term)
            condition_id: Direct condition ID if known
            token_id: Direct token ID if known
            fidelity: Price history resolution in minutes (default: 60)

        Returns:
            Complete market data including metadata and price history
        """
        result = {
            "extracted_at": datetime.utcnow().isoformat(),
            "interval": "1 week",
            "market_info": None,
            "token_ids": [],
            "price_history": {},
            "current_prices": {},
            "orderbooks": {},
            "recent_trades": {}
        }

        # Step 1: Get market info
        market = None
        if condition_id:
            market = self.get_market_by_id(condition_id)
        elif market_slug:
            market = self.get_market_by_slug(market_slug)
            if not market:
                # Try searching
                markets = self.search_markets(market_slug)
                if markets:
                    market = markets[0]
                    print(f"Found market via search: {market.get('question', 'Unknown')}")

        if not market:
            print("Could not find market. Trying direct token ID if provided...")
            if token_id:
                # Use token ID directly
                result["token_ids"] = [token_id]
            else:
                return result
        else:
            result["market_info"] = {
                "id": market.get("id"),
                "condition_id": market.get("conditionId") or market.get("condition_id"),
                "question": market.get("question"),
                "slug": market.get("slug"),
                "outcomes": market.get("outcomes"),
                "outcome_prices": market.get("outcomePrices"),
                "volume": market.get("volume"),
                "liquidity": market.get("liquidity"),
                "start_date": market.get("startDate"),
                "end_date": market.get("endDate"),
                "active": market.get("active"),
                "closed": market.get("closed")
            }

            # Extract token IDs from market data
            token_ids = []
            if "clobTokenIds" in market:
                token_ids = market["clobTokenIds"]
            elif "clob_token_ids" in market:
                token_ids = market["clob_token_ids"]
            elif "tokens" in market:
                token_ids = [t.get("token_id") for t in market["tokens"] if t.get("token_id")]

            # If market is part of an event, get all markets
            if "markets" in market:
                for m in market["markets"]:
                    if "clobTokenIds" in m:
                        token_ids.extend(m["clobTokenIds"])
                    elif "clob_token_ids" in m:
                        token_ids.extend(m["clob_token_ids"])

            result["token_ids"] = token_ids

        # If we still don't have token IDs but have a token_id parameter
        if not result["token_ids"] and token_id:
            result["token_ids"] = [token_id]

        # Step 2: Get price history for each token
        print(f"\nFetching 1 week price history for {len(result['token_ids'])} token(s)...")

        for idx, tid in enumerate(result["token_ids"]):
            if not tid:
                continue

            print(f"  Token {idx + 1}: {tid[:20]}...")

            # Get price history (1 week)
            history = self.get_price_history(
                token_id=tid,
                interval="1w",
                fidelity=fidelity
            )
            result["price_history"][tid] = history

            # Get current orderbook
            orderbook = self.get_orderbook(tid)
            result["orderbooks"][tid] = orderbook

            # Get recent trades
            trades = self.get_market_trades(tid, limit=50)
            result["recent_trades"][tid] = trades

            # Small delay to avoid rate limiting
            time.sleep(0.5)

        return result

    def format_price_history_table(self, price_history: Dict[str, Any]) -> str:
        """Format price history as a readable table."""
        lines = []

        for token_id, data in price_history.items():
            lines.append(f"\n=== Token: {token_id[:30]}... ===")
            history = data.get("history", [])

            if not history:
                lines.append("  No price history available")
                continue

            lines.append(f"  {'Timestamp':<25} {'Price':>10}")
            lines.append(f"  {'-' * 25} {'-' * 10}")

            for entry in history[-20:]:  # Show last 20 entries
                ts = entry.get("t")
                price = entry.get("p")

                if ts and price:
                    dt = datetime.utcfromtimestamp(ts)
                    lines.append(f"  {dt.strftime('%Y-%m-%d %H:%M:%S'):<25} {float(price):>10.4f}")

            if len(history) > 20:
                lines.append(f"  ... and {len(history) - 20} more entries")

            lines.append(f"\n  Total data points: {len(history)}")

        return "\n".join(lines)

    def query_subgraph(
        self,
        query: str,
        endpoint: str = "activity",
        variables: Optional[Dict] = None
    ) -> Dict[str, Any]:
        """
        Query Polymarket subgraph using GraphQL.

        Args:
            query: GraphQL query string
            endpoint: Which subgraph to query ("orders", "positions", "activity")
            variables: Optional GraphQL variables

        Returns:
            Query result data
        """
        url = self.GOLDSKY_ENDPOINTS.get(endpoint)
        if not url:
            print(f"Unknown endpoint: {endpoint}")
            return {}

        payload = {"query": query}
        if variables:
            payload["variables"] = variables

        try:
            response = self.session.post(
                url,
                json=payload,
                headers={"Content-Type": "application/json"},
                timeout=30
            )
            response.raise_for_status()
            result = response.json()
            return result.get("data", {})
        except requests.exceptions.RequestException as e:
            print(f"Error querying subgraph: {e}")
            return {}

    def get_positions_from_subgraph(
        self,
        condition_id: str,
        first: int = 100
    ) -> List[Dict[str, Any]]:
        """
        Get positions for a market condition from the subgraph.

        Args:
            condition_id: The market condition ID
            first: Number of results to fetch

        Returns:
            List of position data
        """
        query = """
        query GetPositions($condition: String!, $first: Int!) {
            positions(
                first: $first,
                where: { condition: $condition }
            ) {
                id
                condition
                outcomeIndex
                user
                balance
            }
        }
        """
        variables = {"condition": condition_id, "first": first}
        result = self.query_subgraph(query, "positions", variables)
        return result.get("positions", [])

    def get_trades_from_subgraph(
        self,
        market_id: str,
        start_timestamp: Optional[int] = None,
        first: int = 1000
    ) -> List[Dict[str, Any]]:
        """
        Get trades for a market from the subgraph.

        Args:
            market_id: The market/token ID
            start_timestamp: Optional start timestamp to filter from
            first: Number of results to fetch

        Returns:
            List of trade data
        """
        # Calculate 1 week ago if no start timestamp provided
        if start_timestamp is None:
            start_timestamp = int((datetime.utcnow() - timedelta(days=7)).timestamp())

        query = """
        query GetTrades($first: Int!, $timestamp: Int!) {
            trades(
                first: $first,
                orderBy: timestamp,
                orderDirection: desc,
                where: { timestamp_gte: $timestamp }
            ) {
                id
                timestamp
                price
                size
                side
                maker
                taker
            }
        }
        """
        variables = {"first": first, "timestamp": start_timestamp}
        result = self.query_subgraph(query, "activity", variables)
        return result.get("trades", [])


def extract_crypto_15m_data():
    """
    Extract 1 week of data from Polymarket crypto/15M market.

    This function specifically targets the crypto 15M market and extracts
    price history, orderbook data, and recent trades.
    """
    extractor = PolymarketDataExtractor()

    print("=" * 60)
    print("Polymarket Data Extractor")
    print("Target: crypto/15M market")
    print("Interval: 1 week")
    print("=" * 60)

    # First, let's search for crypto-related markets
    print("\n1. Searching for crypto markets...")

    # Try different search terms to find the market
    search_terms = ["crypto", "15M", "bitcoin", "btc", "cryptocurrency"]

    all_markets = []
    for term in search_terms:
        markets = extractor.search_markets(term, limit=20)
        all_markets.extend(markets)
        print(f"   Found {len(markets)} markets for '{term}'")

    # Remove duplicates by ID
    seen_ids = set()
    unique_markets = []
    for m in all_markets:
        mid = m.get("id") or m.get("conditionId")
        if mid and mid not in seen_ids:
            seen_ids.add(mid)
            unique_markets.append(m)

    print(f"\n   Total unique markets found: {len(unique_markets)}")

    # Show available markets
    if unique_markets:
        print("\n2. Available markets:")
        for i, m in enumerate(unique_markets[:10]):
            question = m.get("question", "N/A")[:60]
            slug = m.get("slug", "N/A")
            print(f"   [{i+1}] {question}...")
            print(f"       Slug: {slug}")

    # Try to extract data for the first matching market
    if unique_markets:
        market = unique_markets[0]
        print(f"\n3. Extracting data for: {market.get('question', 'Unknown')}")

        data = extractor.extract_one_week_data(
            condition_id=market.get("conditionId") or market.get("condition_id") or market.get("id"),
            fidelity=60  # Hourly data points
        )

        # Display results
        print("\n" + "=" * 60)
        print("EXTRACTION RESULTS")
        print("=" * 60)

        if data["market_info"]:
            info = data["market_info"]
            print(f"\nMarket: {info.get('question', 'N/A')}")
            print(f"Slug: {info.get('slug', 'N/A')}")
            print(f"Condition ID: {info.get('condition_id', 'N/A')}")
            print(f"Outcomes: {info.get('outcomes', [])}")
            print(f"Current Prices: {info.get('outcome_prices', [])}")
            print(f"Volume: {info.get('volume', 'N/A')}")
            print(f"Active: {info.get('active', 'N/A')}")

        print(f"\nToken IDs: {len(data['token_ids'])}")

        if data["price_history"]:
            print("\n--- Price History (1 Week) ---")
            print(extractor.format_price_history_table(data["price_history"]))

        # Save to JSON file
        output_file = "polymarket_crypto_data.json"
        with open(output_file, "w") as f:
            json.dump(data, f, indent=2, default=str)
        print(f"\n✓ Full data saved to: {output_file}")

        return data
    else:
        print("\nNo markets found. Please check the market slug or try different search terms.")
        return None


def extract_by_url(url: str, fidelity: int = 60) -> Dict[str, Any]:
    """
    Extract 1 week of data from a Polymarket URL.

    Args:
        url: Polymarket market URL (e.g., "https://polymarket.com/crypto/15M")
        fidelity: Price history resolution in minutes

    Returns:
        Extracted market data
    """
    extractor = PolymarketDataExtractor()

    # Parse the URL to get the slug
    # URL format: https://polymarket.com/event/slug or https://polymarket.com/market/slug
    slug = url.replace("https://polymarket.com/", "").replace("http://polymarket.com/", "")
    slug = slug.strip("/")

    print(f"Extracting data for slug: {slug}")
    print(f"Fidelity: {fidelity} minutes")
    print("-" * 50)

    # Extract data
    data = extractor.extract_one_week_data(
        market_slug=slug,
        fidelity=fidelity
    )

    return data


if __name__ == "__main__":
    # Example 1: Extract crypto/15M market data
    print("\n" + "=" * 70)
    print("EXAMPLE: Extracting Polymarket crypto/15M Data")
    print("=" * 70 + "\n")

    # Method 1: Extract by URL
    url = "https://polymarket.com/crypto/15M"
    data = extract_by_url(url, fidelity=60)

    if data and data.get("price_history"):
        extractor = PolymarketDataExtractor()
        print("\n--- Price History Summary ---")
        print(extractor.format_price_history_table(data["price_history"]))

    # Method 2: Direct extraction (alternative)
    # data = extract_crypto_15m_data()

    print("\n" + "=" * 70)
    print("Extraction complete!")
    print("=" * 70)
