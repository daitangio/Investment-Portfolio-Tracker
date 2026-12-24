"""
Market Data Service.

Fetches real-time and historical prices from multiple providers with
Redis caching and automatic fallback chain.
"""
from __future__ import annotations

import asyncio
import logging
import re
from datetime import datetime, timezone, timedelta, date
from decimal import Decimal
from typing import Optional
from zoneinfo import ZoneInfo

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from config import get_settings
from shared.cache import cache_get, cache_set

logger = logging.getLogger(__name__)
settings = get_settings()


def _configured_key(secret) -> str:
    """API key, or "" while it still has its .env.example value."""
    key = secret.get_secret_value()
    return "" if key.startswith("your-") else key


class MarketDataService:
    """
    Multi-provider market data service with caching.

    Price priority chain:
      Equities: Polygon → Yahoo Finance → Alpha Vantage
      Italian shares (ISIN): Borsa Italiana share page → Polygon → Yahoo → stored Price row
      Crypto:   CoinGecko → CoinMarketCap
      Bonds (ISIN): Borsa Italiana MOT → Yahoo → stored Price row
    """

    CRYPTO_SYMBOLS = {
        "BTC", "ETH", "SOL", "USDT", "USDC", "BNB", "XRP", "ADA", "MATIC", "LINK",
        "DOT", "AVAX", "EIGEN", "BABY", "DOGE", "UNI", "AAVE", "ATOM", "LTC",
    }

    _YAHOO_INTERVALS = {
        "15": "15m",
        "60": "60m",
        "240": "60m",  # fetched hourly, resampled to 4h locally
        "D": "1d",
        "W": "1wk",
    }

    # ISIN pattern: 2-letter country prefix + 9 alphanumerics + check digit
    _ISIN_RE = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}\d$")

    # Borsa Italiana MOT path segments to try for Italian government bonds
    _BOND_SEGMENTS = ("btp", "bot", "cct", "ctz", "btp-italia", "btp-valore", "btp-green", "btp-futura")
    # Retail BTPs issued from Feb 2025 carry two ISINs: the placement ISIN held
    # in custody (what bank statements and the Intesa import show) and the
    # definitive market ISIN quoted on MOT, announced by MEF at placement close.
    # Only the market ISIN has a MOT scheda page, so quotes route through it.
    #
    # GG FIXME: la tabella statica è perdente, cercare sul sole24ore una soluzione migliore
    #
    _BOND_ISIN_ALIASES = {
        "IT0005713539": "IT0005713547",  # BTP Italia Sì 23GN31 1,60CUM
        "IT0005634792": "IT0005634800",  # BTP Più 25FB33 SU PUT
        "IT0005696320": "IT0005696338",  # BTP Valore 10MZ32 SU CUM


        # Elenco aggiuntivo, ottenuto a mano da interfaccia della chat
        "IT0005517187":"IT0005517195",
        "IT0005388175":"IT0005388167",
        "IT0005496994":"IT0005497000",
        "IT0005583478":"IT0005583486",
        "IT0005442089": "IT0005442097",  # live MOT scheda quote 76.47
        "IT0005425753": "IT0005425761",  # live MOT scheda quote 95.14

        # Extra BTP CUM from WeBank C/C

        "IT0005648248":"IT0005648255",
        "IT0005532715":"IT0005532723",
        "IT0005565392":"IT0005565400",
        "IT0005547390":"IT0005547408",
        "IT0005672016":"IT0005672024",

    }
    _BORSA_BASE = "https://www.borsaitaliana.it"
    _BTPFACILE_BASE = "https://btpfacile.it"
    _UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"}

    _owns_http = True
    # Remembered for the life of the process, shared by all instances
    _bond_segment_cache: dict[str, str] = {}  # ISIN -> working MOT segment

    _PRICE_CONCURRENCY = 6
    _BORSA_CONCURRENCY = 2  # Borsa Italiana answers 429 to fast requests
    _borsa_limit: Optional[asyncio.Semaphore] = None

    def __init__(self, http: Optional[httpx.AsyncClient] = None):
        """A client passed in stays open after close(); without one, the service has its own."""
        self._owns_http = http is None
        self._http = http or httpx.AsyncClient(timeout=15.0, limits=httpx.Limits(max_connections=100))
        self._asx_symbols: set[str] = set()  # Track symbols that need .AX suffix

    @classmethod
    def _is_isin(cls, symbol: str) -> bool:
        return bool(symbol) and bool(cls._ISIN_RE.match(symbol))

    @classmethod
    def is_italian_share(cls, symbol: Optional[str], currency: Optional[str], asset_class: Optional[str]) -> bool:
        """EUR shares keyed by an Italian ISIN, priced on Borsa Italiana per share."""
        sym = (symbol or "").upper()
        return (
            asset_class == "EQUITY" and (currency or "").upper() == "EUR"
            and sym.startswith("IT") and cls._is_isin(sym)
        )

    @classmethod
    def _market_isin(cls, isin: Optional[str]) -> Optional[str]:
        """Definitive market ISIN for a bond: dual-ISIN retail BTPs are placed
        under a "special" custody ISIN but quoted on MOT under the "regular"
        one (see _BOND_ISIN_ALIASES). Unmapped ISINs pass through unchanged."""
        upper = (isin or "").upper()
        return cls._BOND_ISIN_ALIASES.get(upper, upper) or None

    @classmethod
    def borsa_type_segments(cls, name: Optional[str]) -> list[str]:
        """MOT path segments to try, the one suggested by the instrument name first."""
        if not name:
            return list(cls._BOND_SEGMENTS)
        desc = name.upper()
        for prefix, segment in (
            ("BTP ITALIA", "btp-italia"), ("BTP VALORE", "btp-valore"),
            ("BTP GREEN", "btp-green"), ("BTP FUTURA", "btp-futura"),
            ("BTP", "btp"), ("BOT", "bot"), ("CCT", "cct"), ("CTZ", "ctz"),
        ):
            if desc.startswith(prefix):
                return [segment, *(s for s in cls._BOND_SEGMENTS if s != segment)]
        return list(cls._BOND_SEGMENTS)

    async def get_price(self, symbol: str, currency: str = "USD", asset_class: Optional[str] = None) -> Optional[float]:
        """Get current price for a single symbol."""
        # For AUD assets, use .AX cache key to differentiate from US version
        cache_suffix = ":AX" if currency.upper() == "AUD" else ""
        cache_key = f"market:price:{symbol}{cache_suffix}:spot"
        cached = await cache_get(cache_key)
        if cached is not None:
            return cached

        price = None
        if self._is_crypto(symbol):
            price = await self._get_crypto_price(symbol)
        elif asset_class == "BOND" or (asset_class is None and self._is_isin(symbol)):
            # Italian government bonds etc. are priced by ISIN: Borsa Italiana MOT,
            # btpfacile.it fallback, then Yahoo/Polygon (chain inside _get_equity_price)
            price = await self._get_equity_price(symbol, currency, asset_class=asset_class)
        else:
            price = await self._get_equity_price(symbol, currency, asset_class=asset_class)

        if price is not None:
            await cache_set(cache_key, price, ttl=60)  # 60s TTL for spot prices

        return price

    async def get_batch_prices(
        self,
        symbols: list[str],
        symbol_currencies: Optional[dict[str, str]] = None,
        symbol_meta: Optional[dict[str, dict]] = None,
    ) -> dict[str, float]:
        """
        Get current prices for multiple symbols efficiently.
        symbol_currencies: optional dict of {symbol: currency} to resolve exchange.
        symbol_meta: optional dict of {symbol: {"asset_class":..., "ticker":..., "name":...}}.
        """
        if not symbols:
            return {}

        ccys = symbol_currencies or {}
        meta = symbol_meta or {}

        # Check cache first
        result: dict[str, float] = {}
        uncached: list[str] = []

        for sym in symbols:
            ccy = ccys.get(sym, "USD").upper()
            cache_suffix = ":AX" if ccy == "AUD" else ""
            cached = await cache_get(f"market:price:{sym}{cache_suffix}:spot")
            if cached is not None:
                result[sym] = cached
            else:
                uncached.append(sym)

        if not uncached:
            return result

        # Separate equity vs crypto
        crypto_syms = [s for s in uncached if self._is_crypto(s)]
        equity_syms = [s for s in uncached if not self._is_crypto(s)]

        if crypto_syms:
            crypto_prices = await self._get_batch_crypto_prices(crypto_syms)
            result.update(crypto_prices)
            for sym, price in crypto_prices.items():
                await cache_set(f"market:price:{sym}:spot", price, ttl=60)

        if equity_syms:
            equity_prices = await self._get_batch_equity_prices(equity_syms, ccys, meta)
            result.update(equity_prices)
            for sym, price in equity_prices.items():
                ccy = ccys.get(sym, "USD").upper()
                cache_suffix = ":AX" if ccy == "AUD" else ""
                await cache_set(f"market:price:{sym}{cache_suffix}:spot", price, ttl=60)

        return result

    async def get_historical_prices(
        self,
        symbol: str,
        start_date: datetime,
        end_date: datetime,
        currency: str = "USD",
        asset_class: Optional[str] = None,
        ticker: Optional[str] = None,
    ) -> list[dict]:
        """
        Get daily OHLCV prices for a symbol over a date range.
        Returns list of {date, open, high, low, close, volume}.
        `ticker` is the asset's resolved provider alias (e.g. Yahoo ticker for an ETF ISIN).
        """
        cache_suffix = ":AX" if currency.upper() == "AUD" else ""
        cache_key = f"market:history:{symbol}{cache_suffix}:{start_date.date()}:{end_date.date()}:{asset_class or ''}"
        cached = await cache_get(cache_key)
        if cached is not None:
            return cached

        if self._is_crypto(symbol):
            prices = await self._get_crypto_history(symbol, start_date, end_date)
        else:
            prices = await self._get_equity_history(symbol, start_date, end_date, currency, asset_class=asset_class, ticker=ticker)

        if prices:
            # Cache historical data for longer
            await cache_set(cache_key, prices, ttl=3600 * 6)

        return prices

    async def get_chart_ohlcv(
        self,
        symbol: str,
        interval: str,
        start_date: datetime,
        end_date: datetime,
        asset_class: Optional[str] = None,
        currency: str = "USD",
        exchange: Optional[str] = None,
        ticker: Optional[str] = None,
    ) -> list[dict]:
        """
        Get OHLCV candles for chart/signal analysis.

        interval accepts TradingView-style values used by the frontend:
        "15", "60", "240", "D", "W".
        `ticker` is the asset's resolved provider alias (e.g. Yahoo ticker for an ETF ISIN).
        """
        interval = interval.upper()
        if interval not in self._YAHOO_INTERVALS:
            raise ValueError(f"Unsupported interval: {interval}")

        cache_suffix = f":{exchange or currency or ''}:{asset_class or ''}"
        cache_key = (
            f"market:chart:{symbol}:{interval}{cache_suffix}:"
            f"{int(start_date.timestamp())}:{int(end_date.timestamp())}"
        )
        cached = await cache_get(cache_key)
        if cached is not None:
            return cached

        rows = await self._yahoo_chart_history(
            symbol=ticker or symbol,
            interval=interval,
            start=start_date,
            end=end_date,
            asset_class=asset_class,
            currency=currency,
            exchange=exchange,
        )

        if rows:
            await cache_set(cache_key, rows, ttl=300 if interval in {"15", "60", "240"} else 3600)
        return rows

    async def get_price_at_date(self, symbol: str, date: datetime, ticker: Optional[str] = None) -> Optional[float]:
        """Get the closing price for a symbol on a specific date."""
        cache_key = f"market:price:{symbol}:{date.date()}:close"
        cached = await cache_get(cache_key)
        if cached is not None:
            return cached

        prices = await self.get_historical_prices(symbol, date, date + timedelta(days=1), ticker=ticker)
        if prices:
            price = prices[-1]["close"]
            await cache_set(cache_key, price, ttl=86400)  # Cache historical prices 24h
            return price
        return None

    # ─── Equity Providers ────────────────────────────────────────────────

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=4))
    async def _get_equity_price(
        self, symbol: str, currency: str = "USD", asset_class: Optional[str] = None,
        ticker: Optional[str] = None, name: Optional[str] = None,
    ) -> Optional[float]:
        """Polygon → Yahoo Finance fallback. Currency hint for exchange resolution."""
        if self.is_italian_share(symbol, currency, asset_class):
            price = await self._borsa_share_spot(symbol)
            if price is not None:
                return price
        # ETF/ETC ISINs: Borsa Italiana ETFPlus scheda page (ISIN-keyed, EUR per share)
        if asset_class in ("ETF", "ETC", None) and self._is_isin(symbol):
            price = await self._borsa_etf_spot(symbol)
            if price is not None:
                return price
        # Bonds and other ISIN-keyed instruments: Borsa Italiana MOT first,
        # btpfacile.it as fallback (e.g. on Borsa 429/errors), then Yahoo/Polygon
        if asset_class == "BOND" or (asset_class is None and self._is_isin(symbol)):
            price = await self._borsa_italiana_spot(symbol, self.borsa_type_segments(name))
            if price is None:
                price = await self._btpfacile_spot(symbol)
                if price is not None:
                    logger.info(f"btpfacile.it fallback price for {symbol}: {price}")
            if price is not None:
                return price

        lookup = ticker or symbol  # resolved alias (e.g. Yahoo ticker for an ETF ISIN)
        # Skip Polygon for AUD assets (it doesn't support ASX)
        if currency.upper() != "AUD":
            try:
                p = await self._polygon_spot(lookup)
                if p is not None:
                    return self._normalize_bond_price(p, asset_class, symbol)
            except Exception as e:
                logger.warning(f"Polygon failed for {lookup}: {e}")

        try:
            p = await self._yahoo_spot(lookup, currency)
            return self._normalize_bond_price(p, asset_class, symbol)
        except Exception as e:
            logger.warning(f"Yahoo failed for {lookup}: {e}")

        return None

    async def _get_batch_equity_prices(
        self,
        symbols: list[str],
        symbol_currencies: Optional[dict[str, str]] = None,
        symbol_meta: Optional[dict[str, dict]] = None,
    ) -> dict[str, float]:
        """Fetch multiple equity prices concurrently; one failure leaves the others alone."""
        ccys = symbol_currencies or {}
        meta = symbol_meta or {}
        limit = asyncio.Semaphore(self._PRICE_CONCURRENCY)

        async def fetch(sym: str) -> Optional[float]:
            m = meta.get(sym, {})
            try:
                async with limit:
                    return await self._get_equity_price(
                        sym, ccys.get(sym, "USD"),
                        asset_class=m.get("asset_class"), ticker=m.get("ticker"), name=m.get("name"),
                    )
            except Exception as e:
                logger.warning(f"No price for {sym}: {e}")
                return None

        prices = await asyncio.gather(*(fetch(sym) for sym in symbols))
        return {sym: price for sym, price in zip(symbols, prices) if price is not None}

    async def _polygon_spot(self, symbol: str) -> Optional[float]:
        """Fetch last trade price from Polygon.io."""
        api_key = _configured_key(settings.polygon_api_key)
        if not api_key:
            return None

        url = f"https://api.polygon.io/v2/last/trade/{symbol}"
        resp = await self._http.get(url, headers={"Authorization": f"Bearer {api_key}"})
        resp.raise_for_status()
        data = resp.json()
        return float(data["results"]["p"])  # price

    async def _yahoo_spot(self, symbol: str, currency: str = "USD") -> Optional[float]:
        """Fetch price from Yahoo Finance. For AUD assets, tries .AX first (ASX)."""
        # AUD assets → try .AX first, then plain; USD assets → plain first, then .AX
        if currency.upper() == "AUD":
            suffixes = (".AX", "")
        else:
            suffixes = ("", ".AX")

        for suffix in suffixes:
            try:
                yf_symbol = f"{symbol}{suffix}"
                url = f"https://query1.finance.yahoo.com/v8/finance/chart/{yf_symbol}"
                headers = {"User-Agent": "Mozilla/5.0"}
                resp = await self._http.get(url, headers=headers, params={"interval": "1d", "range": "1d"})
                resp.raise_for_status()
                data = resp.json()
                meta = data["chart"]["result"][0]["meta"]
                price = float(meta.get("regularMarketPrice", meta.get("previousClose", 0)))
                if price > 0:
                    if suffix == ".AX":
                        self._asx_symbols.add(symbol)
                    return price
            except Exception as e:
                logger.debug(f"Yahoo spot {symbol}{suffix}: {e}")
                continue
        return None

    # ─── Borsa Italiana MOT (Italian government bonds, priced by ISIN) ────

    @staticmethod
    def _parse_it_float(text: str) -> Optional[float]:
        """Borsa Italiana en pages print plain dot-decimals like 99.54607."""
        try:
            return float(text.replace(",", ""))
        except ValueError:
            return None

    @classmethod
    def _parse_borsa_last_price(cls, html: str) -> Optional[float]:
        """Big summary price: <div class="summary-value"> ... -formatPrice"> <strong>99.529</strong>"""
        m = re.search(r'summary-value.*?-formatPrice">\s*<strong>\s*([\d]+(?:[.,][\d]+)?)', html, re.S)
        return cls._parse_it_float(m.group(1)) if m else None

    @classmethod
    def _parse_borsa_official_close(cls, html: str) -> Optional[tuple[float, Optional[datetime]]]:
        """Market data table: <strong>Official Close</strong> ... <span class="t-text -right">99.54607</span>
        The price must sit in the label's own value cell (first t-text -right
        span within a ~120-char window): a quoted "N.A." or empty cell returns
        None instead of scanning forward to an unrelated numeric cell."""
        m = re.search(r'Official Close</strong>.{0,120}?t-text -right">\s*([\d]+(?:[.,][\d]+)?)', html, re.S)
        if not m:
            return None
        price = cls._parse_it_float(m.group(1))
        if price is None:
            return None
        day = None
        dm = re.search(r'Official Close Date</strong>.*?t-text -right">\s*(\d{2}/\d{2}/\d{2,4})', html, re.S)
        if dm:
            day = cls._parse_borsa_close_date(dm.group(1))
        return price, day

    @classmethod
    def _parse_borsa_close_date(cls, text: str) -> Optional[datetime]:
        """The scheda "Official Close Date" cell. Borsa prints it YY/MM/DD (e.g.
        "26/11/20" = 2026-11-20, last close before 23 Nov 2026). Read it that
        way when plausible, falling back to DD/MM/YY(YY); close dates are
        always recent, so readings outside a ~2-year window are rejected."""
        try:
            a, b, c = (int(part) for part in text.split("/"))
        except ValueError:
            return None
        now = datetime.now(timezone.utc)
        for year, month, day in ((2000 + a, b, c), (c if c >= 100 else 2000 + c, b, a)):
            if not 2000 <= year <= 2100:
                continue
            try:
                parsed = datetime(year, month, day, tzinfo=timezone.utc)
            except ValueError:
                continue
            if abs((parsed - now).days) <= 730:
                return parsed
        return None

    @classmethod
    def _parse_borsa_etf_ticker(cls, html: str) -> Optional[str]:
        """Scheda instrument table: <strong>Alphanumeric Code</strong> ...
        <span class="t-text -right">CHIP</span>"""
        m = re.search(r'Alphanumeric Code</strong>.*?t-text -right">\s*([A-Z0-9]{2,12}?)\s*</span>', html, re.S)
        return m.group(1) if m else None

    @classmethod
    def _parse_borsa_closing_price(cls, html: str) -> Optional[float]:
        """Scheda market-data table: <strong>Closing Price</strong> ...
        <span class="t-text -right">81.39</span>
        The value must sit in the label's own value cell (first t-text -right
        span within a ~120-char window; observed 55 on live pages): a quoted
        "N.A." while the market is open returns None instead of scanning
        forward to an unrelated numeric cell (e.g. Number Trades)."""
        m = re.search(r'Closing Price</strong>.{0,120}?t-text -right">\s*([\d]+(?:[.,][\d]+)?)\s*</span>', html, re.S)
        return cls._parse_it_float(m.group(1)) if m else None

    # Set by the daily refresh: a request refused as too frequent (HTTP 429) is
    # retried once after a wait. Live pricing never waits.
    retry_refused: bool = False
    refused_requests: int = 0  # 429 answers seen by this instance

    async def _borsa_get(self, url: str, isin: str, **kwargs) -> httpx.Response:
        resp = await self._http.get(url, **kwargs)
        if resp.status_code != 429:
            return resp
        self.refused_requests += 1
        if self.retry_refused:
            retry_after = resp.headers.get("Retry-After", "")
            await asyncio.sleep(min(int(retry_after), 30) if retry_after.isdecimal() else 5)
            resp = await self._http.get(url, **kwargs)
            if resp.status_code == 429:
                self.refused_requests += 1
                logger.warning(f"Borsa Italiana refused {isin} twice (HTTP 429)")
        return resp

    async def _borsa_italiana_page(self, isin: str, segment: str) -> Optional[str]:
        if segment == "etf":
            url = f"{self._BORSA_BASE}/borsa/etf/scheda/{isin}-ETFP.html?lang=en"
        elif segment == "share":
            url = f"{self._BORSA_BASE}/borsa/azioni/scheda/{isin}-MTAA.html?lang=en"
        else:
            url = f"{self._BORSA_BASE}/borsa/obbligazioni/mot/{segment}/scheda/{isin}-MOTX.html?lang=en"
        if self._borsa_limit is None:
            self._borsa_limit = asyncio.Semaphore(self._BORSA_CONCURRENCY)
        try:
            async with self._borsa_limit:
                resp = await self._borsa_get(url, isin, headers=self._UA)
        except Exception as e:
            logger.debug(f"Borsa Italiana {isin} ({segment}): {e}")
            return None
        if resp.status_code == 404:
            return None
        if resp.status_code != 200:
            logger.debug(f"Borsa Italiana {isin} ({segment}): HTTP {resp.status_code}")
            return None
        return resp.text

    @staticmethod
    def _borsa_price_per_eur(quoted_pct: float) -> float:
        """MOT quotes bond prices as % of nominal (99.529); our Price rows and
        cost basis use EUR per EUR of nominal, so divide by 100. This keeps
        quantity(nominal) × price = market value in the portfolio engine."""
        return quoted_pct / 100.0

    @staticmethod
    def _normalize_bond_price(price: Optional[float], asset_class: Optional[str], symbol: str) -> Optional[float]:
        """Normalize a raw price to EUR-per-EUR-of-nominal for BOND assets.

        Borsa Italiana MOT quotes % of nominal (e.g. 101.70); fallback providers
        (Yahoo, Polygon) return the same raw quote for bond ISINs. Divide by 100
        so quantity(nominal) × price = market value holds consistently across
        all sources. Only applies when asset_class is explicitly "BOND" — when
        asset_class is unknown, ETF ISINs (e.g. price 39.64) must NOT be divided.
        """
        if price is None:
            return None
        if asset_class == "BOND" and price >= 10:
            return price / 100.0
        return price

    async def _borsa_italiana_spot(self, isin: str, segments: Optional[list[str]] = None) -> Optional[float]:
        """Last-trade price (fallback: official close) for a bond ISIN from Borsa
        Italiana, normalized to EUR per EUR of nominal. Dual-ISIN placement ISINs
        resolve to their market ISIN (_BOND_ISIN_ALIASES) before fetching."""
        isin = self._market_isin(isin)
        if isin in self._bond_segment_cache:
            candidates = [self._bond_segment_cache[isin]]
        else:
            candidates = segments or list(self._BOND_SEGMENTS)
        for segment in candidates:
            html = await self._borsa_italiana_page(isin, segment)
            if html is None:
                continue
            price = self._parse_borsa_last_price(html)
            if price is None:
                close = self._parse_borsa_official_close(html)
                price = close[0] if close else None
            if price:
                self._bond_segment_cache[isin] = segment
                return self._borsa_price_per_eur(price)
        return None

    async def borsa_italiana_official_close(
        self, isin: str, segments: Optional[list[str]] = None
    ) -> Optional[tuple[float, datetime]]:
        """Official close price (EUR per EUR of nominal) + date for a bond ISIN
        (used by the daily refresh task). Dual-ISIN placement ISINs resolve to
        their market ISIN (_BOND_ISIN_ALIASES) before fetching."""
        isin = self._market_isin(isin.upper())
        candidates = [self._bond_segment_cache[isin]] if isin in self._bond_segment_cache else (segments or list(self._BOND_SEGMENTS))
        for segment in candidates:
            html = await self._borsa_italiana_page(isin, segment)
            if html is None:
                continue
            close = self._parse_borsa_official_close(html)
            if close and close[0]:
                self._bond_segment_cache[isin] = segment
                return self._borsa_price_per_eur(close[0]), close[1] or datetime.now(timezone.utc)
        return None

    # ─── Borsa Italiana chart API (grafici) — daily history for bonds ─────

    _GRAFICI_BASE = "https://grafici.borsaitaliana.it"
    # Session JWT for the chart API. Embedded in every per-instrument chart page
    # (<chart-allinone token="...">), global across instruments and long-lived
    # (exp ~2125), so one copy on the class serves all bonds and instances.
    _grafici_token: Optional[str] = None
    _grafici_token_at: float = 0.0
    _GRAFICI_TOKEN_TTL = 3600.0

    @classmethod
    def _parse_grafici_token(cls, html: str) -> Optional[str]:
        """JWT from the summary-chart page: <chart-allinone ... token="eyJ...">."""
        m = re.search(r'<chart-allinone[^>]*\stoken="([^"]+)"', html, re.S)
        return m.group(1) if m else None

    async def _grafici_chart_token(self, isin: str) -> Optional[str]:
        """Bearer token for grafici.borsaitaliana.it, cached in-memory for 1h."""
        now = datetime.now(timezone.utc).timestamp()
        if self._grafici_token and now - self._grafici_token_at < self._GRAFICI_TOKEN_TTL:
            return self._grafici_token
        try:
            resp = await self._borsa_get(
                f"{self._GRAFICI_BASE}/summary-chart/{isin}-MOTX", isin,
                headers=self._UA, params={"lang": "en"},
            )
        except Exception as e:
            logger.debug(f"grafici summary-chart {isin}: {e}")
            return None
        if resp.status_code != 200:
            logger.debug(f"grafici summary-chart {isin}: HTTP {resp.status_code}")
            return None
        token = self._parse_grafici_token(resp.text)
        if token:
            MarketDataService._grafici_token = token
            MarketDataService._grafici_token_at = now
        return token

    async def _grafici_history_raw(self, isin: str) -> Optional[dict]:
        """Raw JSON from /api/instruments/{isin},XMIL,ISIN/history/period?period=MAX.
        Any failure (no token, non-200, bad JSON) → None; a 401 drops the cached
        token and retries once in case it was rotated."""
        token = await self._grafici_chart_token(isin)
        if not token:
            return None
        url = f"{self._GRAFICI_BASE}/api/instruments/{isin},XMIL,ISIN/history/period"
        headers = {**self._UA, "Authorization": f"Bearer {token}"}
        try:
            resp = await self._borsa_get(url, isin, headers=headers, params={"period": "MAX"})
        except Exception as e:
            logger.debug(f"grafici history {isin}: {e}")
            return None
        if resp.status_code == 401 and self._grafici_token:
            MarketDataService._grafici_token = None
            MarketDataService._grafici_token_at = 0.0
            return await self._grafici_history_raw(isin)
        if resp.status_code != 200:
            logger.debug(f"grafici history {isin}: HTTP {resp.status_code}")
            return None
        try:
            return resp.json()
        except Exception as e:
            logger.debug(f"grafici history {isin}: bad JSON: {e}")
            return None

    @staticmethod
    def _parse_grafici_history(data: dict, start: datetime, end: datetime) -> list[dict]:
        """Chart-API response → standard {date, open, high, low, close, volume} rows.
        history.historyDt[] carries dt (YYYYMMDD), openPx/highPx/lowPx/closePx
        (% of nominal) and qty (volume), ascending. Unknown ISINs answer with
        {"status": 2304, ...} and no history key → []. Rows outside [start, end]
        or without a close are dropped."""
        rows = []
        for item in (data.get("history") or {}).get("historyDt") or []:
            dt = item.get("dt") or ""
            close = item.get("closePx")
            if len(dt) != 8 or close is None:
                continue
            try:
                day = datetime.strptime(dt, "%Y%m%d").date()
            except ValueError:
                continue
            if not (start.date() <= day <= end.date()):
                continue
            rows.append({
                "date": day.isoformat(),
                "open": item.get("openPx"),
                "high": item.get("highPx"),
                "low": item.get("lowPx"),
                "close": close,
                "volume": item.get("qty") or 0,
            })
        return rows

    async def _borsa_italiana_history(
        self, isin: str, start: datetime, end: datetime, asset_class: str = "BOND"
    ) -> list[dict]:
        """Daily OHLCV history for a bond or share ISIN from the Borsa Italiana
        chart API (grafici.borsaitaliana.it). Bonds are normalized to EUR per EUR
        of nominal exactly like spot prices, shares stay per unit. Dual-ISIN
        placement ISINs resolve to their market ISIN (_market_isin) before
        fetching. Any failure → [] and the caller falls through to the next
        provider."""
        market = self._market_isin((isin or "").upper())
        if not market:
            return []
        data = await self._grafici_history_raw(market)
        if not data:
            return []
        rows = self._parse_grafici_history(data, start, end)
        return self._normalize_history_rows(rows, asset_class, isin)

    # ─── Borsa Italiana shares (Euronext Milan, priced by ISIN) ───────────

    async def _borsa_share_spot(self, isin: str) -> Optional[float]:
        """Last-trade price in EUR per share. ISINs without a share page answer
        with a redirect, which is not followed."""
        html = await self._borsa_italiana_page(isin.upper(), "share")
        return (self._parse_borsa_last_price(html) or None) if html else None

    async def borsa_share_official_close(
        self, isin: str, now: Optional[datetime] = None
    ) -> Optional[tuple[float, datetime]]:
        """Newest daily close in EUR per share + its trading day, from the chart
        API: the share page has no dated close. Today counts from 18:00 Italian
        time, when the closing auction is over."""
        rome = (now or datetime.now(timezone.utc)).astimezone(ZoneInfo("Europe/Rome"))
        last_day = rome.date() if rome.hour >= 18 else rome.date() - timedelta(days=1)
        end = datetime(last_day.year, last_day.month, last_day.day, tzinfo=timezone.utc)
        rows = await self._borsa_italiana_history(isin, end - timedelta(days=14), end, "EQUITY")
        rows = [r for r in rows if r["close"]]
        if not rows:
            return None
        newest = max(rows, key=lambda r: r["date"])
        return newest["close"], datetime.fromisoformat(newest["date"]).replace(tzinfo=timezone.utc)

    # ─── btpfacile.it (BTP fallback provider) ─────────────────────────────

    async def _btpfacile_page(self, isin: str) -> Optional[str]:
        """Per-ISIN BTP page on btpfacile.it (/it/btp/{ISIN}). Non-BTP ISINs get
        a 302 redirect to the home page; httpx does not follow redirects, so any
        non-200 (302 included) or exception returns None and the caller falls
        through to the next provider."""
        url = f"{self._BTPFACILE_BASE}/it/btp/{isin}"
        try:
            resp = await self._http.get(url, headers=self._UA)
        except Exception as e:
            logger.debug(f"btpfacile {isin}: {e}")
            return None
        if resp.status_code != 200:
            logger.debug(f"btpfacile {isin}: HTTP {resp.status_code}")
            return None
        return resp.text

    @staticmethod
    def _parse_it_comma_float(text: str) -> Optional[float]:
        """btpfacile prints comma decimals ('99,58'); dot is the thousands sep."""
        try:
            return float(text.replace(".", "").replace(",", "."))
        except ValueError:
            return None

    @classmethod
    def _parse_btpfacile_quote(cls, html: str) -> Optional[float]:
        """Big quote badge on the per-ISIN page (% of nominal, comma decimal):
        <span class="bg-warning fs-1 txt-col-black xtxt-b px-2 py-1">99,58</span>
        Falls back to the h2 sentence '... con prezzo di 99,58 ...'. Real quotes
        are % of nominal, always within [10, 300]; anything outside (a
        dot-decimal '99.58' misread as thousands → 9958, a zero, a coupon-sized
        leak, a reused badge cell) is unparseable → None, never a silent ~100x price."""
        m = re.search(r'<span class="bg-warning fs-1[^"]*">\s*([\d]+(?:[.,]\d+)?)\s*</span>', html)
        if not m:
            m = re.search(r'prezzo di\s*([\d]+(?:[.,]\d+)?)', html)
        if not m:
            return None
        quote = cls._parse_it_comma_float(m.group(1))
        # Plausibility guard, same idea as _plausible_quote_date's 730-day window.
        if quote is None or not 10.0 <= quote <= 300.0:
            # GG  added            
            logger.warning(f"BTP Quote is implausible: {quote}")
            return None
        return quote

    @classmethod
    def _parse_btpfacile_quote_date(cls, html: str) -> Optional[datetime]:
        """'Ultimo aggiornamento prezzo' cell on the per-ISIN page (DD/MM/YYYY
        HH:MM[:SS]): <span class="fs-6">Ultimo aggiornamento prezzo</span><br />
        <b>24/11/2026 17:47:24</b>. Falls back to the h2 wording 'ultima
        quotazione del 24/11/2026 17:47' or 'ultima quotazione oggi ore 17:56'
        (today at HH:MM). Readings outside a ~2-year window are rejected."""
        m = re.search(
            r'Ultimo aggiornamento prezzo</span><br\s*/?>\s*<b>\s*'
            r'(\d{2})/(\d{2})/(\d{4})\s+(\d{2}):(\d{2})(?::(\d{2}))?\s*</b>',
            html,
        )
        if not m:
            m = re.search(r'ultima quotazione del\s*(\d{2})/(\d{2})/(\d{4})\s+(\d{2}):(\d{2})', html)
        if m:
            ss = int(m.group(6)) if (m.lastindex or 0) >= 6 and m.group(6) else 0
            return cls._plausible_quote_date(int(m.group(3)), int(m.group(2)), int(m.group(1)),
                                             int(m.group(4)), int(m.group(5)), ss)
        m = re.search(r'ultima quotazione oggi ore\s*(\d{1,2}):(\d{2})', html)
        if m:
            now = datetime.now(timezone.utc)
            return cls._plausible_quote_date(now.year, now.month, now.day, int(m.group(1)), int(m.group(2)), 0)
        return None

    @staticmethod
    def _plausible_quote_date(year: int, month: int, day: int, hh: int, mm: int, ss: int) -> Optional[datetime]:
        try:
            parsed = datetime(year, month, day, hh, mm, ss, tzinfo=timezone.utc)
        except ValueError:
            return None
        if abs((parsed - datetime.now(timezone.utc)).days) <= 730:
            return parsed
        return None

    async def _btpfacile_spot(self, isin: str) -> Optional[float]:
        """Live quote for a BTP ISIN from btpfacile.it, normalized to EUR per
        EUR of nominal (quote is % of nominal, same as MOT). Dual-ISIN placement
        ISINs resolve to their market ISIN (_BOND_ISIN_ALIASES) before fetching."""
        isin = self._market_isin(isin.upper())
        html = await self._btpfacile_page(isin)
        if html is None:
            return None
        quote = self._parse_btpfacile_quote(html)
        if quote is None:
            return None
        return self._borsa_price_per_eur(quote)

    async def btpfacile_official_close(self, isin: str) -> Optional[tuple[float, Optional[datetime]]]:
        """Quote + 'ultimo aggiornamento prezzo' timestamp from btpfacile.it for
        the daily refresh when Borsa Italiana is unavailable. Price normalized
        to EUR per EUR of nominal; date None when not parseable."""
        isin = self._market_isin(isin.upper())
        html = await self._btpfacile_page(isin)
        if html is None:
            return None
        quote = self._parse_btpfacile_quote(html)
        if quote is None:
            return None
        return self._borsa_price_per_eur(quote), self._parse_btpfacile_quote_date(html)

    # Italian month abbreviations used in the embedded chart labels ('24 nov')
    _IT_MONTHS = {
        "gen": 1, "feb": 2, "mar": 3, "apr": 4, "mag": 5, "giu": 6,
        "lug": 7, "ago": 8, "set": 9, "ott": 10, "nov": 11, "dic": 12,
    }

    @classmethod
    def _parse_btpfacile_history(cls, html: str, start: datetime, end: datetime) -> list[dict]:
        """Parse the embedded Chart.js daily quote series from a btpfacile per-ISIN
        page into standard {date, open, high, low, close, volume} rows.

        The page carries `labels : ['29 lug', ...]` and `datasets[0].data : ['99.78', ...]`
        (dot-decimal % of nominal). Labels are Italian 'D mon' without a year; the
        year is inferred from the page's 'ultimo aggiornamento prezzo' timestamp,
        walking backwards from the last label and handling Dec→Jan rollover.
        Quotes are normalized ÷100 (EUR per EUR of nominal), OHLC = close, volume 0.
        Rows outside [start, end] or unparseable are dropped. Returns [] when the
        chart is missing or the year inference is implausible (>1 year from the
        quote timestamp)."""
        m = re.search(r'labels\s*:\s*\[(.*?)\]', html, re.DOTALL)
        if not m:
            return []
        labels = re.findall(r"'([^']+)'", m.group(1))
        if not labels:
            return []
        m = re.search(r'datasets\s*:\s*\[.*?data\s*:\s*\[(.*?)\]', html, re.DOTALL)
        if not m:
            return []
        quotes = re.findall(r"'([^']+)'", m.group(1))
        if not quotes or len(quotes) != len(labels):
            return []

        ref = cls._parse_btpfacile_quote_date(html)
        if ref is None:
            return []

        n = len(labels)
        dates: list[Optional[date]] = [None] * n
        year = ref.year
        prev_month: Optional[int] = None
        for i in range(n - 1, -1, -1):
            lm = re.match(r'(\d{1,2})\s+([a-z]{3})', labels[i].strip().lower())
            if not lm:
                continue
            day = int(lm.group(1))
            month = cls._IT_MONTHS.get(lm.group(2))
            if month is None:
                continue
            if prev_month is not None and month > prev_month:
                year -= 1  # Dec→Jan rollover walking backwards
            prev_month = month
            try:
                d = date(year, month, day)
            except ValueError:
                continue
            if abs((d - ref.date()).days) > 365:
                return []  # implausible year inference → whole chart unparseable
            dates[i] = d

        rows: list[dict] = []
        for i in range(n):
            d = dates[i]
            if d is None or not (start.date() <= d <= end.date()):
                continue
            try:
                q = float(quotes[i])
            except ValueError:
                continue
            if not 10.0 <= q <= 300.0:
                continue
            close = q / 100.0
            rows.append({
                "date": d.isoformat(),
                "open": close, "high": close, "low": close,
                "close": close, "volume": 0,
            })
        return rows

    async def _btpfacile_history(self, isin: str, start: datetime, end: datetime) -> list[dict]:
        """Daily quote history for a BTP ISIN from the btpfacile per-ISIN page's
        embedded Chart.js series (add-btpfacile-btp-fallback §5). Dual-ISIN
        placement ISINs resolve to their market ISIN before fetching. Any failure
        → [] and the caller falls through to Yahoo/Polygon."""
        market = self._market_isin((isin or "").upper())
        if not market:
            return []
        html = await self._btpfacile_page(market)
        if html is None:
            return []
        return self._parse_btpfacile_history(html, start, end)

    # ─── Borsa Italiana ETFPlus (ETFs priced by ISIN) ─────────────────────

    async def _borsa_etf_spot(self, isin: str) -> Optional[float]:
        """Last-trade price in EUR for an ETF ISIN from the ETFPlus scheda page.
        ETFs quote per-share EUR — no percent-of nominal normalization."""
        isin = isin.upper()
        html = await self._borsa_italiana_page(isin, "etf")
        if html is None:
            return None
        price = self._parse_borsa_last_price(html)
        if price is None:
            price = self._parse_borsa_closing_price(html)
        return price

    async def borsa_etf_official_close(self, isin: str) -> Optional[float]:
        """Day's closing price in EUR for an ETF ISIN from the ETFPlus scheda
        page (the page carries no explicit date; the caller dates the row).
        A "N.A." cell (market open) returns the parse result unchanged — never
        the summary last trade — so the daily refresh skips the asset for that
        run instead of storing a live intraday price as the day's close."""
        isin = isin.upper()
        html = await self._borsa_italiana_page(isin, "etf")
        if html is None:
            return None
        return self._parse_borsa_closing_price(html)

    async def resolve_isin_to_ticker(self, isin: str, currency: str = "EUR") -> Optional[str]:
        """Resolve an ISIN (e.g. an ETF) to a Yahoo Finance ticker.

        Preference order: the Borsa Italiana ETFPlus scheda page's Alphanumeric
        Code (Milan listing, EUR) first; Yahoo symbol search as fallback, chosen
        among candidates whose chart-metadata currency matches `currency`
        (Milan listings preferred). Candidates whose currency disagrees are
        rejected, never stored.
        """
        isin = (isin or "").upper()
        if not isin:
            return None

        html = await self._borsa_italiana_page(isin, "etf")
        if html is not None:
            code = self._parse_borsa_etf_ticker(html)
            if code:
                ticker = f"{code}.MI"
                meta_ccy = (await self._yahoo_meta_currency(ticker) or "").upper()
                # The scheda page IS the Milan listing in EUR: validation is
                # best-effort (Yahoo 429s under rate limiting) and only a
                # concrete currency mismatch blocks storing it.
                if meta_ccy == "" or meta_ccy == (currency or "EUR").upper():
                    return ticker

        try:
            resp = await self._http.get(
                "https://query1.finance.yahoo.com/v1/finance/search",
                headers=self._UA,
                params={"q": isin, "quotesCount": 8, "newsCount": 0},
            )
            resp.raise_for_status()
            candidates = [
                q["symbol"]
                for q in resp.json().get("quotes", [])
                if q.get("quoteType") in ("EQUITY", "ETF", "MUTUALFUND") and q.get("symbol")
            ]
        except Exception as e:
            logger.debug(f"Yahoo ISIN search failed for {isin}: {e}")
            return None

        candidates.sort(key=lambda s: not s.endswith(".MI"))  # prefer Milan listing
        for sym in candidates[:3]:  # at most 3 currency-validation calls
            if (await self._yahoo_meta_currency(sym) or "").upper() == (currency or "EUR").upper():
                return sym
        return None

    async def _yahoo_meta_currency(self, symbol: str) -> Optional[str]:
        """Currency reported by Yahoo chart metadata for a symbol (validation)."""
        try:
            resp = await self._http.get(
                f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}",
                headers=self._UA,
                params={"interval": "1d", "range": "1d"},
            )
            resp.raise_for_status()
            return resp.json()["chart"]["result"][0]["meta"].get("currency")
        except Exception as e:
            logger.debug(f"Yahoo chart meta {symbol}: {e}")
            return None

    async def _get_equity_history(self, symbol: str, start: datetime, end: datetime, currency: str = "USD", asset_class: Optional[str] = None, ticker: Optional[str] = None) -> list[dict]:
        """Fetch OHLCV, preferring the resolved ticker alias.
        BOND/ISIN symbols try the Borsa Italiana chart API first, then the
        btpfacile embedded series (add-btpfacile-btp-fallback), with
        Polygon/Yahoo only as fallback — those have no MOT bond series."""
        lookup = ticker or symbol
        if self.is_italian_share(symbol, currency, asset_class):
            rows = await self._borsa_italiana_history(symbol, start, end, "EQUITY")
            if rows:
                return rows
        if asset_class == "BOND" or (asset_class is None and self._is_isin(symbol)):
            rows = await self._borsa_italiana_history(symbol, start, end)
            if rows:
                return rows
            btpfacile_history = getattr(self, "_btpfacile_history", None)
            if btpfacile_history is not None:
                rows = await btpfacile_history(symbol, start, end)
                if rows:
                    return rows
        if currency.upper() != "AUD":
            try:
                prices = await self._polygon_history(lookup, start, end)
                if prices:
                    return self._normalize_history_rows(prices, asset_class, symbol)
            except Exception:
                pass
        try:
            prices = await self._yahoo_history(lookup, start, end, currency)
            return self._normalize_history_rows(prices, asset_class, symbol)
        except Exception:
            return []

    @staticmethod
    def _normalize_history_rows(rows: list[dict], asset_class: Optional[str], symbol: str) -> list[dict]:
        """Divide OHLC values by 100 for BOND assets so historical prices match
        the EUR-per-EUR-of-nominal convention used by spot prices."""
        if asset_class != "BOND" or not rows:
            return rows
        out = []
        for r in rows:
            nr = dict(r)
            for k in ("open", "high", "low", "close"):
                v = nr.get(k)
                if v is not None and v >= 10:
                    nr[k] = v / 100.0
            out.append(nr)
        return out

    async def _polygon_history(self, symbol: str, start: datetime, end: datetime) -> list[dict]:
        api_key = _configured_key(settings.polygon_api_key)
        if not api_key:
            return []

        url = f"https://api.polygon.io/v2/aggs/ticker/{symbol}/range/1/day/{start.strftime('%Y-%m-%d')}/{end.strftime('%Y-%m-%d')}"
        resp = await self._http.get(url, params={"adjusted": "true"}, headers={"Authorization": f"Bearer {api_key}"})
        resp.raise_for_status()
        data = resp.json()

        return [
            {
                "date": datetime.fromtimestamp(r["t"] / 1000, tz=timezone.utc).strftime("%Y-%m-%d"),
                "open": r["o"], "high": r["h"], "low": r["l"],
                "close": r["c"], "volume": r["v"],
            }
            for r in data.get("results", [])
        ]

    async def _yahoo_history(self, symbol: str, start: datetime, end: datetime, currency: str = "USD") -> list[dict]:
        suffixes = (".AX", "") if currency.upper() == "AUD" else ("", ".AX")
        headers = {"User-Agent": "Mozilla/5.0"}
        params = {
            "interval": "1d",
            "period1": int(start.timestamp()),
            "period2": int(end.timestamp()),
        }

        for suffix in suffixes:
            try:
                yf_symbol = f"{symbol}{suffix}"
                url = f"https://query1.finance.yahoo.com/v8/finance/chart/{yf_symbol}"
                resp = await self._http.get(url, headers=headers, params=params)
                resp.raise_for_status()
                data = resp.json()
                result = data["chart"]["result"][0]
                timestamps = result["timestamp"]
                quotes = result["indicators"]["quote"][0]
                rows = [
                    {
                        "date": datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d"),
                        "open": quotes["open"][i], "high": quotes["high"][i],
                        "low": quotes["low"][i], "close": quotes["close"][i],
                        "volume": quotes["volume"][i],
                    }
                    for i, ts in enumerate(timestamps)
                    if quotes["close"][i] is not None
                ]
                if rows:
                    if suffix == ".AX":
                        self._asx_symbols.add(symbol)
                    return rows
            except Exception as e:
                logger.debug(f"Yahoo history {symbol}{suffix}: {e}")
                continue
        return []

    async def _yahoo_chart_history(
        self,
        symbol: str,
        interval: str,
        start: datetime,
        end: datetime,
        asset_class: Optional[str] = None,
        currency: str = "USD",
        exchange: Optional[str] = None,
    ) -> list[dict]:
        """Fetch timeframe-aware OHLCV from Yahoo Finance chart API."""
        import pandas as pd

        yahoo_interval = self._YAHOO_INTERVALS[interval]
        yf_symbols = self._yahoo_symbol_candidates(symbol, asset_class, currency, exchange)
        headers = {"User-Agent": "Mozilla/5.0"}
        params = {
            "interval": yahoo_interval,
            "period1": int(start.timestamp()),
            "period2": int(end.timestamp()),
            "includePrePost": "false",
        }

        for yf_symbol in yf_symbols:
            try:
                url = f"https://query1.finance.yahoo.com/v8/finance/chart/{yf_symbol}"
                resp = await self._http.get(url, headers=headers, params=params)
                resp.raise_for_status()
                data = resp.json()
                result = data["chart"]["result"][0]
                timestamps = result.get("timestamp") or []
                quotes = result.get("indicators", {}).get("quote", [{}])[0]
                rows = [
                    {
                        "date": datetime.fromtimestamp(ts, tz=timezone.utc).isoformat(),
                        "open": quotes.get("open", [None])[i],
                        "high": quotes.get("high", [None])[i],
                        "low": quotes.get("low", [None])[i],
                        "close": quotes.get("close", [None])[i],
                        "volume": quotes.get("volume", [None])[i] or 0,
                    }
                    for i, ts in enumerate(timestamps)
                    if quotes.get("close", [None])[i] is not None
                ]
                if not rows:
                    continue

                if interval == "240":
                    df = pd.DataFrame(rows)
                    df["date"] = pd.to_datetime(df["date"], utc=True)
                    df = (
                        df.set_index("date")
                        .resample("4h", label="right", closed="right")
                        .agg({
                            "open": "first",
                            "high": "max",
                            "low": "min",
                            "close": "last",
                            "volume": "sum",
                        })
                        .dropna(subset=["close"])
                    )
                    rows = [
                        {
                            "date": idx.isoformat(),
                            "open": row["open"],
                            "high": row["high"],
                            "low": row["low"],
                            "close": row["close"],
                            "volume": row["volume"],
                        }
                        for idx, row in df.iterrows()
                    ]

                if yf_symbol.endswith(".AX"):
                    self._asx_symbols.add(symbol)
                return self._normalize_history_rows(rows, asset_class, symbol)
            except Exception as e:
                logger.debug("Yahoo chart history %s %s failed: %s", yf_symbol, interval, e)
                continue
        return []

    def _yahoo_symbol_candidates(
        self,
        symbol: str,
        asset_class: Optional[str] = None,
        currency: str = "USD",
        exchange: Optional[str] = None,
    ) -> list[str]:
        sym = symbol.upper()
        if asset_class == "CRYPTO" or self._is_crypto(sym):
            return [f"{sym}-USD", sym]
        if sym.endswith(".AX"):
            return [sym, sym.removesuffix(".AX")]
        if (exchange and "ASX" in exchange.upper()) or currency.upper() == "AUD":
            return [f"{sym}.AX", sym]
        return [sym, f"{sym}.AX"]

    # ─── Crypto Providers ────────────────────────────────────────────────

    async def _get_crypto_price(self, symbol: str) -> Optional[float]:
        """CoinGecko spot price."""
        prices = await self._get_batch_crypto_prices([symbol])
        return prices.get(symbol)

    async def _get_batch_crypto_prices(self, symbols: list[str]) -> dict[str, float]:
        """Batch CoinGecko price fetch."""
        try:
            return await self._coingecko_batch(symbols)
        except Exception as e:
            logger.warning(f"CoinGecko batch failed: {e}")
            return {}

    async def _coingecko_batch(self, symbols: list[str]) -> dict[str, float]:
        """CoinGecko simple/price endpoint for multiple coins."""
        # Map symbols to CoinGecko IDs
        id_map = self._symbol_to_coingecko_id(symbols)
        coin_ids = list(id_map.values())
        if not coin_ids:
            return {}

        params: dict = {"ids": ",".join(coin_ids), "vs_currencies": "usd"}
        api_key = _configured_key(settings.coingecko_api_key)
        if api_key:
            params["x_cg_pro_api_key"] = api_key

        resp = await self._http.get("https://api.coingecko.com/api/v3/simple/price", params=params)
        resp.raise_for_status()
        data = resp.json()

        result = {}
        for sym, cg_id in id_map.items():
            if cg_id in data and "usd" in data[cg_id]:
                result[sym] = data[cg_id]["usd"]
        return result

    async def _get_crypto_history(self, symbol: str, start: datetime, end: datetime) -> list[dict]:
        """CoinGecko historical prices."""
        import asyncio
        cg_id = self._symbol_to_coingecko_id([symbol]).get(symbol)
        if not cg_id:
            return []

        params = {
            "vs_currency": "usd",
            "from": int(start.timestamp()),
            "to": int(end.timestamp()),
        }
        try:
            # Small delay to avoid CoinGecko rate limits (free tier: ~10-30 req/min)
            await asyncio.sleep(0.5)
            resp = await self._http.get(
                f"https://api.coingecko.com/api/v3/coins/{cg_id}/market_chart/range",
                params=params,
            )
            if resp.status_code == 429:
                logger.warning(f"CoinGecko rate limit for {symbol}, retrying after delay")
                await asyncio.sleep(5)
                resp = await self._http.get(
                    f"https://api.coingecko.com/api/v3/coins/{cg_id}/market_chart/range",
                    params=params,
                )
            resp.raise_for_status()
            data = resp.json()
        except Exception as e:
            logger.warning(f"CoinGecko history failed for {symbol} ({cg_id}): {e}")
            return []

        # Deduplicate by date (CoinGecko can return multiple points per day for short ranges)
        seen_dates: set[str] = set()
        results: list[dict] = []
        for p in data.get("prices", []):
            date_str = datetime.fromtimestamp(p[0] / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
            if date_str not in seen_dates:
                seen_dates.add(date_str)
                results.append({
                    "date": date_str,
                    "close": p[1], "open": p[1], "high": p[1], "low": p[1], "volume": 0,
                })
        return results

    # ─── Utilities ───────────────────────────────────────────────────────

    def _is_crypto(self, symbol: str) -> bool:
        return symbol.upper() in self.CRYPTO_SYMBOLS

    @staticmethod
    def _symbol_to_coingecko_id(symbols: list[str]) -> dict[str, str]:
        MAPPING = {
            "BTC": "bitcoin", "ETH": "ethereum", "SOL": "solana",
            "USDT": "tether", "USDC": "usd-coin", "BNB": "binancecoin",
            "XRP": "ripple", "ADA": "cardano", "MATIC": "matic-network",
            "LINK": "chainlink", "DOT": "polkadot", "AVAX": "avalanche-2",
            "DOGE": "dogecoin", "UNI": "uniswap", "AAVE": "aave",
            "ATOM": "cosmos", "LTC": "litecoin", "BCH": "bitcoin-cash",
            "ALGO": "algorand", "XLM": "stellar",
            "EIGEN": "eigenlayer", "BABY": "babylon",
        }
        return {sym: MAPPING[sym.upper()] for sym in symbols if sym.upper() in MAPPING}

    async def close(self):
        if self._owns_http:
            await self._http.aclose()
