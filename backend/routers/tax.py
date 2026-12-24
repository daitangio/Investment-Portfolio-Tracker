"""Tax router — jurisdiction-generic surface at /api/v1/tax.

GET /tax/jurisdictions            — known jurisdictions + availability
GET /tax/it/summary?year=YYYY     — Italy (regime amministrato) per-year summary
GET /tax/it/gains?year=YYYY       — one row per SELL with aliquota/imposta
GET /tax/it/dividends?year=YYYY   — dividend rows (26%)
GET /tax/it/interest?year=YYYY    — bond coupon rows (12.5% gov / 26% other)
GET /tax/it/losses?year=YYYY      — minusvalenze + 4-year carry-forward
GET /tax/it/export?year=YYYY      — CSV download

All endpoints are GET-only, auth-required, and scoped to the current user.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from shared.auth import get_current_user
from shared.models import User
from services.fx_service import FXService
from services.italy_tax_engine import ItalyTaxEngine, summary_to_csv
from shared.http import shared_http

router = APIRouter(tags=["Tax"])

YEAR_MIN, YEAR_MAX = 2000, 2100


# ─── Schemas ──────────────────────────────────────────────────────────────────

class Jurisdiction(BaseModel):
    code: str
    label: str
    available: bool


class GainRowResponse(BaseModel):
    transaction_id: str
    asset_id: Optional[str]
    isin: Optional[str]
    symbol: str
    name: str
    asset_class: str
    is_government_bond: bool
    transacted_at: str
    gain_eur: float
    aliquota: float
    imposta: float


class IncomeRowResponse(BaseModel):
    transaction_id: str
    asset_id: Optional[str]
    isin: Optional[str]
    symbol: Optional[str]
    name: Optional[str]
    asset_class: Optional[str]
    is_government_bond: bool
    transacted_at: str
    gross_eur: float
    tax_withheld_eur: float
    aliquota: float
    imposta: float


class LossYearResponse(BaseModel):
    year: int
    amount_eur: float


class LossesResponse(BaseModel):
    year: int
    losses_realized: float
    net_gain_year: float
    losses_used: float
    carryforward: list[LossYearResponse]


class SummaryResponse(BaseModel):
    year: int
    total_gain: float
    gain_gov_125: float
    gain_other_26: float
    tax_due: float
    dividends: float
    dividends_tax: float
    interest: float
    interest_tax: float
    tax_withheld: float
    losses_realized: float
    losses_used: float
    losses_carryforward: float
    net_tax: float


def _year(year: int = Query(..., ge=YEAR_MIN, le=YEAR_MAX)) -> int:
    return year


def _engine(db: AsyncSession) -> ItalyTaxEngine:
    return ItalyTaxEngine(db, fx=FXService(shared_http()))


def _gain(r) -> GainRowResponse:
    return GainRowResponse(
        transaction_id=r.transaction_id, asset_id=r.asset_id, isin=r.isin,
        symbol=r.symbol, name=r.name, asset_class=r.asset_class,
        is_government_bond=r.is_government_bond,
        transacted_at=r.transacted_at.isoformat(),
        gain_eur=float(r.gain_eur), aliquota=float(r.aliquota), imposta=float(r.imposta),
    )


def _income(r) -> IncomeRowResponse:
    return IncomeRowResponse(
        transaction_id=r.transaction_id, asset_id=r.asset_id, isin=r.isin,
        symbol=r.symbol, name=r.name, asset_class=r.asset_class,
        is_government_bond=r.is_government_bond,
        transacted_at=r.transacted_at.isoformat(),
        gross_eur=float(r.gross_eur), tax_withheld_eur=float(r.tax_withheld_eur),
        aliquota=float(r.aliquota), imposta=float(r.imposta),
    )


# ─── Endpoints ────────────────────────────────────────────────────────────────

@router.get("/jurisdictions", response_model=list[Jurisdiction])
async def list_jurisdictions():
    return [Jurisdiction(code="IT", label="Italy", available=True)]


@router.get("/it/summary", response_model=SummaryResponse)
async def it_summary(
    year: int = Depends(_year),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    s = await _engine(db).summary_for_year(current_user.id, year)
    return SummaryResponse(
        year=s.year, total_gain=float(s.total_gain),
        gain_gov_125=float(s.gain_gov_125), gain_other_26=float(s.gain_other_26),
        tax_due=float(s.tax_due),
        dividends=float(s.dividends), dividends_tax=float(s.dividends_tax),
        interest=float(s.interest), interest_tax=float(s.interest_tax),
        tax_withheld=float(s.tax_withheld),
        losses_realized=float(s.losses_realized), losses_used=float(s.losses_used),
        losses_carryforward=float(s.losses_carryforward), net_tax=float(s.net_tax),
    )


@router.get("/it/gains", response_model=list[GainRowResponse])
async def it_gains(
    year: int = Depends(_year),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = await _engine(db).gains_for_year(current_user.id, year)
    return [_gain(r) for r in rows]


@router.get("/it/dividends", response_model=list[IncomeRowResponse])
async def it_dividends(
    year: int = Depends(_year),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = await _engine(db).dividends_for_year(current_user.id, year)
    return [_income(r) for r in rows]


@router.get("/it/interest", response_model=list[IncomeRowResponse])
async def it_interest(
    year: int = Depends(_year),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = await _engine(db).interest_for_year(current_user.id, year)
    return [_income(r) for r in rows]


@router.get("/it/losses", response_model=LossesResponse)
async def it_losses(
    year: int = Depends(_year),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    r = await _engine(db).losses_for_year(current_user.id, year)
    return LossesResponse(
        year=r.year, losses_realized=float(r.losses_realized),
        net_gain_year=float(r.net_gain_year), losses_used=float(r.losses_used),
        carryforward=[LossYearResponse(year=p.year, amount_eur=float(p.amount_eur)) for p in r.carryforward],
    )


@router.get("/it/export", response_class=PlainTextResponse)
async def it_export(
    year: int = Depends(_year),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    s = await _engine(db).summary_for_year(current_user.id, year)
    return PlainTextResponse(
        summary_to_csv(s),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="italy-tax-{year}.csv"'},
    )
