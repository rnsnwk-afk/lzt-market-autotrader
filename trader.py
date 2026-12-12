"""Основной цикл. Реальные денежные операции закрыты до отдельной интеграционной аттестации."""
import argparse
import asyncio
import logging
from datetime import datetime,timezone
from decimal import Decimal

from ai import create_ai
from analyzer import evaluate
from balance import BalanceError,balance_rub,selected_balance_rub
from categories import permitted_categories
from config import Settings
from db import Store
from logging_setup import setup_logging
from market import Market,MarketError
from fx import RateError,fetch_cbr_usd
from resale import simulated_sale_price
from scanner import extract_items,normalize
from verification import verify_dry_run
from telegram_panel import TelegramPanel

log = logging.getLogger('trader')

class Engine:
    def __init__(self,settings,store,market=None,ai=None,notifier=None):
        self.settings,self.store,self.market = settings,store,market
        self.ai = ai or create_ai(settings)
        self.notifier = notifier
        self._trade_lock = asyncio.Lock()
        self.market_currency = None

    @staticmethod
    def _item_payload(payload):
        if not isinstance(payload,dict): return {}
        item=payload.get('item',payload)
        return item if isinstance(item,dict) else {}

    async def _live_process(self,op,raw_item):
        lot=op.lot
        # API purchase price is in the account currency. The scanner searches USD,
        # and the profile must agree before the native amount can be used safely.
        try:
            native_price=Decimal(str(raw_item['price']))
            native_currency=str(raw_item['price_currency']).lower()
            if (not native_price.is_finite() or native_price<=0 or
                    native_currency != self.market_currency):
                raise ValueError('currency_or_price_unconfirmed')
        except (KeyError,TypeError,ValueError,ArithmeticError):
            self.store.transition(lot.id,'REVIEW_REQUIRED',error_code='native_price_unconfirmed')
            await self.notify(f'Лот {lot.id}: валюта цены не подтверждена, покупка отменена')
            return False
        if not self.settings.live_authorized or not self.market:
            self.store.transition(lot.id,'REVIEW_REQUIRED',error_code='live_not_authorized')
            return False
        try:
            purchase=await self.market.fast_buy(lot.id,native_price,self.settings.balance_id)
        except MarketError as exc:
            # Mutations are never retried. A timeout/server error can still mean
            # the purchase completed, so keep the lot claimed for reconciliation.
            state='REVIEW_REQUIRED' if exc.code in ('ambiguous_mutation_result',) or exc.code.startswith('http_5') else 'FAILED'
            self.store.transition(lot.id,state,error_code=exc.code)
            if state=='REVIEW_REQUIRED':
                self.store.set_setting('paused','true')
                await self.notify(f'Покупка лота {lot.id}: результат неоднозначен, торговля остановлена для сверки')
            return False
        self.store.transition(lot.id,'PURCHASED')
        self.store.transition(lot.id,'VERIFYING')
        try:
            check=await self.market.check_account(lot.id)
            owned=self._item_payload(await self.market.item(lot.id))
        except MarketError as exc:
            self.store.transition(lot.id,'REVIEW_REQUIRED',error_code=f'verification_{exc.code}')
            self.store.set_setting('paused','true')
            await self.notify(f'Лот {lot.id} куплен, автоматическая проверка не завершена. Торговля остановлена')
            return False
        from verification import verify_live
        verification=verify_live(check,owned)
        if not verification.valid or not verification.resale_authorized:
            self.store.transition(lot.id,'REVIEW_REQUIRED',error_code=verification.reason)
            await self.notify(f'Лот {lot.id} куплен; проверка/право перепродажи требуют ручного подтверждения')
            return False
        self.store.transition(lot.id,'VERIFIED')
        try:
            category_id=int(owned['category_id'])
            listing=await self.ai.listing(lot.category,lot.features)
            self.store.transition(lot.id,'LISTING_PENDING',details=listing.model_dump_json())
            result=await self.market.fast_sell(lot.id,op.ask_rub,category_id,listing.title,
                                               listing.description,origin='resale')
            # Store no raw API payload: it may contain account credentials.
            self.store.transition(lot.id,'LISTED')
            self.store.event('listing_created',lot.id)
            return True
        except (KeyError,TypeError,ValueError,MarketError) as exc:
            code=exc.code if isinstance(exc,MarketError) else 'listing_fields_unconfirmed'
            self.store.transition(lot.id,'REVIEW_REQUIRED',error_code=code)
            if isinstance(exc,MarketError) and (exc.code=='ambiguous_mutation_result' or exc.code.startswith('http_5')):
                self.store.set_setting('paused','true')
            await self.notify(f'Лот {lot.id} проверен, но публикация не подтверждена; требуется ручная проверка')
            return False

    async def notify(self,text):
        if self.notifier:
            try: await self.notifier(text)
            except Exception: self.store.event('notification_failed')

    async def process(self,op):
        lot = op.lot
        async with self._trade_lock:
            if (self.store.setting('paused','false') == 'true' or
                    self.store.open_count(ignore_simulated_review=self.settings.dry_run) >= self.settings.max_open_deals):
                return False
            if not self.store.claim(lot.id,lot.category,lot.price_rub,op.ask_rub,simulated=self.settings.dry_run): return False
            self.store.transition(lot.id,'EVALUATED')
            raw_fresh={}
            if self.market and lot.id.isdigit():
                try:
                    fresh = await self.market.item(lot.id)
                    raw_fresh=self._item_payload(fresh)
                    current = normalize(raw_fresh,lot.category)
                    if not current or current.price_rub != lot.price_rub:
                        self.store.transition(lot.id,'REJECTED',error_code='price_changed_or_unreadable')
                        return False
                except MarketError as exc:
                    self.store.transition(lot.id,'REJECTED',error_code=exc.code)
                    return False
            self.store.transition(lot.id,'PURCHASE_PENDING')
            if not self.settings.dry_run:
                return await self._live_process(op,raw_fresh)
            self.store.transition(lot.id,'PURCHASED')
            self.store.transition(lot.id,'VERIFYING')
            verification = verify_dry_run(lot)
            if not verification.valid or not verification.resale_authorized:
                self.store.transition(lot.id,'REVIEW_REQUIRED',error_code=verification.reason)
                await self.notify(f'Лот {lot.id}: требуется ручная проверка')
                return False
            self.store.transition(lot.id,'VERIFIED')
            listing = await self.ai.listing(lot.category,lot.features)
            self.store.transition(lot.id,'LISTING_PENDING',details=listing.model_dump_json())
            self.store.transition(lot.id,'LISTED')
            self.store.transition(lot.id,'SOLD',sale=simulated_sale_price(op))
            log.info('simulated_deal_sold')
            return True

    async def scan_once(self,synthetic=None):
        if not self.settings.rate_valid:
            try:
                rate,fetched,source_date=await fetch_cbr_usd()
                self.settings=self.settings.model_copy(update={'usd_rub':rate,'rate_updated_at':fetched})
                self.store.event('fx_rate',f'CBR {source_date.date()}')
            except RateError as exc:
                self.store.event('scan_skipped',exc.args[0])
                return []
        if self.store.setting('paused','false') == 'true': return []
        opportunities=[]
        available_balance=None
        if synthetic is None and self.market:
            try:
                profile=await self.market.profile()
                self.market_currency=str(profile['user']['currency']).lower()
                if self.settings.balance_id is not None:
                    balances=await self.market.balances()
                    available_balance=selected_balance_rub(
                        balances,self.settings.balance_id,self.market_currency,self.settings.usd_rub)
                else:
                    available_balance=balance_rub(profile,self.settings.usd_rub)
            except (MarketError,BalanceError) as exc:
                self.store.event('scan_skipped','balance_unavailable')
                if isinstance(exc,MarketError) and exc.code=='authorization_or_permission':
                    self.store.set_setting('paused','true')
                return []
        categories = sorted(set(self.settings.categories))
        if synthetic is not None: categories = sorted(synthetic)
        elif not categories and self.market:
            try: categories=permitted_categories(await self.market.categories())
            except MarketError as exc:
                self.store.event('market_error',exc.code)
                return []
            if not categories:
                self.store.event('scan_skipped','no_permitted_categories')
                return []
        for category in categories:
            if synthetic is None:
                if self.market is None: continue
                try:
                    payload = await self.market.list_items(category)
                    broad_lots = [x for raw in extract_items(payload)[:100]
                                  if (x:=normalize(raw,category)) is not None]
                except MarketError as exc:
                    self.store.event('market_error',exc.code)
                    if exc.code in ('authorization_or_permission','ambiguous_mutation_result'):
                        self.store.set_setting('paused','true')
                    continue
                candidates={lot.id:lot for lot in broad_lots}
                cap_usd=self.settings.budget_usd*min(self.settings.max_item_fraction,
                                                     1-self.settings.reserve_fraction)
                cursor=None
                for _ in range(self.settings.max_cheap_pages):
                    try:
                        cheap=await self.market.list_items(category,pmax_usd=cap_usd,after=cursor)
                    except MarketError as exc:
                        self.store.event('market_error',exc.code)
                        if exc.code=='authorization_or_permission': self.store.set_setting('paused','true')
                        break
                    for raw in extract_items(cheap)[:100]:
                        if (lot:=normalize(raw,category)) is not None: candidates[lot.id]=lot
                    cursor=cheap.get('nextCursor') if isinstance(cheap,dict) else None
                    if not cursor or not cheap.get('hasNextPage'): break
            else:
                broad_lots=[x for raw in synthetic[category][:100]
                            if (x:=normalize(raw,category)) is not None]
                candidates={lot.id:lot for lot in broad_lots}
            spent = self.store.capital_used(self.settings.fee_fraction)
            for lot in candidates.values():
                if self.store.get(lot.id): continue
                op=evaluate(lot,broad_lots,self.settings,spent=spent,balance=available_balance)
                if op: opportunities.append(op)
        opportunities.sort(key=lambda x:x.margin,reverse=True)
        for op in opportunities:
            if await self.process(op): break
        return opportunities

async def demo(settings,store):
    # Отдельный показательный набор, чтобы увидеть весь цикл без API и денег.
    data={'demo':[{'id':str(i),'price':'25' if i==1 else '55','title':'Демо',
                   'resale_allowed':True,'game':'example','level':10,'origin':'personal'} for i in range(1,6)]}
    engine=Engine(settings,store)
    found=await engine.scan_once(data)
    return found

async def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('command',nargs='?',choices=['demo','once','run'],default='once')
    args=parser.parse_args()
    setup_logging()
    settings=Settings.from_env()
    store=Store(settings.db_path)
    if args.command=='demo':
        if not settings.dry_run:
            raise SystemExit('demo is available only with DRY_RUN=true')
        if not settings.rate_valid:
            settings=settings.model_copy(update={'usd_rub':Decimal('80'),
                'rate_updated_at':datetime.now(timezone.utc)})
        found=await demo(settings,store)
        print(f'DRY RUN: {len(found)} opportunities; simulated deals in {settings.db_path}')
        return
    if not settings.dry_run and not settings.live_authorized:
        raise SystemExit('LIVE blocked: require DRY_RUN=false, LIVE_TRADING_ENABLED=true, exact LIVE_CONFIRMATION, token and LZT_BALANCE_ID')
    if settings.live_authorized and store.simulated_count():
        raise SystemExit('LIVE blocked: use a new empty DB_PATH for real trades; this database contains simulated deals')
    market=Market(settings) if settings.token else None
    if market and settings.live_authorized:
        market._attested=True
    panel=TelegramPanel(settings,store) if settings.telegram_token and settings.telegram_owner_id else None
    try:
        engine=Engine(settings,store,market,notifier=panel.send_owner if panel else None)
        async def poll_panel():
            offset=None
            while True:
                try: offset=await panel.poll_once(offset)
                except Exception: store.event('telegram_error','poll_failed')
                await asyncio.sleep(2)
        panel_task=asyncio.create_task(poll_panel()) if panel and args.command=='run' else None
        while True:
            opportunities=await engine.scan_once()
            if args.command=='once':
                resale_ok=sum(1 for op in opportunities if op.lot.resale_allowed)
                print(f"Сканирование завершено: возможностей={len(opportunities)}, "
                      f"с флагом перепродажи={resale_ok}, режим={'DRY_RUN' if settings.dry_run else 'LIVE'}, "
                      f"открытых сделок={store.open_count()}")
                break
            await asyncio.sleep(settings.scan_interval)
    finally:
        if panel_task:
            panel_task.cancel()
            try: await panel_task
            except asyncio.CancelledError: pass
        if panel: await panel.close()
        if market: await market.close()

if __name__=='__main__': asyncio.run(main())
