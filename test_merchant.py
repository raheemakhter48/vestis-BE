"""Offline checks for CSV products, the standalone install flow and webhook reconciliation."""
import asyncio, base64, hashlib, hmac, os, tempfile, time, urllib.parse, json, tomllib
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

os.environ.update(VESTIS_ENV='test',VESTIS_DATABASE_URL='',VESTIS_QUEUE='local')
with tempfile.TemporaryDirectory() as folder:
    os.environ["DRAPE_DB"]=folder+"/tests.sqlite3"
    import app
    from backend.app.integrations.shopify import client as shopify_sync, install as shop_install
    from starlette.requests import Request
    from fastapi import HTTPException
    os.environ.update(SHOPIFY_CLIENT_ID="test",SHOPIFY_CLIENT_SECRET="test-secret",
                      SHOPIFY_APP_URL="https://app.example.org",SHOPIFY_TOKEN_KEY=shop_install.Fernet.generate_key().decode())
    for path in Path("shopify").rglob("*.toml"):
        tomllib.loads(path.read_text("utf-8-sig"))
    domain="example-test.myshopify.com"
    def request(params=None,headers=None):
        async def receive():return {"type":"http.request","body":b'{}'}
        return Request(dict(type="http",method="GET",path="/",scheme="https",
            query_string=urllib.parse.urlencode(params or {}).encode(),
            headers=[(k.encode(),v.encode()) for k,v in (headers or {}).items()]),receive)
    def signed(**params):
        params.update(timestamp=int(time.time()),shop=domain)
        params['hmac']=hmac.digest(b'test-secret',urllib.parse.urlencode(sorted(params.items())).encode(),'sha256').hex()
        return params
    endpoints={r.path:r.endpoint for r in app.app.routes if hasattr(r,'endpoint')}
    with closing(app.connect()) as c,c:
        c.execute("INSERT INTO stores(slug,name) VALUES('test','Local merchant')")
        user=dict(slug="test")
        sample=Path('backend/tests/fixtures/catalog.csv').read_text('utf-8-sig')
        assert app.ingest({'csv':sample},user,c)['imported']==3
        result=app.catalog(c,'test')
        assert len(result)==3 and result[0]['sizes']==['S','M']
        assert result[0]['options']['M']['price']=='4400.00'
        assert result[0]['collections']==['Summer','Ready to wear']
        import csv
        expected = [row["Image Src"] for row in csv.DictReader(sample.splitlines()) if row["Image Src"]]
        assert [url for p in result for url in p['images']] == expected
        assert all(p['image'] == p['images'][0] for p in result)
        public = Path("frontend/public")
        if (public / "sample.csv").is_file():
            assert all((public / url.lstrip("/")).is_file() for url in expected)
        assert not result[0]['links']
        c.commit()
        start=endpoints['/v1/shopify/install']
        callback=endpoints['/v1/shopify/callback']
        target=start(request(signed()),domain,c)
        state=urllib.parse.parse_qs(urllib.parse.urlsplit(target.headers['location']).query)['state'][0]
        params=signed(state=state,code='ok')
        req=request(params,{'cookie':'install_state='+state})
        token=shop_install.cipher().encrypt(json.dumps(dict(access_token='test-token',refresh_token='refresh')).encode())
        with patch.object(shop_install,'exchange',return_value=(token,time.time()+5000)):
            response=callback(req,domain,state,'ok',c)
            assert response.status_code==303
            c.commit()
            try:callback(req,domain,state,'ok',c)
            except HTTPException as exc:assert exc.status_code==403
            else:raise AssertionError("Reusable OAuth state")
        slug=c.execute('SELECT store FROM installs').fetchone()[0]
        c.execute("UPDATE installs SET due=0")
        c.commit()
        def graph(query,params):
            if "query Merchant" in query:
                return {"shop":{"name":"Sample House"},"currentAppInstallation":{"activeSubscriptions":[{"name":"Test", "status":"ACTIVE","test":True}]}}
            if "query AssetTokens" in query:
                return {"shop":{"storefrontAccessTokens":{"nodes":[{"title":"VESTIS brand assets","accessToken":"example"}]}}}
            return dict(shop=dict(currencyCode="PKR"),products=dict(nodes=[dict(id='42',title='Test product',
                handle='sample',description='Test',productType='New Category',
                featuredImage=dict(url='https://cdn.shopify.com/a.jpg'),
                media=dict(nodes=[dict(image=dict(url='https://cdn.shopify.com/b.jpg'))],pageInfo=dict(hasNextPage=False)),
                collections=dict(nodes=[dict(title='Summer')],pageInfo=dict(hasNextPage=False)),
                variants=dict(nodes=[dict(id='gid://shopify/ProductVariant/123',title='XL',availableForSale=True,price='500',inventoryQuantity=4)],
                              pageInfo=dict(hasNextPage=False)))],pageInfo=dict(hasNextPage=False)))
        with patch.object(shopify_sync,'client',return_value=graph), patch('backend.app.integrations.shopify.identity.read_logo',return_value='https://cdn.shopify.com/logo.png'):
            shop_install.process(app.connect,app.sync)
        from backend.app.integrations.shopify.identity import billing
        from backend.app.api.v1.storefront import identity
        assert identity(slug,c)=={"name":"Sample House","logo":"https://cdn.shopify.com/logo.png"}
        assert billing(c,slug)["plans"][0]["status"]=="ACTIVE"
        assert billing(c,"test") is None
        rows=app.catalog(c,slug)
        assert len(rows)==1 and rows[0]['collections']==['Summer'] and len(rows[0]['images'])==2
        assert rows[0]['links']['XL'].endswith('?variant=123')
        assert len(app.catalog(c,'test'))==3
        hook=endpoints['/v1/shopify/webhook']
        hdr={'x-shopify-shop-domain':domain,'x-shopify-topic':'products/update','x-shopify-webhook-id':'delivery'}
        try:asyncio.run(hook(request(headers=hdr),c))
        except HTTPException as exc:assert exc.status_code==401
        else:raise AssertionError('Unsigned webhook')
        hdr['x-shopify-hmac-sha256']=base64.b64encode(hmac.digest(b'test-secret',b'{}','sha256')).decode()
        for _ in range(2):asyncio.run(hook(request(headers=hdr),c))
        assert c.execute("SELECT count(*) FROM deliveries").fetchone()[0]==1
        assert c.execute("SELECT state FROM installs").fetchone()[0]=='queued'
        hdr['x-shopify-topic']='app/uninstalled'
        asyncio.run(hook(request(headers=hdr),c))
        assert not app.catalog(c,slug) and len(app.catalog(c,'test'))==3
        c.commit()
        target=start(request(signed()),domain,c)
        state=urllib.parse.parse_qs(urllib.parse.urlsplit(target.headers["location"]).query)["state"][0]
        req=request(signed(state=state,code="again"),{"cookie":"install_state="+state})
        with patch.object(shop_install,"exchange",return_value=(token,time.time()+5000)):
            callback(req,domain,state,"again",c)
        assert c.execute("SELECT store FROM installs").fetchone()[0]==slug
        hdr.update({"x-shopify-triggered-at":"2020-01-01T00:00:00Z","x-shopify-webhook-id":"old"})
        asyncio.run(hook(request(headers=hdr),c))
        assert c.execute("SELECT count(*) FROM installs").fetchone()[0]==1
        del hdr["x-shopify-triggered-at"]
        hdr["x-shopify-webhook-id"]="remove"
        asyncio.run(hook(request(headers=hdr),c))
        hdr["x-shopify-topic"]="shop/redact"
        asyncio.run(hook(request(headers=hdr),c))
        assert not c.execute("SELECT 1 FROM stores WHERE slug=?",(slug,)).fetchone()
        assert len(app.catalog(c,"test"))==3
print("PASS branding, subscription, reinstall, stale events, erasure")
print("PASS CSV, stock, prices, galleries, OAuth, queued sync, verified webhook, duplicate, isolation, uninstall")

