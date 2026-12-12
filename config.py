"""Настройки без небезопасных значений по умолчанию."""
import json
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Literal
from dotenv import load_dotenv
from pydantic import BaseModel, Field, model_validator

load_dotenv()

class Settings(BaseModel):
    base_url: str = 'https://api.lzt.market'
    token: str = ''
    dry_run: bool = True
    live_trading_enabled: bool = False
    live_confirmation: str = ''
    balance_id: int | None = Field(default=None, gt=0)
    budget_usd: Decimal = Decimal('1')
    usd_rub: Decimal | None = None
    rate_updated_at: datetime | None = None
    reserve_fraction: Decimal = Field(default=Decimal('0.2'), ge=0, lt=1)
    max_item_fraction: Decimal = Field(default=Decimal('0.8'), gt=0, le=1)
    min_margin: Decimal = Field(default=Decimal('0.2'), ge=0)
    fee_fraction: Decimal = Field(default=Decimal('0.05'), ge=0, lt=1)
    extra_cost_rub: Decimal = Field(default=Decimal('0'), ge=0)
    max_open_deals: int = Field(default=1, ge=1)
    min_comparables: int = Field(default=3, ge=3)
    categories: list[str] = Field(default_factory=list)
    scan_interval: int = Field(default=180, ge=30)
    max_cheap_pages: int = Field(default=2, ge=1, le=3)
    db_path: str = 'trader.sqlite3'
    ai_backend: Literal['local','gemini','template'] = 'local'
    local_model_url: str = 'http://127.0.0.1:9931'
    local_model_name: str = 'local-model'
    ai_max_calls: int = Field(default=30, ge=0)
    gemini_api_key: str = ''
    gemini_model: str = 'gemini-2.5-flash'
    gemini_max_calls: int = Field(default=30, ge=0)
    telegram_token: str = ''
    telegram_owner_id: int | None = None

    @model_validator(mode='after')
    def validate_budget(self):
        if self.budget_usd <= 0 or (self.usd_rub is not None and self.usd_rub <= 0):
            raise ValueError('Budget and exchange rate must be positive')
        return self

    @property
    def rate_valid(self):
        stamp = self.rate_updated_at
        return bool(self.usd_rub and stamp and stamp.tzinfo and
                    timedelta(0) <= datetime.now(timezone.utc) - stamp.astimezone(timezone.utc) < timedelta(hours=24))

    @property
    def live_authorized(self):
        return (not self.dry_run and self.live_trading_enabled and
                self.live_confirmation == 'I_ACCEPT_REAL_LZT_PURCHASES_AND_LISTINGS' and
                bool(self.token) and self.balance_id is not None)

    @classmethod
    def from_env(cls):
        e = os.environ
        return cls(base_url=e.get('LZT_BASE_URL', 'https://api.lzt.market'), token=e.get('LZT_TOKEN', ''),
                   dry_run=e.get('DRY_RUN', 'true').lower() == 'true',
                   live_trading_enabled=e.get('LIVE_TRADING_ENABLED','false').lower()=='true',
                   live_confirmation=e.get('LIVE_CONFIRMATION',''), balance_id=e.get('LZT_BALANCE_ID') or None,
                   budget_usd=e.get('BUDGET_USD', '1'),
                   usd_rub=e.get('USD_RUB') or None, rate_updated_at=e.get('RATE_UPDATED_AT') or None,
                   reserve_fraction=e.get('RESERVE_FRACTION', '0.2'), max_item_fraction=e.get('MAX_ITEM_FRACTION', '0.8'),
                   min_margin=e.get('MIN_MARGIN', '0.2'), fee_fraction=e.get('FEE_FRACTION', '0.05'),
                   extra_cost_rub=e.get('EXTRA_COST_RUB', '0'), max_open_deals=e.get('MAX_OPEN_DEALS', '1'),
                   min_comparables=e.get('MIN_COMPARABLES', '3'), categories=json.loads(e.get('CATEGORIES', '[]')),
                   scan_interval=e.get('SCAN_INTERVAL', '180'),
                   max_cheap_pages=e.get('MAX_CHEAP_PAGES', '2'), db_path=e.get('DB_PATH', 'trader.sqlite3'),
                   ai_backend=e.get('AI_BACKEND', 'local'),
                   local_model_url=e.get('LOCAL_MODEL_URL', 'http://127.0.0.1:9931'),
                   local_model_name=e.get('LOCAL_MODEL_NAME', 'local-model'),
                   ai_max_calls=e.get('AI_MAX_CALLS',e.get('GEMINI_MAX_CALLS', '30')),
                   gemini_api_key=e.get('GEMINI_API_KEY', ''), gemini_model=e.get('GEMINI_MODEL', 'gemini-2.5-flash'),
                   gemini_max_calls=e.get('GEMINI_MAX_CALLS', '30'), telegram_token=e.get('TELEGRAM_BOT_TOKEN', ''),
                   telegram_owner_id=e.get('TELEGRAM_OWNER_ID') or None)
