from urllib.request import urlopen
from urllib.error import HTTPError
import json
def get(path):
    return urlopen("http://127.0.0.1:8061"+path,timeout=5).read()
assert "/v1/stores/{brand}/browse" in json.loads(get("/openapi.json"))["paths"]
rows=json.loads(get("/v1/stores/demo/products"))
assert len(rows)==6 and sum(bool(p["route"]) for p in rows)==5
try:
    get("/v1/stores/unknown/products")
except HTTPError as e:
    assert e.code==404
else:
    raise AssertionError("unknown store")
print("API schema, catalog, eligibility and unknown store passed")

