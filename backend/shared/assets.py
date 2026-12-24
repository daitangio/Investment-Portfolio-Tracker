"""Asset lookup shared by CSV import, manual entry and broker sync."""
import re
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.models import Asset

# Italian Treasury bond markers in Intesa Sanpaolo descriptions:
# "BTP ...", "BTP ITALIA ...", compact "BTPVAL 27OT31", "BOT ...",
# "CCT .../CCTeu ...", "CTZ ...". Anchored at the start and followed by
# whitespace/end so a corporate bond never matches.
# NOTE: alembic migration 20261129_01 imports is_government_bond_name from
# this module to backfill assets.is_government_bond — do not rename/move it
# without updating that migration.
GOV_BOND_NAME_RE = re.compile(r"^(BTP(VAL|IT|PLU|GREEN|FUT)?|BOT|CCTeu|CCT|CTZ)(\s|$)", re.IGNORECASE)


def is_government_bond_name(description: Optional[str]) -> bool:
    """True when a bond description names an Italian government bond
    (drives the 12.5% imposta sostitutiva instead of 26%)."""
    if not description:
        return False
    return bool(GOV_BOND_NAME_RE.match(description.strip()))


# ETC/ETN markers in instrument descriptions: standalone "ETC"/"ETN" tokens
# (word-boundary, so "ETF" never matches) or a physically-backed product name
# such as "INVESCO PHYSICAL GOLD". Only consulted for instruments already known
# to be ETF-family (ETF/ETC/ETN sheet section or ETFPlus venue).
ETC_NAME_RE = re.compile(r"\b(ETC|ETN|PHYSICAL)\b", re.IGNORECASE)


def is_etc_description(description: Optional[str]) -> bool:
    """True when a description names an exchange-traded commodity/note
    rather than a plain ETF (e.g. "INVESCO PHYSICAL GOLD", "... ETC ...")."""
    if not description:
        return False
    return bool(ETC_NAME_RE.search(description))


def guess_asset_class(isin: Optional[str], description: Optional[str]) -> str:
    """Class of a non-bond instrument when neither the trading venue nor the
    sheet section names it: Italian ISINs are shares, any other ISIN is an ETF
    or ETC. Callers must mark the result as a guess (class_is_guess)."""
    if (isin or "").strip().upper().startswith("IT"):
        return "EQUITY"
    return "ETC" if is_etc_description(description) else "ETF"


async def get_or_create_asset(
    db: AsyncSession,
    symbol: str,
    currency: str,
    asset_class: str = "EQUITY",
    **fields: Any,
) -> Asset:
    """
    Listed securities are identified by (symbol, currency): ASX CBA (AUD) and a
    US-listed CBA (USD) are different instruments, and the asset currency decides
    which exchange is priced (.AX for AUD). Crypto is one asset per symbol and is
    always quoted in USD.
    """
    is_crypto = asset_class == "CRYPTO"
    query = select(Asset).where(Asset.symbol == symbol)
    if is_crypto:
        # Prefer the crypto row if a same-symbol equity also exists
        query = query.order_by(Asset.asset_class != "CRYPTO", Asset.created_at)
    else:
        query = query.where(Asset.currency == currency.upper(), Asset.asset_class != "CRYPTO").order_by(Asset.created_at)

    asset = (await db.execute(query.limit(1))).scalar_one_or_none()
    if asset is None:
        asset = Asset(
            symbol=symbol,
            name=fields.pop("name", None) or symbol,
            asset_class=asset_class,
            currency="USD" if is_crypto else currency.upper(),
            **{k: v for k, v in fields.items() if v is not None},
        )
        db.add(asset)
        await db.flush()
    return asset


async def get_or_create_asset_by_isin(
    db: AsyncSession,
    isin: str,
    name: str,
    asset_class: str,
    currency: str = "EUR",
    exchange: Optional[str] = None,
    is_government_bond: Optional[bool] = None,
    class_is_guess: bool = False,
) -> Asset:
    """
    Instruments imported from Intesa Sanpaolo are identified by ISIN: the ISIN
    becomes the symbol (it fits String(20)) and is also stored in Asset.isin.
    When is_government_bond is given for a BOND, the flag is set on the asset
    (a fresh import is authoritative for the gov-bond classification too).
    A guessed class (class_is_guess) is used for a new asset only: it never
    changes the class or exchange of an existing one.
    """
    isin = isin.upper().strip()
    query = (
        select(Asset)
        .where((Asset.isin == isin) | (Asset.symbol == isin))
        .order_by(Asset.created_at)
    )
    asset = (await db.execute(query.limit(1))).scalar_one_or_none()
    gov_flag = is_government_bond if (asset_class or "").upper() == "BOND" else None
    if asset is None:
        asset = Asset(
            symbol=isin,
            name=name or isin,
            asset_class=asset_class,
            currency=currency.upper(),
            isin=isin,
            exchange=exchange,
            is_government_bond=bool(gov_flag) if gov_flag is not None else False,
        )
        db.add(asset)
        await db.flush()
    elif not class_is_guess:
        # A fresh import is authoritative for the ISIN-keyed instrument's class
        # and venue: an equity first stored as ETF/ETFPLUS must become EQUITY/MTA
        # on re-import, not keep the stale classification.
        if asset_class and asset.asset_class != asset_class:
            asset.asset_class = asset_class
        if exchange and asset.exchange != exchange:
            asset.exchange = exchange
        if gov_flag is not None and asset.is_government_bond != gov_flag:
            asset.is_government_bond = gov_flag
    return asset
