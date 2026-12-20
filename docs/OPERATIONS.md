# Batch and partner workflows

In Batches select a manifest and the matching files, review the validated rows, then submit. JPEG and PNG paths are relative to the selection. Use folder paths for duplicate basenames. UTF-8 CSV supports up to 50 rows. For a deliberate partial failure, select only front.png and back.png with this manifest.

```csv
product_key,name,images
A,Chips,front.png|back.png
B,Missing,missing.png
```

Each valid product gets a separate analysis. Cancel queued rows or retry failed processing. Fix rejected mappings in a new submission. One in-app notice represents batch completion. The CSV export summarizes the rows.

## Sandbox

Create a token in Partners with prelisting, status and report scopes. Store the displayed secret privately as TOKEN. Use permitted synthetic photos only. The request below runs entirely against your local demo.

```sh
curl -H "Authorization: Bearer $TOKEN" -H 'Idempotency-Key: example-001' \
  -F 'listing={"name":"Chips","quantity":"0.13","unit":"kg","mrp":"40"}' \
  -F mode=demo -F permitted=yes -F images=@samples/front.png -F images=@samples/back.png \
  http://127.0.0.1:3000/api/v1/prelisting
```

Use the returned id at GET /api/v1/submissions/{id} and /api/v1/submissions/{id}/report with the same bearer token. The seller comparison should identify a quantity discrepancy. Standard submission uses POST /api/v1/submissions and the submit scope. Replays with identical content return the previous job. Changed content under the same key returns 409. Missing or revoked credentials return 401, inadequate scope returns 403 and exhausted quota returns 429. No listings are modified.

Analytics counts completed analyses including revisions, excluding complaints. Scope is restricted by owner or assignment. Maintainers see suppressed aggregates. Each checkpoint has its own denominator. State selection is optional. The schematic grid suppresses small groups with REGION_MIN_COUNT, default 5. Do not treat these synthetic results as enforcement data or share them publicly.
