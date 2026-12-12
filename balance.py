"""Консервативное чтение доступного баланса из профиля Market."""
from decimal import Decimal, InvalidOperation

class BalanceError(ValueError): pass


def balance_rub(profile, usd_rub):
    try:
        user=profile['user']
        amount=Decimal(str(user['balance']))
        currency=str(user['currency']).lower()
        if amount < 0 or not amount.is_finite(): raise ValueError('negative or nonfinite')
        if currency == 'rub': return amount
        if currency == 'usd': return amount*usd_rub
        raise ValueError('unsupported currency')
    except (KeyError,TypeError,InvalidOperation,ValueError) as exc:
        raise BalanceError('balance_unavailable_or_unsupported') from exc


def selected_balance_rub(balances, balance_id, currency, usd_rub):
    """Read the configured spending balance from GET /balance/exchange.

    The API provides convertedBalance in the profile currency alongside each
    balance. We require an exact ID match; falling back to the wallet could
    make the scanner approve a purchase the selected balance cannot fund.
    """
    try:
        target=balances['to']
        records=target.values() if isinstance(target,dict) else target
        record=next(row for row in records if isinstance(row,dict) and
                    str(row.get('balance_id'))==str(balance_id))
        amount=Decimal(str(record['convertedBalance']))
        currency=str(currency).lower()
        if amount < 0 or not amount.is_finite(): raise ValueError('invalid balance')
        if currency=='rub': return amount
        if currency=='usd': return amount*usd_rub
        raise ValueError('unsupported currency')
    except (KeyError,TypeError,StopIteration,InvalidOperation,ValueError) as exc:
        raise BalanceError('selected_balance_unavailable_or_unsupported') from exc
