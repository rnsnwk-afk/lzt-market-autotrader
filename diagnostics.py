"""Проверка интеграций только чтением. Не печатает токены, баланс или сообщения."""
import asyncio
import httpx
from ai import LocalModel
from balance import BalanceError,balance_rub,selected_balance_rub
from categories import permitted_categories
from config import Settings
from fx import RateError,fetch_cbr_usd
from market import Market,MarketError

async def main():
    s=Settings.from_env()
    print('mode:', 'DRY_RUN' if s.dry_run else 'LIVE_BLOCKED')
    if not s.rate_valid:
        try:
            rate,when,source=await fetch_cbr_usd()
            s=s.model_copy(update={'usd_rub':rate,'rate_updated_at':when})
            print('rate: CBR',source.date())
        except RateError:
            print('rate: unavailable')
    else: print('rate: configured and fresh')
    if not s.token:
        print('market: missing token')
    else:
        market=Market(s)
        try:
            for label,func in [('categories',market.categories),('profile',market.profile),('payments',market.payments)]:
                try:
                    data=await func()
                    if label=='categories': print('categories: permitted',len(permitted_categories(data)))
                    elif label=='profile':
                        try:
                            if s.balance_id is not None:
                                balances=await market.balances()
                                available=selected_balance_rub(balances,s.balance_id,
                                    data['user']['currency'],s.usd_rub)
                            else:
                                available=balance_rub(data,s.usd_rub)
                            threshold=s.budget_usd*s.usd_rub
                            label='purchase balance' if s.balance_id is not None else 'balance'
                            print(f'{label}: readable;', 'at least budget' if available>=threshold else 'below budget')
                        except (BalanceError,TypeError): print('balance: unsupported response')
                    else: print('payments: readable')
                except MarketError as exc: print(f'{label}: {exc.code}')
        finally: await market.close()
    if s.ai_backend=='local':
        try:
            LocalModel(s)
            async with httpx.AsyncClient(base_url=s.local_model_url,timeout=3,trust_env=False) as client:
                r=await client.get('/health')
                print('local model:', 'ready' if r.status_code==200 else f'not ready ({r.status_code})')
        except (ValueError,httpx.HTTPError): print('local model: not running')
    elif s.ai_backend=='gemini':
        if not s.gemini_api_key: print('gemini: key not configured')
        elif not s.gemini_api_key.isascii(): print('gemini: key format invalid (non-ASCII)')
        else: print('gemini: key format plausible; API call not tested by diagnostics')
    else: print('AI: factual templates')
    print('live purchases and listings:', 'armed but not executed' if s.live_authorized else 'disabled')

if __name__=='__main__': asyncio.run(main())
