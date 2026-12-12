from dataclasses import dataclass
from decimal import Decimal, ROUND_UP
from statistics import median
from scanner import Lot

@dataclass(frozen=True)
class Opportunity:
    lot: Lot
    comparable_count: int
    median_rub: Decimal
    ask_rub: Decimal
    net_profit_rub: Decimal
    margin: Decimal


def comparable_key(lot):
    # Сравниваем только по подтверждённым публичным признакам.
    return (lot.category,tuple(sorted(lot.features.items()))) if len(lot.features) >= 2 else None


def evaluate(lot, universe, settings, spent=Decimal(0), balance=None):
    if not settings.rate_valid or not comparable_key(lot): return None
    # API exposes whether this listing remains resellable after purchase. Missing
    # evidence blocks live buys; category-level permission alone is insufficient.
    if not settings.dry_run and not lot.resale_allowed: return None
    cap = settings.budget_usd*settings.usd_rub*min(settings.max_item_fraction,1-settings.reserve_fraction)
    remaining = settings.budget_usd*settings.usd_rub*(1-settings.reserve_fraction)-spent
    if balance is not None: remaining = min(remaining,balance-settings.budget_usd*settings.usd_rub*settings.reserve_fraction)
    if lot.price_rub > cap or lot.price_rub > remaining: return None
    prices = [x.price_rub for x in universe if x.id != lot.id and comparable_key(x)==comparable_key(lot)]
    if len(prices) < settings.min_comparables: return None
    med = Decimal(str(median(prices)))
    # Для ликвидности и консервативной оценки нельзя брать только дорогие лоты.
    if max(prices) > med*Decimal('2'): return None
    ask = (med*Decimal('0.9')).quantize(Decimal('0.01'),rounding=ROUND_UP)
    profit = ask*(1-settings.fee_fraction)-lot.price_rub-settings.extra_cost_rub
    margin = profit/lot.price_rub
    if margin < settings.min_margin: return None
    return Opportunity(lot,len(prices),med,ask,profit,margin)
