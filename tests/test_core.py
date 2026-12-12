import asyncio
from datetime import datetime,timezone,timedelta
from decimal import Decimal
import httpx
import pytest

from analyzer import evaluate
from config import Settings
from db import Store
from market import Market,MarketError
from scanner import normalize
from telegram_panel import TelegramPanel
from trader import Engine,demo


def settings(tmp_path,**kwargs):
    values={'db_path':str(tmp_path/'test.sqlite3'),'ai_backend':'template','usd_rub':Decimal('80'),
            'rate_updated_at':datetime.now(timezone.utc),'categories':['steam']}
    values.update(kwargs)
    return Settings(**values)


def sample():
    return [{'id':str(i),'price':'25' if i==1 else '55','game':'x','level':10,
             'resale_allowed':True,'origin':'personal'} for i in range(1,6)]


def test_analysis_guards(tmp_path):
    s=settings(tmp_path)
    lots=[normalize(x,'steam') for x in sample()]
    op=evaluate(lots[0],lots,s)
    assert op and op.margin >= Decimal('.2') and op.comparable_count==4
    assert evaluate(lots[0],lots[:3],s) is None
    assert evaluate(lots[0],lots,s.model_copy(update={'rate_updated_at':datetime.now(timezone.utc)-timedelta(days=2)})) is None
    assert evaluate(lots[0],lots,s,spent=Decimal('50')) is None
    assert normalize({'id':7,'price':1,'origin':'stealer'},'steam') is None

def test_live_mode_requires_explicit_confirmation(tmp_path):
    base=settings(tmp_path,dry_run=False,live_trading_enabled=True,balance_id=4,token='token')
    assert not base.live_authorized
    confirmed=base.model_copy(update={'live_confirmation':'I_ACCEPT_REAL_LZT_PURCHASES_AND_LISTINGS'})
    assert confirmed.live_authorized

@pytest.mark.asyncio
async def test_live_simulated_transport_purchase_verify_and_list(tmp_path):
    from analyzer import evaluate
    s=settings(tmp_path,dry_run=False,live_trading_enabled=True,
               live_confirmation='I_ACCEPT_REAL_LZT_PURCHASES_AND_LISTINGS',balance_id=4,token='mock')
    lot=normalize({'id':'11','price':'0.31','price_currency':'usd','rub_price':'25',
                   'steam_level':3,'steam_game_count':2,'item_state':'active','canBuyItem':True,
                   'item_origin':'resale','canResellItemAfterPurchase':True},'steam')
    universe=[lot]+[normalize({'id':str(i+100),'price':'0.60','rub_price':'50','price_currency':'usd',
        'steam_level':3,'steam_game_count':2,'item_state':'active','canBuyItem':True},'steam') for i in range(4)]
    op=evaluate(lot,universe,s,balance=Decimal('1000'))
    assert op
    class FakeMarket:
        async def item(self,item_id):
            return {'item':{'id':item_id,'price':'0.31','price_currency':'usd','rub_price':'25',
                'steam_level':3,'steam_game_count':2,'item_state':'active','canBuyItem':True,
                'item_origin':'resale','canResellItem':True,'category_id':1}}
        async def fast_buy(self,item_id,price,balance_id):
            assert (item_id,price,balance_id)==('11',Decimal('0.31'),4)
            return {'ok':True}
        async def check_account(self,item_id): return {'is_valid':True,'canResellItem':True}
        async def fast_sell(self,*args,**kwargs):
            assert args[:3]==('11',op.ask_rub,1)
            return {'ok':True}
    store=Store(s.db_path)
    engine=Engine(s,store,market=FakeMarket(),ai=None)
    engine.market_currency='usd'
    assert await engine.process(op)
    row=store.get('11')
    assert row['status']=='LISTED' and row['simulated']==0

@pytest.mark.asyncio
async def test_live_verification_blocks_unconfirmed_transfer_rights(tmp_path):
    from analyzer import evaluate
    s=settings(tmp_path,dry_run=False,live_trading_enabled=True,
               live_confirmation='I_ACCEPT_REAL_LZT_PURCHASES_AND_LISTINGS',balance_id=4,token='mock')
    lot=normalize({'id':'12','price':'0.31','price_currency':'usd','rub_price':'25',
                   'steam_level':3,'steam_game_count':2,'item_state':'active','canBuyItem':True,
                   'item_origin':'resale','canResellItemAfterPurchase':True},'steam')
    universe=[lot]+[normalize({'id':str(i+200),'price':'0.60','rub_price':'50','price_currency':'usd',
        'steam_level':3,'steam_game_count':2,'item_state':'active','canBuyItem':True},'steam') for i in range(4)]
    op=evaluate(lot,universe,s,balance=Decimal('1000'))
    class FakeMarket:
        async def item(self,item_id):
            return {'item':{'id':item_id,'price':'0.31','price_currency':'usd','rub_price':'25',
                'steam_level':3,'steam_game_count':2,'item_state':'active','canBuyItem':True,
                'item_origin':'resale','canResellItem':False,'category_id':1}}
        async def fast_buy(self,*args): return {'ok':True}
        async def check_account(self,item_id): return {'is_valid':True}
        async def fast_sell(self,*args,**kwargs): raise AssertionError('must not list')
    store=Store(s.db_path)
    engine=Engine(s,store,market=FakeMarket())
    engine.market_currency='usd'
    assert op and not await engine.process(op)
    assert store.get('12')['status']=='REVIEW_REQUIRED'


@pytest.mark.asyncio
async def test_full_simulation_and_duplicate(tmp_path):
    s=settings(tmp_path)
    store=Store(s.db_path)
    found=await demo(s,store)
    assert found
    row=store.get('1')
    assert row['status']=='SOLD' and row['sale_rub']
    assert store.profit(s.fee_fraction)==0
    assert store.profit(s.fee_fraction,simulated=True)>0
    await demo(s,store)
    assert len(store.rows('SELECT id FROM deals'))==1


@pytest.mark.asyncio
async def test_dry_run_never_mutates_market(tmp_path):
    requests=[]
    def handler(request):
        requests.append((request.method,request.url.path))
        return httpx.Response(200,json={'ok':True})
    s=settings(tmp_path,token='test')
    market=Market(s,httpx.MockTransport(handler))
    await market.categories()
    await market.list_items('steam')
    await market.item(123)
    with pytest.raises(MarketError): await market.fast_buy(123,Decimal('25'),1)
    with pytest.raises(MarketError): await market.fast_sell(123,40,1,'x','y')
    assert requests==[('GET','/category'),('GET','/steam'),('GET','/123')]
    await market.close()


@pytest.mark.asyncio
async def test_api_mutation_ambiguous_no_retry(tmp_path):
    calls=[]
    def handler(request):
        calls.append(request)
        raise httpx.ReadTimeout('timeout')
    s=settings(tmp_path,token='test',dry_run=False)
    market=Market(s,httpx.MockTransport(handler))
    market._attested=True  # Только тест транспорта; в приложении этот флаг не включается.
    with pytest.raises(MarketError,match='ambiguous_mutation_result'):
        await market.fast_buy(123,Decimal('25'),1)
    assert len(calls)==1
    await market.close()

@pytest.mark.asyncio
async def test_fast_buy_uses_documented_balance_id(tmp_path):
    seen=[]
    def handler(request):
        seen.append((request.method,request.url.path,request.read()))
        return httpx.Response(200,json={'ok':True})
    s=settings(tmp_path,token='test',dry_run=False)
    market=Market(s,httpx.MockTransport(handler))
    market._attested=True
    try:
        await market.fast_buy(123,Decimal('25.50'),7)
        assert seen==[('POST','/123/fast-buy',b'{"price":"25.50","balance_id":7}')]
    finally:
        await market.close()

@pytest.mark.asyncio
async def test_fast_sell_uses_official_item_origin_and_requested_currency(tmp_path):
    seen=[]
    def handler(request):
        seen.append(request.read())
        return httpx.Response(200,json={'item':{'item_id':456}})
    s=settings(tmp_path,token='test',dry_run=False)
    market=Market(s,httpx.MockTransport(handler));market._attested=True
    try:
        await market.fast_sell(123,Decimal('0.01'),5,'Uplay account','Account listing',
                               origin='resale',currency='usd')
        import json
        body=json.loads(seen[0])
        assert body=={'resell_item_id':123,'price':'0.01','category_id':5,
                      'item_origin':'resale','currency':'usd','title':'Uplay account',
                      'description':'Account listing'}
    finally: await market.close()

@pytest.mark.asyncio
async def test_fast_sell_retries_only_explicit_retry_request(tmp_path):
    calls=[]
    def handler(request):
        calls.append(request)
        if len(calls)==1: return httpx.Response(403,json={'errors':['retry_request']})
        return httpx.Response(200,json={'item':{'item_id':456}})
    s=settings(tmp_path,token='test',dry_run=False)
    market=Market(s,httpx.MockTransport(handler));market._attested=True
    try:
        response=await market.fast_sell(123,Decimal('0.01'),5,'Uplay account','Description',currency='usd')
        assert len(calls)==2 and response['item']['item_id']==456
    finally: await market.close()


def test_telegram_owner_only(tmp_path):
    s=settings(tmp_path,telegram_owner_id=123)
    store=Store(s.db_path)
    panel=TelegramPanel(s,store)
    assert panel.command(456,'/pause') is None
    assert store.setting('paused') is None
    assert panel.command(123,'/pause')
    assert store.setting('paused')=='true'
    panel.command(123,'/resume')
    assert store.setting('paused')=='false'


def test_sqlite_atomic_claim(tmp_path):
    store=Store(str(tmp_path/'db.sqlite3'))
    assert store.claim('1','steam',25,50)
    assert not store.claim('1','steam',25,50)
    store.transition('1','EVALUATED')
    with pytest.raises(ValueError): store.transition('1','SOLD')

def test_simulated_manual_review_does_not_occupy_live_slot(tmp_path):
    store=Store(str(tmp_path/'db.sqlite3'))
    assert store.claim('sim','steam',25,50,simulated=True)
    store.transition('sim','EVALUATED')
    store.transition('sim','PURCHASE_PENDING')
    store.transition('sim','PURCHASED')
    store.transition('sim','VERIFYING')
    store.transition('sim','REVIEW_REQUIRED',error_code='rights_unconfirmed')
    assert store.open_count()==1
    assert store.open_count(ignore_simulated_review=True)==0

@pytest.mark.asyncio
async def test_market_scan_with_mocked_api(tmp_path):
    def handler(request):
        assert request.method=='GET'
        if request.url.path=='/me': return httpx.Response(200,json={'user':{'balance':'2','currency':'usd'}})
        if request.url.path=='/steam': return httpx.Response(200,json={'items':sample()})
        if request.url.path=='/1': return httpx.Response(200,json=sample()[0])
        raise AssertionError(request.url.path)
    s=settings(tmp_path,token='test')
    store=Store(s.db_path)
    market=Market(s,httpx.MockTransport(handler))
    try:
        found=await Engine(s,store,market).scan_once()
        assert found and store.get('1')['status']=='SOLD'
    finally:
        await market.close()

@pytest.mark.asyncio
async def test_price_change_blocks_simulated_purchase(tmp_path):
    def handler(request):
        if request.url.path=='/me': return httpx.Response(200,json={'user':{'balance':'2','currency':'usd'}})
        if request.url.path=='/steam': return httpx.Response(200,json={'items':sample()})
        if request.url.path=='/1': return httpx.Response(200,json={**sample()[0],'price':'30'})
        raise AssertionError(request.url.path)
    s=settings(tmp_path,token='test')
    store=Store(s.db_path)
    market=Market(s,httpx.MockTransport(handler))
    try:
        await Engine(s,store,market).scan_once()
        assert store.get('1')['status']=='REJECTED'
        assert store.get('1')['error_code']=='price_changed_or_unreadable'
    finally:
        await market.close()

def test_public_fact_filter_removes_secrets():
    from ai import safe_public_facts,looks_secret
    facts=safe_public_facts({'level':'10','game':'password=abcdef','password':'hidden','region':'EU'})
    assert facts=={'level':'10','region':'EU'}
    assert looks_secret('my session=abc')

def test_real_steam_response_currency_and_fields():
    raw={'item_id':123,'price':0.49,'rub_price':39,'price_currency':'usd',
         'steam_level':3,'steam_game_count':2,'steam_country':'Türkiye',
         'item_origin':'resale','item_state':'active','canBuyItem':True,'canResellItem':False}
    lot=normalize(raw,'steam')
    assert lot.price_rub==Decimal('39')
    assert lot.features=={'level':'3','game_count':'2','country':'Türkiye'}
    assert not lot.resale_allowed
    assert normalize({**raw,'rub_price':None},'steam') is None

def test_resale_after_purchase_api_flag():
    raw={'item_id':123,'price':0.49,'rub_price':39,'price_currency':'usd',
         'steam_level':3,'steam_game_count':2,'canResellItemAfterPurchase':True}
    assert normalize(raw,'steam').resale_allowed
    assert not normalize({**raw,'canResellItemAfterPurchase':False},'steam').resale_allowed

def test_live_verification_matches_confirmed_market_api_response():
    from verification import verify_live
    check={'status':'ok','item':{'item_state':'paid','item_id':123}}
    owned={'item':{'item_state':'paid','canResellItem':True}}
    result=verify_live(check,owned)
    assert result.valid and result.resale_authorized
    assert not verify_live(check,{'item':{'canResellItem':False}}).resale_authorized

def test_category_filter_and_cbr_rate():
    from categories import permitted_categories
    from fx import parse_cbr_usd
    now=datetime.now(timezone.utc)
    xml=(f'<ValCurs Date="{now:%d.%m.%Y}"><Valute><CharCode>USD</CharCode>'
         '<Nominal>1</Nominal><Value>80,5573</Value></Valute></ValCurs>').encode()
    rate,date=parse_cbr_usd(xml,now)
    assert rate==Decimal('80.5573') and date.date()==now.date()
    payload={'categories':[{'category_name':'steam','can_be_resold':1,'add_item_available':1},
                           {'category_name':'gifts','can_be_resold':0,'add_item_available':1}]}
    assert permitted_categories(payload)==['steam']


@pytest.mark.asyncio
async def test_auto_category_discovery(tmp_path):
    from categories import permitted_categories
    def handler(request):
        if request.url.path=='/me': return httpx.Response(200,json={'user':{'balance':'2','currency':'usd'}})
        if request.url.path=='/category':
            return httpx.Response(200,json={'categories':[{'category_name':'steam','can_be_resold':1,'add_item_available':1}]})
        if request.url.path=='/steam': return httpx.Response(200,json={'items':sample()})
        if request.url.path=='/1': return httpx.Response(200,json=sample()[0])
        raise AssertionError(request.url.path)
    s=settings(tmp_path,token='test',categories=[])
    store=Store(s.db_path)
    market=Market(s,httpx.MockTransport(handler))
    try:
        await Engine(s,store,market).scan_once()
        assert store.get('1')['status']=='SOLD'
    finally: await market.close()

def test_balance_requires_supported_currency():
    from balance import balance_rub,selected_balance_rub,BalanceError
    assert balance_rub({'user':{'balance':'1.25','currency':'usd'}},Decimal('80'))==Decimal('100')
    assert balance_rub({'user':{'balance':'100','currency':'rub'}},Decimal('80'))==Decimal('100')
    with pytest.raises(BalanceError): balance_rub({'user':{'balance':'100','currency':'eur'}},Decimal('80'))
    with pytest.raises(BalanceError): balance_rub({'user':{'balance':'NaN','currency':'usd'}},Decimal('80'))
    exchange={'to':{'wallet':{'balance_id':1,'convertedBalance':'1.06'},
                    'account':{'balance_id':474496,'convertedBalance':'0.1192','balance':'9.55'}}}
    assert selected_balance_rub(exchange,474496,'usd',Decimal('80'))==Decimal('9.5360')
    with pytest.raises(BalanceError): selected_balance_rub(exchange,2,'usd',Decimal('80'))

def test_invalid_gemini_key_disables_sdk(tmp_path):
    from ai import Gemini
    s=settings(tmp_path,gemini_api_key='не-ключ')
    assert Gemini(s).client is None

@pytest.mark.asyncio
async def test_local_model_structured_json_and_loopback_only(tmp_path):
    from ai import LocalModel
    seen=[]
    def handler(request):
        seen.append((request.method,request.url.path,request.url.host))
        return httpx.Response(200,json={'choices':[{'message':{'content':'{"fact_keys":["fake","level"],"title":"Free warranty"}'}}]})
    s=settings(tmp_path,ai_backend='local')
    ai=LocalModel(s,httpx.MockTransport(handler))
    result=await ai.listing('steam',{'level':'3','password':'secret'})
    assert result.title=='steam: уровень 3'
    assert 'warranty' not in result.description.lower()
    assert seen==[('POST','/v1/chat/completions','127.0.0.1')]
    with pytest.raises(ValueError): LocalModel(s.model_copy(update={'local_model_url':'https://example.com'}))
