"""
One-time backfill: rebase frozen AUD transaction values to EUR.

Runs between Alembic revisions 20261128_01 (adds *_eur columns) and
20261128_02 (drops *_aud columns). EURAUD closes are fetched from Yahoo in
one batched range request (AUD per 1 EUR, last close on or before each date):

    fx_rate_to_eur     = fx_rate_to_aud / euraud(d)   (or 1.0 for EUR rows)
    net_amount_eur     = net_amount_aud / euraud(d)   (or net_amount for EUR rows)
    price_per_unit_eur = price_per_unit_aud / euraud(d)

Dry run by default; review the sample diff before applying.
Run: docker compose exec backend python scripts/rebase_aud_to_eur.py [--apply]
"""
import argparse
import asyncio
import sys
from datetime import timedelta, timezone
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, "/app")  # in-container
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # host checkout

from sqlalchemy import text

from database import AsyncSessionLocal
from services.fx_service import FXService

Q6 = Decimal("0.000001")
Q2 = Decimal("0.01")
ONE = Decimal("1.0")


async def load_rows(db) -> list[dict]:
    res = await db.execute(text(
        "SELECT id, currency, transacted_at, fx_rate_to_aud, net_amount_aud, price_per_unit_aud,"
        " net_amount, price_per_unit FROM transactions"
        " WHERE fx_rate_to_aud IS NOT NULL OR net_amount_aud IS NOT NULL OR price_per_unit_aud IS NOT NULL"
        " ORDER BY transacted_at"
    ))
    return [dict(r._mapping) for r in res]


async def compute_values(rows: list[dict], fx: FXService) -> tuple[dict[str, dict], list[dict], list]:
    """Returns (updates_by_id, skipped, dates) without touching the DB."""
    dates = sorted({r["transacted_at"].astimezone(timezone.utc).date() for r in rows})
    # One batched Yahoo request per span; per-date lookup falls back to a single call.
    raw = await fx._yahoo_range("EUR", "AUD", dates[0] - timedelta(days=7), dates[-1] + timedelta(days=1))
    bar_days = sorted(raw)
    euraud: dict = {}
    for d in dates:
        prior = [bd for bd in bar_days if bd <= d]
        euraud[d] = raw[max(prior)] if prior else None

    updates: dict[str, dict] = {}
    skipped: list[dict] = []
    for r in rows:
        d = r["transacted_at"].astimezone(timezone.utc).date()
        ccy = (r["currency"] or "").upper()
        if ccy == "EUR":
            updates[str(r["id"])] = {
                "fx": ONE,
                "net": r["net_amount"],
                "price": r["price_per_unit"],
            }
            continue
        rate = euraud.get(d)
        if rate is None:
            rate = await fx.get_rate_on_date("EUR", "AUD", r["transacted_at"])
        if rate is None or rate <= 0:
            skipped.append({**r, "_reason": f"no EURAUD close for {d}"})
            continue
        aud_fx, aud_net, aud_price = r["fx_rate_to_aud"], r["net_amount_aud"], r["price_per_unit_aud"]
        updates[str(r["id"])] = {
            "fx": (aud_fx / rate).quantize(Q6) if aud_fx is not None else None,
            "net": (aud_net / rate).quantize(Q2) if aud_net is not None else None,
            "price": (aud_price / rate).quantize(Q6) if aud_price is not None else None,
        }
    return updates, skipped, dates


async def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--apply", action="store_true", help="write the computed EUR values (default: dry run)")
    args = ap.parse_args()

    fx = FXService()
    async with AsyncSessionLocal() as db:
        rows = await load_rows(db)
        if not rows:
            print("No transactions with frozen AUD values - nothing to do.")
            return
        print(f"{len(rows)} rows with frozen AUD values.")
        updates, skipped, dates = await compute_values(rows, fx)

        eur_rows = sum(1 for r in rows if (r["currency"] or "").upper() == "EUR")
        print(f"  {eur_rows} EUR-native rows -> rate 1.0 / native amounts")
        print(f"  {len(updates) - eur_rows} foreign rows converted via EURAUD ({dates[0]} .. {dates[-1]})")
        if skipped:
            print(f"  {len(skipped)} rows SKIPPED (no EURAUD rate) - left NULL, engines will fetch on demand:")
            for s in skipped[:10]:
                print(f"    {s['id']} {s['transacted_at'].date()} {s['currency']}")

        print("\nSample diff (first 10):")
        for r in rows[:10]:
            u = updates.get(str(r["id"]))
            if u is None:
                continue
            print(f"  {r['transacted_at'].date()} {r['currency']}: "
                  f"net_aud={r['net_amount_aud']} -> net_eur={u['net']}  "
                  f"fx_aud={r['fx_rate_to_aud']} -> fx_eur={u['fx']}")

        # Cross-check: computed rate vs direct native->EUR Yahoo close (non-EUR sample).
        checked = 0
        for r in rows:
            if checked >= 10 or (r["currency"] or "").upper() in ("EUR", ""):
                continue
            u = updates.get(str(r["id"]))
            if not u or u["fx"] is None:
                continue
            direct = await fx.get_rate_on_date(r["currency"], "EUR", r["transacted_at"])
            if direct:
                drift = abs(u["fx"] - direct) / direct
                print(f"  cross-check {r['currency']} {r['transacted_at'].date()}: "
                      f"computed={u['fx']} direct={direct} drift={drift:.2%}")
            checked += 1

        if not args.apply:
            print("\nDry run - no writes. Re-run with --apply to write.")
            return
        for tid, u in updates.items():
            await db.execute(text(
                "UPDATE transactions SET fx_rate_to_eur = :fx, net_amount_eur = :net,"
                " price_per_unit_eur = :price WHERE id = :id"
            ), {"fx": u["fx"], "net": u["net"], "price": u["price"], "id": tid})
        await db.commit()
        print(f"\nApplied: {len(updates)} rows updated.")


if __name__ == "__main__":
    asyncio.run(main())
