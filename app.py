"""Compatibility entry point. Application code lives under backend/app."""
import os
import backend
import uvicorn
from fastapi import HTTPException
from backend.app.main import app
from backend.app.core.config import ROOT,options
from backend.app.integrations.shopify import install as shop_install, client as shopify_sync
from backend.app.services import catalog_data
DB=options.db
from backend.app.core.database import connect, database
from backend.app.core.security import digest, password, owner, admin
from backend.app.middleware.http import guard
from backend.app.repositories.products import catalog, save
from backend.app.schemas.input import Product, Credentials
from backend.app.services.sync import sync
from backend.app.api.v1.auth import auth
from backend.app.api.v1.merchant import settings, track, dashboard, topup
from backend.app.api.v1.operations import overview, toggle
from backend.app.api.v1.products import edit, delete, ingest
from backend.app.api.v1.storefront import active_store, browse, products, style_photo

if __name__=="__main__":
    uvicorn.run(app,host="127.0.0.1",port=int(os.getenv('DRAPE_PORT','8061')))


