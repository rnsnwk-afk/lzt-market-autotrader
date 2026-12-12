"""Асинхронный клиент подтверждённых методов официального Market API."""
import asyncio
import re
import time
import httpx

class MarketError(RuntimeError):
    def __init__(self, code, detail=None):
        self.code = code
        self.detail = detail
        super().__init__(code)

def _retry_request_error(response):
    """Recognize only the documented safe-to-repeat API instruction."""
    try: payload=response.json()
    except ValueError: return False
    stack=[payload]
    while stack:
        value=stack.pop()
        if isinstance(value,dict): stack.extend(value.values())
        elif isinstance(value,list): stack.extend(value)
        elif isinstance(value,str) and value.strip().lower()=='retry_request': return True
    return False

def _safe_error_detail(response):
    try: payload=response.json()
    except ValueError: return None
    if not isinstance(payload,dict): return None
    def clean(value):
        value=re.sub(r'(?i)(password|token|secret|cookie|session|login|email)\s*[:=]\s*\S+',r'\1=[redacted]',value)
        value=re.sub(r'\b[^\s@]+@[^\s@]+\b','[redacted-email]',value)
        value=re.sub(r'\b[A-Za-z0-9_-]{32,}\b','[redacted]',value)
        return value[:180]
    for key in ('error_code','code','errors','error','message'):
        value=payload.get(key)
        if isinstance(value,str) and 0<len(value)<=500:
            return clean(value)
        if isinstance(value,list):
            for entry in value:
                if isinstance(entry,str) and 0<len(entry)<=500:
                    return clean(entry)
    return None

class Market:
    def __init__(self, settings, transport=None):
        self.settings = settings
        self.client = httpx.AsyncClient(base_url=settings.base_url, timeout=30,
            headers={'Authorization':f'Bearer {settings.token}', 'Accept':'application/json'}, transport=transport)
        self._lock = asyncio.Lock()
        self._last_search = 0.0
        self._last_other = 0.0
        self._attested = False  # Включается только после отдельной проверки интеграции владельца.

    async def close(self):
        await self.client.aclose()

    async def _request(self, method, path, *, params=None, body=None, search=False):
        if not self.settings.token:
            raise MarketError('missing_token')
        if not path.startswith('/') or '://' in path:
            raise MarketError('invalid_path')
        async with self._lock:
            now = time.monotonic()
            delay = 3.1 if search else 0.25
            last = self._last_search if search else self._last_other
            await asyncio.sleep(max(0, delay-(now-last)))
            if search: self._last_search = time.monotonic()
            else: self._last_other = time.monotonic()
        for attempt in range(3 if method == 'GET' else 1):
            try:
                r = await self.client.request(method,path,params=params,json=body)
                if r.status_code == 429 or (r.status_code >= 500 and method == 'GET'):
                    if attempt < 2 and method == 'GET':
                        await asyncio.sleep(min(2**attempt,4))
                        continue
                if r.status_code >= 400:
                    if _retry_request_error(r): raise MarketError('retry_request')
                    detail=_safe_error_detail(r)
                    if r.status_code in (401,403): raise MarketError('authorization_or_permission',detail)
                    raise MarketError(f'http_{r.status_code}',detail)
                data = r.json()
                if not isinstance(data,(dict,list)): raise MarketError('invalid_json_shape')
                return data
            except (httpx.TimeoutException,httpx.TransportError) as exc:
                if method != 'GET': raise MarketError('ambiguous_mutation_result') from exc
                if attempt == 2: raise MarketError('network_failure') from exc
                await asyncio.sleep(min(2**attempt,4))
            except ValueError as exc:
                raise MarketError('invalid_json') from exc
        raise MarketError('request_failed')

    async def categories(self):
        return await self._request('GET','/category')

    async def list_items(self, category, *, pmax_usd=None, after=None):
        if not re.fullmatch(r'[a-z][a-z0-9_-]{1,40}',category):
            raise MarketError('invalid_category')
        params={'currency':'usd'}
        if pmax_usd is not None: params['pmax']=str(pmax_usd)
        if after is not None: params['after']=str(after)
        return await self._request('GET',f'/{category}',params=params,search=True)

    async def item(self, item_id):
        return await self._request('GET',f'/{int(item_id)}',search=True)

    async def profile(self):
        return await self._request('GET','/me')

    async def balances(self):
        return await self._request('GET','/balance/exchange')

    async def payments(self, page=1):
        return await self._request('GET','/user/payments',params={'page':page})

    async def check_account(self,item_id):
        if self.settings.dry_run or not self._attested: raise MarketError('live_operation_blocked')
        return await self._request('POST',f'/{int(item_id)}/check-account')

    async def fast_buy(self,item_id,price,balance_id):
        if self.settings.dry_run or not self._attested: raise MarketError('live_operation_blocked')
        if int(balance_id) <= 0: raise MarketError('invalid_balance_id')
        body={'price':str(price),'balance_id':int(balance_id)}
        for attempt in range(3):
            try: return await self._request('POST',f'/{int(item_id)}/fast-buy',body=body)
            except MarketError as exc:
                # Only the API's explicit retry_request instruction is retried;
                # transport timeouts stay ambiguous and are never repeated.
                if exc.code!='retry_request' or attempt==2: raise
                await asyncio.sleep(0.5*(attempt+1))

    async def fast_sell(self,item_id,price,category_id,title,description,origin='resale',currency='rub'):
        if self.settings.dry_run or not self._attested: raise MarketError('live_operation_blocked')
        body={'resell_item_id':int(item_id),
            'price':str(price),'category_id':int(category_id),'item_origin':origin,'currency':currency,
            'title':title,'description':description}
        for attempt in range(3):
            try: return await self._request('POST','/item/fast-sell',body=body)
            except MarketError as exc:
                if exc.code!='retry_request' or attempt==2: raise
                await asyncio.sleep(0.5*(attempt+1))

    async def edit_price(self,item_id,price):
        if self.settings.dry_run or not self._attested: raise MarketError('live_operation_blocked')
        return await self._request('PUT',f'/{int(item_id)}/edit',body={'price':str(price),'currency':'rub'})
