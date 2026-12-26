import os
from dotenv import load_dotenv
from google.cloud import discoveryengine_v1 as discoveryengine

load_dotenv("birdStoreAgent/.env", override=True)

client = discoveryengine.SearchServiceClient()
serving_config = (
    f"projects/{os.environ['DATASTORE_PROJECT_ID']}/locations/global/"
    f"collections/default_collection/dataStores/{os.environ['DATASTORE_DATASTORE_ID']}/"
    f"servingConfigs/default_config"
)

for q in ["", "bird", "boutique", "care", "policy", "refund"]:
    results = list(client.search({"serving_config": serving_config, "query": q, "page_size": 3}))
    print(f"q={q!r} -> count={len(results)}")
    for r in results:
        print("  doc.id:", r.document.id, "keys:", list(r.document.derived_struct_data.keys()))
