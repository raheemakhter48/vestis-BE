import os,secrets
if not os.getenv('DRAPE_ADMIN_KEY'):
    os.environ['DRAPE_ADMIN_KEY']=secrets.token_urlsafe(32)
    from pathlib import Path
    Path(__file__).with_name('.admin-key').write_text(os.environ['DRAPE_ADMIN_KEY'])
    print('Temporary local admin key saved in .admin-key',flush=True)
from app import app,uvicorn
uvicorn.run(app,host='127.0.0.1',port=int(os.getenv('DRAPE_PORT','8061')))


