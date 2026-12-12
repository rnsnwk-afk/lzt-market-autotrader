"""Нормализация только публичных полей; секреты в результат не попадают."""
from decimal import Decimal, InvalidOperation
from pydantic import BaseModel, Field

class Lot(BaseModel):
    id: str
    category: str
    price_rub: Decimal = Field(gt=0)
    title: str = ''
    origin: str = ''
    features: dict[str,str] = Field(default_factory=dict)
    resale_allowed: bool = False

PUBLIC_FEATURES = ('game','level','rank','region','country','registration_year','email_type','hours_played')
STEAM_FEATURES = {'steam_level':'level','steam_game_count':'game_count','steam_country':'country'}
GENERIC_SUFFIXES = ('country','region','level','game_count','rank','followers','friends','balance')
BLOCKED_ORIGINS = {'brute','phishing','stealer','dummy'}

def normalize(raw,category):
    if not isinstance(raw,dict): return None
    try:
        identifier = raw.get('item_id',raw.get('id'))
        price = raw.get('rub_price',raw.get('price_rub'))
        if price is None and raw.get('price_currency','rub') == 'rub':
            price = raw.get('price')
        if not identifier or price is None: return None
        if raw.get('item_state','active') != 'active' or raw.get('canBuyItem',True) is False:
            return None
        origin = str(raw.get('item_origin',raw.get('origin',''))).lower()
        if origin in BLOCKED_ORIGINS: return None
        features = {k:str(raw[k])[:80] for k in PUBLIC_FEATURES if raw.get(k) is not None}
        if category == 'steam':
            features.update({target:str(raw[source])[:80] for source,target in STEAM_FEATURES.items()
                             if raw.get(source) is not None})
        else:
            for suffix in GENERIC_SUFFIXES:
                key=f'{category}_{suffix}'
                if raw.get(key) is not None:
                    features[suffix]=str(raw[key])[:80]
        return Lot(id=str(identifier),category=category,price_rub=Decimal(str(price)),
                   title=str(raw.get('title',''))[:120],origin=origin,features=features,
                   resale_allowed=(raw.get('resale_allowed') is True or
                                   raw.get('canResellItemAfterPurchase') is True or
                                   raw.get('canResellItem') is True))
    except (ValueError,InvalidOperation):
        return None

def extract_items(payload):
    if isinstance(payload,list): return payload
    if isinstance(payload,dict):
        for key in ('items','accounts','list'):
            value = payload.get(key)
            if isinstance(value,list): return value
            if isinstance(value,dict): return list(value.values())
    return []
