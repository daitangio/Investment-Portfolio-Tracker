"""
Backfill asset_class for ETC/ETN assets currently stored as ETF.

ETC/ETN instruments (e.g. INVESCO PHYSICAL GOLD, IE00B4NDSA12) trade on Borsa
Italiana ETFPlus and were imported under asset_class "ETF". This script flips
every active ETF asset whose name matches the ETC/ETN heuristic
(shared.assets.is_etc_description) to asset_class "ETC" so the dashboard
allocation pie can show them as their own slice. The exchange stays ETFPLUS
(that is where ETCs trade) and pricing is unchanged (ETC is priced like ETF).

Dry run by default; review the list before applying.
Run: docker compose exec backend python scripts/repair_etc_assets.py [--apply]
"""
import argparse
import asyncio
import sys

sys.path.insert(0, "/app")

from sqlalchemy import select

from database import AsyncSessionLocal
from shared.assets import is_etc_description
from shared.models import Asset


async def reclassify_etc_assets(db, apply: bool) -> list[Asset]:
    """Return the ETF assets whose name matches the ETC/ETN heuristic and,
    when apply=True, set their asset_class to "ETC". Idempotent."""
    result = await db.execute(
        select(Asset)
        .where(Asset.asset_class == "ETF", Asset.is_active == True)  # noqa: E712
        .order_by(Asset.symbol)
    )
    candidates = [a for a in result.scalars() if is_etc_description(a.name)]
    if apply:
        for asset in candidates:
            asset.asset_class = "ETC"
        await db.commit()
    return candidates


async def repair(apply: bool) -> None:
    async with AsyncSessionLocal() as db:
        candidates = await reclassify_etc_assets(db, apply)
        if not candidates:
            print("No ETF assets match the ETC/ETN heuristic.")
            return
        for asset in candidates:
            print(f"{asset.symbol:14} {asset.name}  ETF -> ETC (exchange {asset.exchange or '?'})")
        if apply:
            print(f"\nApplied: {len(candidates)} asset(s) reclassified to ETC.")
        else:
            await db.rollback()
            print(f"\nDry run: {len(candidates)} asset(s) would be reclassified. Re-run with --apply to commit.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true", help="commit the changes (default: dry run)")
    args = parser.parse_args()
    asyncio.run(repair(args.apply))
