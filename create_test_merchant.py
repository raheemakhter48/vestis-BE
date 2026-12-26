"""Create a local CSV test account once. No server or network access required."""
import secrets
from pathlib import Path
from contextlib import closing
from backend.app.core.config import options
if not options.internal or options.postgres_url:
    raise SystemExit('Test merchants require local SQLite')
import app

email='merchant@drape.test'
slug='csv-test'
path=Path(__file__).with_name('.merchant-login')
with closing(app.connect()) as c,c:
    if path.exists() or c.execute('SELECT 1 FROM stores WHERE email=? OR slug=?',(email,slug)).fetchone():
        raise SystemExit('Test login or matching store already exists. No credentials replaced.')
    password=secrets.token_urlsafe(18)
    salt=secrets.token_hex(16)
    c.execute('INSERT INTO stores(slug,name,email,pass) VALUES(?,?,?,?)',
        (slug,'Test Merchant',email,salt+app.password(password,salt)))
    with path.open('x',encoding='utf8') as file:
        file.write(f'Email: {email}\nPassword: {password}\n')
print('Created CSV test merchant and .merchant-login')

