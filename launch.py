"""Run the Next.js studio and reuse an existing local VESTIS API when available."""
from pathlib import Path
import json
import os
import subprocess
import sys
from urllib.request import urlopen
from urllib.error import URLError

root = Path(__file__).resolve().parent
frontend = root / 'frontend'
if not (frontend / '.next/BUILD_ID').exists():
    raise SystemExit('Run npm.cmd run build in frontend first.')

port = int(os.environ.get('DRAPE_PORT', '8061'))
api = f'http://127.0.0.1:{port}'
backend = None
try:
    with urlopen(api + '/openapi.json', timeout=3) as response:
        if json.load(response)['info']['title'] != 'VESTIS pilot':
            raise SystemExit('Another service is using the API port.')
except URLError:
    backend = subprocess.Popen([sys.executable, str(root/'start.py')], cwd=root)

try:
    result = subprocess.run(['node', 'node_modules/next/dist/bin/next', 'start', '-H', '127.0.0.1', '-p', '3000'],
                            cwd=frontend, env=dict(os.environ, DRAPE_API=api, VESTIS_ENV=os.getenv("VESTIS_ENV","local")))
    sys.exit(result.returncode)
finally:
    if backend:
        backend.terminate()
        backend.wait()


