import os,tempfile
from unittest.mock import patch
from contextlib import closing

os.environ.update(VESTIS_ENV='test',VESTIS_DATABASE_URL='',VESTIS_QUEUE='local')
with tempfile.TemporaryDirectory() as folder:
    os.environ['DRAPE_DB']=folder+'/test.sqlite3'
    import app
    from backend.app.integrations.shopify import client as shopify_sync
    def reply(query,args):
        after=args['after']
        if query==shopify_sync.PRODUCTS:
            return dict(products=dict(nodes=[dict(id='1',handle='a',title='Rose',productType='Kurta')] if not after else [dict(id='2',handle='b',title='Blue',productType='Dress')],pageInfo=dict(hasNextPage=not after,endCursor='next')))
        return dict(product=dict(variants=dict(nodes=[dict(title='S' if not after else 'L',id='gid://shopify/ProductVariant/'+('2' if after else '1'),availableForSale=args['id']=='1')],pageInfo=dict(hasNextPage=not after,endCursor='next'))))
    with closing(app.connect()) as c,c:
        c.execute("INSERT INTO stores(slug,domain,email) VALUES('merchant','test.myshopify.com','test@example.org')")
        c.commit()
        u=c.execute("SELECT * FROM stores WHERE slug='merchant'").fetchone()
        try: app.sync(u,c)
        except app.HTTPException as err: assert err.status_code==409
        else: raise AssertionError('Unlinked shop must not sync')
        c.execute("INSERT INTO stores(slug,domain,email) VALUES('second','second.myshopify.com','second@example.org')")
        for slug in ['merchant','second']:
            c.execute("INSERT INTO installs(store,domain,revision) SELECT slug,domain,slug FROM stores WHERE slug=?",(slug,))
        c.commit()
        def job(slug):
            return c.execute("SELECT s.slug,i.* FROM installs i JOIN stores s ON s.slug=i.store WHERE s.slug=?",(slug,)).fetchone()
        u=job('merchant')
        other=job('second')
        with patch.object(app.shop_install,'access',side_effect=lambda conn,row:row['store']+'-token'),patch.object(shopify_sync,'client',return_value=reply) as client:
            try: app.sync(dict(u,domain=other['domain']),c)
            except app.HTTPException as err: assert err.status_code==409
            else: raise AssertionError('Wrong domain accepted')
            client.assert_not_called()
            app.sync(other,c)
            c.commit()
            client.assert_called_once_with('second.myshopify.com','second-token')
            second=app.catalog(c,'second')
            assert second[0]['links']['L']=='https://second.myshopify.com/products/a?variant=2'
            assert app.sync(u,c)['imported']==1
            c.commit()
            client.assert_called_with('test.myshopify.com','merchant-token')
            items=app.catalog(c,'merchant')
            assert items[0]['id']!=second[0]['id']
            assert items[0]['links']['L']=='https://test.myshopify.com/products/a?variant=2'
            assert len(app.catalog(c,'demo'))==6
            with patch.object(shopify_sync,'client',side_effect=OSError):
                try: app.sync(u,c)
                except app.HTTPException as err: assert err.status_code==502
                else: raise AssertionError()
                assert app.catalog(c,'merchant')==items
            with patch.object(shopify_sync,'read_catalog',return_value=[]):
                app.sync(u,c)
                assert not app.catalog(c,'merchant')
                assert app.catalog(c,'second')==second
            c.commit()
            from backend.app.services.sync import recover_product
            jean = dict(id='1', handle='5-pocket-jean', title='5 Pocket Jean',
                        productType='Jeans', status='ACTIVE', onlineStoreUrl='https://test.myshopify.com/products/5-pocket-jean')
            def preview(query, args):
                if 'productByIdentifier' in query:
                    assert args == {'handle': jean['handle']}
                    return dict(productByIdentifier=jean)
                return reply(query, args)
            with patch.object(shopify_sync, 'client', return_value=preview):
                with patch.dict(jean, status='DRAFT'):
                    assert not recover_product(c,'merchant',jean['handle'])
                with patch.dict(jean, onlineStoreUrl=None):
                    assert not recover_product(c,'merchant',jean['handle'])
                recovered, = recover_product(c,'merchant',jean['handle'])
                assert recovered['handle']==jean['handle'] and recovered['sizes']==['S','L']
                assert app.catalog(c,'second')==second
                c.execute('UPDATE products SET enabled=0 WHERE id=?',(recovered['id'],))
                assert not recover_product(c,'merchant',jean['handle'])
    print('PASS mock sync, pagination, availability, isolation, failure and reconciliation')

