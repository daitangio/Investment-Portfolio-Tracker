"""
Italy tax engine — regime amministrato (administered savings, where the
broker computes and withholds the imposta sostitutiva at source).

Computes per-calendar-year Italian tax exposure from the transaction ledger:
- realized gains (plusvalenze), one row per SELL, replayed through the
  portfolio engine's FIFO lot matching
- 12.5% on Italian government bonds (assets.is_government_bond=true),
  26% on everything else (corporate bonds, equities, ETFs, crypto)
- dividends at 26%, interest (bond coupons) at 12.5% gov / 26% other
- minusvalenze (realized losses) carried forward up to 4 calendar years

All amounts are in EUR, the internal reporting base. Pure computation over
injected data: reuses PortfolioEngine's replay via a sell-capturing subclass
so lot matching is never duplicated.
"""
from __future__ import annotations

import csv
import io
import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_EVEN
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.models import Asset, Transaction
from services.fx_service import FXService
from services.portfolio_engine import PortfolioEngine, _norm_ccy

logger = logging.getLogger(__name__)

ZERO = Decimal("0")
CENT = Decimal("0.01")
GOV_RATE = Decimal("0.125")   # Italian government bonds (white list)
STD_RATE = Decimal("0.26")    # everything else
CARRYFORWARD_YEARS = 4        # minusvalenze carry forward 4 calendar years


def _eur(amount: Optional[Decimal], rate: Optional[Decimal]) -> Decimal:
    if amount is None:
        return ZERO
    return (Decimal(str(amount)) * (Decimal(str(rate)) if rate else Decimal("1.0"))).quantize(CENT, rounding=ROUND_HALF_EVEN)


@dataclass
class GainRow:
    transaction_id: str
    asset_id: Optional[str]
    isin: Optional[str]
    symbol: str
    name: str
    asset_class: str
    is_government_bond: bool
    transacted_at: datetime
    gain_eur: Decimal
    aliquota: Decimal
    imposta: Decimal


@dataclass
class IncomeRow:
    transaction_id: str
    asset_id: Optional[str]
    isin: Optional[str]
    symbol: Optional[str]
    name: Optional[str]
    asset_class: Optional[str]
    is_government_bond: bool
    transacted_at: datetime
    gross_eur: Decimal
    tax_withheld_eur: Decimal
    aliquota: Decimal
    imposta: Decimal


@dataclass
class LossYear:
    year: int
    amount_eur: Decimal


@dataclass
class LossesReport:
    year: int
    losses_realized: Decimal                 # gross negative gain rows in the year
    net_gain_year: Decimal                   # signed sum of the year's gain rows
    losses_used: Decimal                     # prior-year carry-forward applied to this year
    carryforward: list[LossYear] = field(default_factory=list)  # residual, by originating year


@dataclass
class ItalyTaxSummary:
    year: int
    total_gain: Decimal                      # signed, after carry-forward offset
    gain_gov_125: Decimal
    gain_other_26: Decimal
    tax_due: Decimal
    dividends: Decimal
    dividends_tax: Decimal
    interest: Decimal
    interest_tax: Decimal
    tax_withheld: Decimal
    losses_realized: Decimal
    losses_used: Decimal
    losses_carryforward: Decimal
    net_tax: Decimal                         # tax_due - tax_withheld (signed)
    gains: list[GainRow] = field(default_factory=list)
    dividend_rows: list[IncomeRow] = field(default_factory=list)
    interest_rows: list[IncomeRow] = field(default_factory=list)
    carryforward: list[LossYear] = field(default_factory=list)


class _SellCapturingEngine(PortfolioEngine):
    """Replays exactly like PortfolioEngine but records one EUR gain per SELL."""

    def __init__(self, db: AsyncSession, fx_fallback: dict[tuple[str, object], Decimal]):
        super().__init__(db, market_data=None)  # market data unused during replay
        self.sell_events: list[tuple[Transaction, Optional[Asset], Decimal]] = []
        self._fx_fallback = fx_fallback

    def _rate(self, currency: str, on_date: datetime) -> Decimal:
        ccy = _norm_ccy(currency)
        if ccy == "EUR":
            return Decimal("1.0")
        return self._fx_fallback.get((ccy, on_date.date()), Decimal("1.0"))

    def _apply_sell(self, state, txn, asset, cost_basis_method):
        before = len(state.realized_fx_events)
        state = super()._apply_sell(state, txn, asset, cost_basis_method)
        gain = ZERO
        for e in state.realized_fx_events[before:]:
            p_rate = e.proceeds_fx_rate_to_eur or self._rate(e.proceeds_currency, e.occurred_at)
            c_rate = e.cost_fx_rate_to_eur or self._rate(e.cost_currency, e.cost_acquired_at)
            gain += e.proceeds * p_rate - e.cost_basis * c_rate
        self.sell_events.append((txn, asset, gain.quantize(CENT, rounding=ROUND_HALF_EVEN)))
        return state


class ItalyTaxEngine:
    """Per-calendar-year Italian tax computation for one user. EUR base."""

    def __init__(self, db: AsyncSession, fx: Optional[FXService] = None):
        self.db = db
        self.fx = fx

    # ─── Replay ──────────────────────────────────────────────────────────

    async def _replay_sells(self, user_id: str, as_of: datetime) -> list[tuple[Transaction, Optional[Asset], Decimal]]:
        fx_fallback: dict[tuple[str, object], Decimal] = {}
        if self.fx is not None:
            q = select(Transaction.currency, Transaction.transacted_at).where(
                Transaction.user_id == user_id,
                Transaction.transacted_at <= as_of,
                Transaction.currency != "EUR",
                Transaction.fx_rate_to_eur.is_(None),
            )
            for ccy, dt in (await self.db.execute(q)).all():
                c = _norm_ccy(ccy)
                fx_fallback[(c, dt.date())] = await self.fx.get_eur_rate(c, dt)
        engine = _SellCapturingEngine(self.db, fx_fallback)
        await engine._reconstruct_state(user_id, None, as_of, "FIFO")
        return engine.sell_events

    @staticmethod
    def _aliquota(asset: Optional[Asset]) -> Decimal:
        if asset is not None and (asset.asset_class or "").upper() == "BOND" and asset.is_government_bond:
            return GOV_RATE
        return STD_RATE

    async def _gain_rows(self, user_id: str, start: datetime, end: datetime) -> list[GainRow]:
        rows = await self._replay_sells(user_id, end)
        out: list[GainRow] = []
        for txn, asset, gain in rows:
            if not (start <= txn.transacted_at < end):
                continue
            aliquota = self._aliquota(asset)
            out.append(GainRow(
                transaction_id=txn.id,
                asset_id=asset.id if asset else txn.asset_id,
                isin=asset.isin if asset else None,
                symbol=asset.symbol if asset else "",
                name=asset.name if asset else "",
                asset_class=(asset.asset_class if asset else ""),
                is_government_bond=bool(asset.is_government_bond) if asset else False,
                transacted_at=txn.transacted_at,
                gain_eur=gain,
                aliquota=aliquota,
                imposta=(gain * aliquota).quantize(CENT, rounding=ROUND_HALF_EVEN),
            ))
        out.sort(key=lambda r: (r.transacted_at, r.transaction_id))
        return out

    # ─── Public API ──────────────────────────────────────────────────────

    async def gains_for_year(self, user_id: str, year: int) -> list[GainRow]:
        start = datetime(year, 1, 1, tzinfo=timezone.utc)
        end = datetime(year + 1, 1, 1, tzinfo=timezone.utc)
        return await self._gain_rows(user_id, start, end)

    async def losses_for_year(self, user_id: str, year: int) -> LossesReport:
        start = datetime(year - CARRYFORWARD_YEARS, 1, 1, tzinfo=timezone.utc)
        end = datetime(year + 1, 1, 1, tzinfo=timezone.utc)
        rows = await self._gain_rows(user_id, start, end)

        by_year: dict[int, list[GainRow]] = defaultdict(list)
        for r in rows:
            by_year[r.transacted_at.year].append(r)

        year_rows = by_year.get(year, [])
        losses_realized = sum((-r.gain_eur for r in year_rows if r.gain_eur < 0), ZERO)
        net_year = sum((r.gain_eur for r in year_rows), ZERO)

        # Carry-forward pool: net loss of each prior year within the 4-year
        # window, oldest first.
        pool: list[LossYear] = []
        for y in range(year - CARRYFORWARD_YEARS, year):
            net = sum((r.gain_eur for r in by_year.get(y, [])), ZERO)
            if net < 0:
                pool.append(LossYear(year=y, amount_eur=-net))

        losses_used = min(sum((p.amount_eur for p in pool), ZERO), max(net_year, ZERO))
        remaining = losses_used
        residual: list[LossYear] = []
        for p in pool:
            used = min(p.amount_eur, remaining)
            remaining -= used
            if p.amount_eur - used > 0:
                residual.append(LossYear(year=p.year, amount_eur=(p.amount_eur - used).quantize(CENT)))

        return LossesReport(
            year=year,
            losses_realized=losses_realized.quantize(CENT),
            net_gain_year=net_year.quantize(CENT),
            losses_used=losses_used.quantize(CENT),
            carryforward=residual,
        )

    async def _income_rows(self, user_id: str, year: int, types: tuple[str, ...]) -> list[IncomeRow]:
        start = datetime(year, 1, 1, tzinfo=timezone.utc)
        end = datetime(year + 1, 1, 1, tzinfo=timezone.utc)
        q = (
            select(Transaction, Asset)
            .join(Asset, Transaction.asset_id == Asset.id, isouter=True)
            .where(
                Transaction.user_id == user_id,
                Transaction.transacted_at >= start,
                Transaction.transacted_at < end,
                Transaction.transaction_type.in_(types),
            )
            .order_by(Transaction.transacted_at.asc())
        )
        out: list[IncomeRow] = []
        for txn, asset in (await self.db.execute(q)).all():
            rate = Decimal(str(txn.fx_rate_to_eur)) if txn.fx_rate_to_eur else Decimal("1.0")
            gross = _eur(txn.net_amount_eur if txn.net_amount_eur is not None else txn.net_amount,
                         rate if txn.net_amount_eur is None else None)
            withheld = _eur(txn.tax_withheld, rate)
            aliquota = self._aliquota(asset) if "INTEREST" in types else STD_RATE
            out.append(IncomeRow(
                transaction_id=txn.id,
                asset_id=asset.id if asset else txn.asset_id,
                isin=asset.isin if asset else None,
                symbol=asset.symbol if asset else None,
                name=asset.name if asset else None,
                asset_class=asset.asset_class if asset else None,
                is_government_bond=bool(asset.is_government_bond) if asset else False,
                transacted_at=txn.transacted_at,
                gross_eur=gross,
                tax_withheld_eur=withheld,
                aliquota=aliquota,
                imposta=(gross * aliquota).quantize(CENT, rounding=ROUND_HALF_EVEN),
            ))
        return out

    async def dividends_for_year(self, user_id: str, year: int) -> list[IncomeRow]:
        return await self._income_rows(user_id, year, ("DIVIDEND", "DISTRIBUTION", "FRANKED_DIVIDEND"))

    async def interest_for_year(self, user_id: str, year: int) -> list[IncomeRow]:
        return await self._income_rows(user_id, year, ("INTEREST",))

    async def tax_withheld_for_year(self, user_id: str, year: int) -> Decimal:
        start = datetime(year, 1, 1, tzinfo=timezone.utc)
        end = datetime(year + 1, 1, 1, tzinfo=timezone.utc)
        q = select(Transaction.currency, Transaction.tax_withheld, Transaction.fx_rate_to_eur).where(
            Transaction.user_id == user_id,
            Transaction.transacted_at >= start,
            Transaction.transacted_at < end,
            Transaction.tax_withheld.isnot(None),
        )
        total = ZERO
        for ccy, withheld, rate in (await self.db.execute(q)).all():
            total += _eur(withheld, Decimal(str(rate)) if rate else Decimal("1.0"))
        return total.quantize(CENT)

    async def summary_for_year(self, user_id: str, year: int) -> ItalyTaxSummary:
        gains = await self.gains_for_year(user_id, year)
        losses = await self.losses_for_year(user_id, year)
        dividends = await self.dividends_for_year(user_id, year)
        interest = await self.interest_for_year(user_id, year)
        withheld = await self.tax_withheld_for_year(user_id, year)

        # Offset carry-forward against gross positive gains, split across the
        # two rate buckets proportionally (remainder to the 26% bucket).
        gov_gross = sum((r.gain_eur for r in gains if r.gain_eur > 0 and r.aliquota == GOV_RATE), ZERO)
        other_gross = sum((r.gain_eur for r in gains if r.gain_eur > 0 and r.aliquota != GOV_RATE), ZERO)
        gross_pos = gov_gross + other_gross
        used = losses.losses_used
        if gross_pos > 0 and used > 0:
            gov_off = (used * gov_gross / gross_pos).quantize(CENT, rounding=ROUND_HALF_EVEN)
            other_off = used - gov_off
        else:
            gov_off = other_off = ZERO
        gain_gov = (gov_gross - gov_off).quantize(CENT)
        gain_other = (other_gross - other_off).quantize(CENT)

        div_gross = sum((r.gross_eur for r in dividends), ZERO)
        div_tax = sum((r.imposta for r in dividends), ZERO)
        int_gross = sum((r.gross_eur for r in interest), ZERO)
        int_tax = sum((r.imposta for r in interest), ZERO)
        # tax_due: tax on the offset gains per rate bucket, plus income tax
        tax_due = (gain_gov * GOV_RATE + gain_other * STD_RATE).quantize(CENT) + div_tax + int_tax

        return ItalyTaxSummary(
            year=year,
            total_gain=(gain_gov + gain_other).quantize(CENT),
            gain_gov_125=gain_gov,
            gain_other_26=gain_other,
            tax_due=tax_due,
            dividends=div_gross.quantize(CENT),
            dividends_tax=div_tax.quantize(CENT),
            interest=int_gross.quantize(CENT),
            interest_tax=int_tax.quantize(CENT),
            tax_withheld=withheld,
            losses_realized=losses.losses_realized,
            losses_used=losses.losses_used,
            losses_carryforward=sum((p.amount_eur for p in losses.carryforward), ZERO).quantize(CENT),
            net_tax=(tax_due - withheld).quantize(CENT),
            gains=gains,
            dividend_rows=dividends,
            interest_rows=interest,
            carryforward=losses.carryforward,
        )


def summary_to_csv(summary: ItalyTaxSummary) -> str:
    """CSV export: one section per income type, EUR amounts with 2 decimals."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["section", "date", "isin", "name", "asset_class", "gov_bond", "amount_eur", "aliquota", "imposta_eur", "tax_withheld_eur"])
    w.writerow(["SUMMARY", "", "", "", "", "", f"{summary.total_gain:.2f}", "", f"{summary.tax_due:.2f}", f"{summary.tax_withheld:.2f}"])
    for r in summary.gains:
        w.writerow(["GAINS", r.transacted_at.date().isoformat(), r.isin or "", r.name, r.asset_class,
                    int(r.is_government_bond), f"{r.gain_eur:.2f}", f"{r.aliquota:.4f}", f"{r.imposta:.2f}", ""])
    if not summary.gains:
        w.writerow(["GAINS"])
    for r in summary.dividend_rows:
        w.writerow(["DIVIDENDS", r.transacted_at.date().isoformat(), r.isin or "", r.name or "", r.asset_class or "",
                    int(r.is_government_bond), f"{r.gross_eur:.2f}", f"{r.aliquota:.4f}", f"{r.imposta:.2f}", f"{r.tax_withheld_eur:.2f}"])
    if not summary.dividend_rows:
        w.writerow(["DIVIDENDS"])
    for r in summary.interest_rows:
        w.writerow(["INTEREST", r.transacted_at.date().isoformat(), r.isin or "", r.name or "", r.asset_class or "",
                    int(r.is_government_bond), f"{r.gross_eur:.2f}", f"{r.aliquota:.4f}", f"{r.imposta:.2f}", f"{r.tax_withheld_eur:.2f}"])
    if not summary.interest_rows:
        w.writerow(["INTEREST"])
    w.writerow(["LOSSES", "", "", "", "", "", f"{summary.losses_realized:.2f}", "", f"{-summary.losses_used:.2f}", ""])
    for p in summary.carryforward:
        w.writerow(["LOSSES_CARRYFORWARD", str(p.year), "", "", "", "", f"{p.amount_eur:.2f}", "", "", ""])
    return buf.getvalue()
