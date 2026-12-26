from contextlib import closing

SCHEMA = """
CREATE TABLE IF NOT EXISTS private_objects(oid TEXT PRIMARY KEY, tenant TEXT NOT NULL,session_id TEXT NOT NULL, expires REAL NOT NULL);
CREATE INDEX IF NOT EXISTS private_expiration ON private_objects(expires);
CREATE TABLE IF NOT EXISTS shop_profiles(domain TEXT PRIMARY KEY, store TEXT UNIQUE NOT NULL REFERENCES stores(slug) ON DELETE CASCADE,
 installed REAL NOT NULL, removed REAL, logo TEXT, plans TEXT);
CREATE INDEX IF NOT EXISTS catalog_page ON products(store,enabled,id);
CREATE INDEX IF NOT EXISTS catalog_category ON products(store,enabled,category);
CREATE INDEX IF NOT EXISTS merchant_page ON products(store,id);
CREATE INDEX IF NOT EXISTS events_summary ON events(store,product,kind);
CREATE TABLE IF NOT EXISTS product_details(product INTEGER PRIMARY KEY, metadata TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS product_cleanup AFTER DELETE ON products BEGIN
 DELETE FROM product_details WHERE product=OLD.id;
 DELETE FROM imported WHERE product=OLD.id;
END;
CREATE TABLE IF NOT EXISTS installs(domain TEXT PRIMARY KEY, store TEXT UNIQUE, secret BLOB, expires INTEGER,
 revision TEXT, due INTEGER, state TEXT, attempts INTEGER DEFAULT 0, synced INTEGER);
CREATE TABLE IF NOT EXISTS oauth(state TEXT PRIMARY KEY, store TEXT, domain TEXT, expires INTEGER);
CREATE TABLE IF NOT EXISTS deliveries(id TEXT PRIMARY KEY, received INTEGER);
"""


def initialize(connect):
    with closing(connect()) as c, c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS stores(slug TEXT PRIMARY KEY, name TEXT, email TEXT UNIQUE, pass TEXT, domain TEXT DEFAULT '', active INTEGER DEFAULT 1);
        CREATE TABLE IF NOT EXISTS operator_audit(id INTEGER PRIMARY KEY,actor TEXT,action TEXT,store TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, store TEXT, expires INTEGER);
        CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY AUTOINCREMENT, store TEXT, handle TEXT, name TEXT, category TEXT, color TEXT, variants TEXT, enabled INTEGER, UNIQUE(store,handle));
        CREATE TABLE IF NOT EXISTS events(store TEXT, product INTEGER, kind TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS ledger(store TEXT, ref TEXT, amount INTEGER, created TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(store,ref));
        CREATE TABLE IF NOT EXISTS attempts(email TEXT, stamp INTEGER);
        CREATE TABLE IF NOT EXISTS imported(product INTEGER PRIMARY KEY, image TEXT);
        """)
        c.executescript(SCHEMA)
        c.execute(
            "INSERT OR IGNORE INTO shop_profiles(domain,store,installed) SELECT domain,store,0 FROM installs"
        )
        c.execute(
            "INSERT OR IGNORE INTO stores(slug,name) VALUES('demo','Sample collection')"
        )
        for i, (name, kind, color) in enumerate(
            [
                ("Meher", "Kurta", "#88384a"),
                ("Sahil", "Shirt", "#235852"),
                ("Noor", "Dress", "#b68139"),
                ("Neel", "Kurta", "#344867"),
                ("Gul", "Dress", "#ac6762"),
                ("Zari", "Bridal", "#683448"),
            ]
        ):
            c.execute(
                "INSERT OR IGNORE INTO products VALUES(?,?,?,?,?,?,?,?)",
                (
                    i,
                    "demo",
                    name.lower(),
                    name,
                    kind,
                    color,
                    '{"S":"","M":"","L":""}',
                    i != 5,
                ),
            )
