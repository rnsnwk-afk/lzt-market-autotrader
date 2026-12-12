"""Минимальная Telegram-панель владельца через официальный Bot API."""
import httpx

class TelegramPanel:
    def __init__(self,settings,store):
        self.settings,self.store=settings,store
        self.client=httpx.AsyncClient(base_url=f'https://api.telegram.org/bot{settings.telegram_token}',timeout=25)

    async def close(self): await self.client.aclose()

    def command(self,user_id,text):
        if self.settings.telegram_owner_id is None or int(user_id)!=self.settings.telegram_owner_id:
            return None
        cmd=text.strip().split()[0].split('@')[0] if text.strip() else ''
        if cmd in ('/start','/status'):
            return f"Режим: {'DRY_RUN' if self.settings.dry_run else 'BLOCKED_LIVE'}; пауза: {self.store.setting('paused','false')}; открытых: {self.store.open_count()}"
        if cmd=='/balance':
            return (f'Бюджет: {self.settings.budget_usd} USD; валовые расходы: {self.store.spent()} RUB; '
                    f'занятый капитал: {self.store.capital_used(self.settings.fee_fraction)} RUB')
        if cmd=='/profit':
            return (f"Реализованная прибыль: {self.store.profit(self.settings.fee_fraction)} RUB; "
                    f"симуляции: {self.store.profit(self.settings.fee_fraction,simulated=True)} RUB (не реальные деньги)")
        if cmd=='/inventory':
            rows=self.store.rows("SELECT id,status FROM deals WHERE status IN ('PURCHASED','VERIFYING','VERIFIED','LISTING_PENDING','LISTED','REVIEW_REQUIRED') ORDER BY created_at DESC LIMIT 10")
            return '\n'.join(f"{r['id']}: {r['status']}" for r in rows) or 'Пусто'
        if cmd=='/deals':
            rows=self.store.rows('SELECT id,status FROM deals ORDER BY created_at DESC LIMIT 10')
            return '\n'.join(f"{r['id']}: {r['status']}" for r in rows) or 'Пусто'
        if cmd=='/settings': return f'Маржа: {self.settings.min_margin}; резерв: {self.settings.reserve_fraction}; категорий: {len(self.settings.categories)}'
        if cmd=='/pause':
            self.store.set_setting('paused','true'); return 'Торговля приостановлена'
        if cmd=='/resume':
            self.store.set_setting('paused','false'); return 'Тестовое сканирование возобновлено'
        if cmd=='/errors':
            rows=self.store.rows("SELECT kind,payload FROM events WHERE kind LIKE '%error%' ORDER BY id DESC LIMIT 5")
            return '\n'.join(f"{r['kind']}: {r['payload']}" for r in rows) or 'Ошибок нет'
        if cmd=='/mode': return 'DRY_RUN' if self.settings.dry_run else 'LIVE заблокирован до аттестации'
        return 'Неизвестная команда'

    async def send_owner(self,text):
        if not self.settings.telegram_token or not self.settings.telegram_owner_id: return
        r=await self.client.post('/sendMessage',json={'chat_id':self.settings.telegram_owner_id,'text':text[:1000]})
        r.raise_for_status()

    async def poll_once(self,offset=None):
        if not self.settings.telegram_token: return offset
        r=await self.client.get('/getUpdates',params={'offset':offset,'timeout':20})
        r.raise_for_status()
        for update in r.json().get('result',[]):
            offset=update['update_id']+1
            msg=update.get('message') or {}
            answer=self.command((msg.get('from') or {}).get('id',0),msg.get('text',''))
            if answer:
                await self.client.post('/sendMessage',json={'chat_id':msg['chat']['id'],'text':answer[:4000]})
        return offset
