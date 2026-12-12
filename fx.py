"""Официальный курс Банка России для безопасного расчёта бюджета."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from xml.etree import ElementTree
import httpx

CBR_URL = 'https://www.cbr.ru/scripts/XML_daily.asp'

class RateError(RuntimeError): pass


def parse_cbr_usd(content, now=None):
    now = now or datetime.now(timezone.utc)
    try:
        root = ElementTree.fromstring(content)
        if root.tag != 'ValCurs': raise ValueError('root')
        source_date = datetime.strptime(root.attrib['Date'], '%d.%m.%Y').replace(tzinfo=timezone.utc)
        if source_date < now-timedelta(days=4) or source_date > now+timedelta(days=2):
            raise ValueError('stale source date')
        usd = next(x for x in root.findall('Valute') if x.findtext('CharCode') == 'USD')
        nominal = Decimal(usd.findtext('Nominal').replace(',','.'))
        value = Decimal(usd.findtext('Value').replace(',','.'))
        rate = value/nominal
        if rate <= 0 or rate > 1000: raise ValueError('invalid rate')
        return rate,source_date
    except (ValueError,KeyError,StopIteration,AttributeError,ElementTree.ParseError) as exc:
        raise RateError('invalid_or_stale_cbr_rate') from exc


async def fetch_cbr_usd(transport=None):
    try:
        async with httpx.AsyncClient(timeout=15,transport=transport) as client:
            response=await client.get(CBR_URL)
            response.raise_for_status()
            rate,source_date=parse_cbr_usd(response.content)
            return rate,datetime.now(timezone.utc),source_date
    except httpx.HTTPError as exc:
        raise RateError('cbr_request_failed') from exc
