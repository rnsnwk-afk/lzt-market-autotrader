"""SQLite WAL, миграция старой схемы и атомарная защита от повторных сделок."""
import sqlite3
from contextlib import contextmanager
from decimal import Decimal

STATES = ('DISCOVERED','EVALUATED','PURCHASE_PENDING','PURCHASED','VERIFYING','VERIFIED',
          'LISTING_PENDING','LISTED','SOLD','REJECTED','FAILED','REVIEW_REQUIRED','REFUNDED')
TRANSITIONS = {
    'DISCOVERED': {'EVALUATED','REJECTED'}, 'EVALUATED': {'PURCHASE_PENDING','REJECTED'},
    'PURCHASE_PENDING': {'PURCHASED','REVIEW_REQUIRED','FAILED'},
    'PURCHASED': {'VERIFYING','REVIEW_REQUIRED'}, 'VERIFYING': {'VERIFIED','REVIEW_REQUIRED','FAILED'},
    'VERIFIED': {'LISTING_PENDING','REVIEW_REQUIRED'},
    'LISTING_PENDING': {'LISTED','REVIEW_REQUIRED','FAILED'}, 'LISTED': {'SOLD','REVIEW_REQUIRED'},
    'REVIEW_REQUIRED': {'VERIFIED','REFUNDED','FAILED'},
}

class Store:
    def __init__(self, path='trader.sqlite3'):
        self.path = path
        self.init()

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA journal_mode=WAL')
        db.execute('PRAGMA busy_timeout=30000')
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def init(self):
        with self.connection() as db:
            db.executescript('''
            CREATE TABLE IF NOT EXISTS schema_migrations(version INTEGER PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS deals(id TEXT PRIMARY KEY, category TEXT NOT NULL,
              buy_rub TEXT NOT NULL, target_rub TEXT NOT NULL, status TEXT NOT NULL,
              details TEXT DEFAULT '', created_at TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS messages(id TEXT PRIMARY KEY, chat_id TEXT, reply TEXT,
              status TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT,
              kind TEXT, payload TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
            ''')
            cols = {r['name'] for r in db.execute('PRAGMA table_info(deals)')}
            for name, typ in [('sale_rub','TEXT'),('updated_at','TEXT'),('error_code','TEXT'),
                              ('simulated','INTEGER NOT NULL DEFAULT 1')]:
                if name not in cols:
                    db.execute(f'ALTER TABLE deals ADD COLUMN {name} {typ}')
            db.execute('INSERT OR IGNORE INTO schema_migrations(version) VALUES(1)')

    def claim(self, item_id, category, buy, target, *, simulated=True):
        with self.connection() as db:
            cursor = db.execute('INSERT OR IGNORE INTO deals(id,category,buy_rub,target_rub,status,simulated) VALUES(?,?,?,?,?,?)',
                                (str(item_id),category,str(buy),str(target),'DISCOVERED',int(simulated)))
            return cursor.rowcount == 1

    def transition(self, item_id, to, *, details=None, sale=None, error_code=None):
        if to not in STATES:
            raise ValueError('Unknown state')
        with self.connection() as db:
            row = db.execute('SELECT status FROM deals WHERE id=?',(str(item_id),)).fetchone()
            if not row or to not in TRANSITIONS.get(row['status'], set()):
                raise ValueError('Invalid deal transition')
            db.execute('UPDATE deals SET status=?, details=COALESCE(?,details), sale_rub=COALESCE(?,sale_rub), '
                       'error_code=COALESCE(?,error_code), updated_at=CURRENT_TIMESTAMP WHERE id=?',
                       (to,details,str(sale) if sale is not None else None,error_code,str(item_id)))

    def event(self, kind, payload=''):
        # Callers supply codes and IDs only; never raw API responses or credentials.
        with self.connection() as db:
            db.execute('INSERT INTO events(kind,payload) VALUES(?,?)',(kind,str(payload)[:200]))

    def get(self, item_id):
        with self.connection() as db:
            row = db.execute('SELECT * FROM deals WHERE id=?',(str(item_id),)).fetchone()
            return dict(row) if row else None

    def rows(self, sql, args=()):
        with self.connection() as db:
            return [dict(r) for r in db.execute(sql,args).fetchall()]

    def open_count(self, *, ignore_simulated_review=False):
        clause = " AND NOT (simulated=1 AND status='REVIEW_REQUIRED')" if ignore_simulated_review else ''
        return self.rows("SELECT count(*) n FROM deals WHERE status NOT IN ('SOLD','REJECTED','FAILED','REFUNDED')"+clause)[0]['n']

    def simulated_count(self):
        return self.rows('SELECT count(*) n FROM deals WHERE simulated=1')[0]['n']

    def spent(self):
        rows = self.rows("SELECT buy_rub FROM deals WHERE status NOT IN ('DISCOVERED','EVALUATED','REJECTED','FAILED')")
        return sum((Decimal(r['buy_rub']) for r in rows), Decimal(0))

    def capital_used(self, fee_fraction=Decimal('0')):
        rows = self.rows("SELECT buy_rub,sale_rub,status FROM deals WHERE status NOT IN ('DISCOVERED','EVALUATED','REJECTED','FAILED')")
        return sum((Decimal(r['buy_rub']) - (Decimal(r['sale_rub'])*(1-fee_fraction)
                    if r['status']=='SOLD' and r['sale_rub'] else Decimal(0)) for r in rows),Decimal(0))

    def profit(self, fee_fraction=Decimal('0'), *, simulated=False):
        rows = self.rows("SELECT buy_rub,sale_rub FROM deals WHERE status='SOLD' AND simulated=?",(int(simulated),))
        return sum((Decimal(r['sale_rub'])*(1-fee_fraction)-Decimal(r['buy_rub']) for r in rows),Decimal(0))

    def setting(self, key, default=None):
        rows = self.rows('SELECT value FROM settings WHERE key=?',(key,))
        return rows[0]['value'] if rows else default

    def set_setting(self, key, value):
        with self.connection() as db:
            db.execute('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',
                       (key,str(value)))

    def claim_message(self, message_id, chat_id):
        with self.connection() as db:
            return db.execute("INSERT OR IGNORE INTO messages(id,chat_id,reply,status) VALUES(?,?,?,'PENDING')",
                              (str(message_id),str(chat_id),'')).rowcount == 1

    def update_message(self, message_id, reply, status):
        with self.connection() as db:
            db.execute('UPDATE messages SET reply=?,status=? WHERE id=?',(reply,status,str(message_id)))
