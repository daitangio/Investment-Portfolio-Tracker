"""
Restore shares stored as ETF to asset_class EQUITY, exchange MTA.

Trade PDFs with an unrecognized venue used to be imported as ETF, and that
guess replaced the class set by the portfolio file. This script selects the ETF
assets whose newest portfolio-import record (source INTESA_SNAPSHOT) says
EQUITY. Records marked as guesses are not evidence and are skipped.

Dry run by default; review the list before applying.
Run: docker compose exec backend python scripts/repair_equity_assets.py [--apply]
"""
import argparse
import asyncio
import sys

sys.path.insert(0, "/app")

from sqlalchemy import select

from database import AsyncSessionLocal
from services.isp_portfolio_import import SOURCE, exchange_for_asset_class
from shared.cache import cache_invalidate_user
from shared.models import Asset, Transaction


async def restore_equity_assets(db, apply: bool) -> list[Asset]:
    """Return the ETF assets recorded as EQUITY by the portfolio import and,
    when apply=True, correct them and clear their owners' cache. Idempotent."""
    rows = await db.execute(
        select(Asset, Transaction.raw_data)
        .join(Transaction, Transaction.asset_id == Asset.id)
        .where(Asset.asset_class == "ETF", Transaction.source == SOURCE)
        .order_by(Asset.symbol, Transaction.created_at.desc())
    )
    newest: dict[str, tuple[Asset, str]] = {}
    for asset, raw in rows.all():
        recorded = (raw or {}).get("asset_class")
        if recorded and not raw.get("class_is_guess"):
            newest.setdefault(asset.id, (asset, recorded))
    candidates = [asset for asset, recorded in newest.values() if recorded == "EQUITY"]

    if apply and candidates:
        owners = (await db.execute(
            select(Transaction.user_id)
            .where(Transaction.asset_id.in_([a.id for a in candidates]))
            .distinct()
        )).scalars().all()
        for asset in candidates:
            asset.asset_class = "EQUITY"
            asset.exchange = exchange_for_asset_class("EQUITY")
        await db.commit()
        for user_id in owners:
            await cache_invalidate_user(user_id)
    return candidates


async def repair(apply: bool) -> None:
    async with AsyncSessionLocal() as db:
        candidates = await restore_equity_assets(db, apply)
        if not candidates:
            print("No assets need repair.")
            return
        for asset in candidates:
            print(f"{asset.symbol:14} {asset.name}  ETF -> EQUITY (exchange MTA)")
        if apply:
            print(f"\nApplied: {len(candidates)} asset(s) restored to EQUITY.")
        else:
            print(f"\nDry run: {len(candidates)} asset(s) would be restored. Re-run with --apply to commit.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true", help="commit the changes (default: dry run)")
    args = parser.parse_args()
    asyncio.run(repair(args.apply))
