"""Scheduled market data tasks.

These task entrypoints keep Celery worker/beat aligned with the configured
schedule. The API currently refreshes market data on demand, so the scheduled
jobs are lightweight placeholders until a durable background refresh pipeline is
implemented.
"""
from __future__ import annotations

import asyncio
import logging

from workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="workers.tasks.market_data_tasks.fetch_equity_prices")
def fetch_equity_prices() -> dict[str, str]:
    logger.info("Equity price refresh task executed")
    return {"status": "ok", "task": "fetch_equity_prices"}


@celery_app.task(name="workers.tasks.market_data_tasks.fetch_crypto_prices")
def fetch_crypto_prices() -> dict[str, str]:
    logger.info("Crypto price refresh task executed")
    return {"status": "ok", "task": "fetch_crypto_prices"}


@celery_app.task(name="workers.tasks.market_data_tasks.refresh_bond_prices")
def refresh_bond_prices() -> dict:
    """Daily: append Borsa Italiana closes for bonds, ETFs/ETCs and Italian shares to Price."""
    return asyncio.run(_refresh_bond_prices())


async def _refresh_bond_prices() -> dict:
    from datetime import datetime, timezone
    from decimal import Decimal

    from sqlalchemy import select

    from database import AsyncSessionLocal, engine
    from shared.models import Asset, Price
    from services.market_data_service import MarketDataService

    svc = MarketDataService()
    svc.retry_refused = True
    try:
        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(Asset).where(
                    Asset.asset_class.in_(("BOND", "ETF", "ETC", "EQUITY")), Asset.is_active == True,  # noqa: E712
                )
            )
            rows = result.scalars().all()
            added = 0
            n_bonds = n_etfs = n_btpfacile = n_shares = 0
            requested = False
            for asset in rows:
                isin = (asset.isin or asset.symbol or "").upper()
                if not isin:
                    continue
                if asset.asset_class == "EQUITY":
                    if not svc.is_italian_share(isin, asset.currency, "EQUITY"):
                        continue
                elif asset.asset_class != "BOND" and not svc._is_isin(isin):
                    continue  # only ISIN-keyed ETFs are priced on the ETFPlus scheda page
                if requested:
                    await asyncio.sleep(1)  # Borsa Italiana refuses faster requests (HTTP 429)
                requested = True
                source = "BORSA_ITALIANA"
                if asset.asset_class == "BOND":
                    close = await svc.borsa_italiana_official_close(isin, svc.borsa_type_segments(asset.name))
                    if not close:
                        # Borsa Italiana unavailable (error/429): btpfacile.it fallback
                        close = await svc.btpfacile_official_close(isin)
                        if close:
                            source = "BTPFACILE"
                            n_btpfacile += 1
                    if not close:
                        logger.warning("refresh_bond_prices: no close for %s (%s)", isin, asset.name)
                        continue
                    price, day = close
                    day = day or datetime.now(timezone.utc)
                    if source == "BTPFACILE":
                        # one BTPFACILE row per asset per date: truncate the quote timestamp
                        day = day.replace(hour=0, minute=0, second=0, microsecond=0)
                    n_bonds += 1
                elif asset.asset_class == "EQUITY":
                    close = await svc.borsa_share_official_close(isin)
                    if not close:
                        logger.warning("refresh_bond_prices: no close for %s (%s)", isin, asset.name)
                        continue
                    price, day = close
                    n_shares += 1
                else:
                    price = await svc.borsa_etf_official_close(isin)
                    if not price:
                        logger.warning("refresh_bond_prices: no close for %s (%s)", isin, asset.name)
                        continue
                    # The scheda page carries no explicit date: keep one row per day
                    day = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
                    n_etfs += 1
                exists = await session.execute(
                    select(Price.id).where(
                        Price.asset_id == asset.id,
                        Price.price_date == day,
                        Price.price_type == "CLOSE",
                        Price.source == source,
                    )
                )
                if exists.scalar_one_or_none():
                    continue
                session.add(Price(
                    asset_id=asset.id,
                    price=Decimal(str(price)),
                    currency=asset.currency or "EUR",
                    price_date=day,
                    price_type="CLOSE",
                    source=source,
                ))
                added += 1
            await session.commit()
            logger.info(
                "refresh_bond_prices: %d closes stored (%d bond assets, %d via btpfacile, %d ETF assets, "
                "%d share assets), %d requests refused",
                added, n_bonds, n_btpfacile, n_etfs, n_shares, svc.refused_requests,
            )
            return {
                "status": "ok", "task": "refresh_bond_prices",
                "added": added, "bonds": n_bonds, "etfs": n_etfs,
                "shares": n_shares, "refused": svc.refused_requests,
            }
    finally:
        await svc._http.aclose()
        # Each run has its own event loop: pooled connections cannot be reused by the next one
        await engine.dispose()
