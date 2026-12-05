# ML Models — Training Dataset Identity Rejection

**Date:** 2026-12-05  
**Branch:** `main`  
**Observed request ID:** `ds_96988a771ed28e9e1a2d7a87`

## Symptom

Clicking **Train Model** on `/dashboard/ml-models` returned:

```
DatasetIdentityError field=dataset_id expected='registered row'
actual='missing' dataset_id='ds_96988a771ed28e9e1a2d7a87'
```

The request was rejected synchronously by the ML dataset gate before a training background task was scheduled. This is an identity/registry failure, not evidence that model fitting started and failed.

## Root cause established from repository source

1. `dashboard/src/lib/training-dataset.ts` hard-coded `ds_96988a771ed28e9e1a2d7a87`.
2. `docs/DATASET_T6.json` records a different build output: `ds_2873c9c9c4f6c5bdc68ca862` (99,762 rows, feature schema hash `5787defa98ed99e0`).
3. `migrations/p0_registry_migration.py` knows the T6 dataset ID and a second 40-feature ID; it does not list the hard-coded dashboard ID.
4. `scripts/build_training_dataset.py` writes rows to `training_dataset`; it does not create an approved `dataset_registry` row.
5. `services/nexus_ml/dataset_gate.py` requires a matching registry row with `dataset_status='approved'`, valid approval identity and timestamp, matching content hash, schema, symbol/timeframe and split bounds.
6. `services/nexus_ml/traders_api.py` invokes this gate before adding the training background task. The reported `expected='registered row' actual='missing'` is raised by the registry SELECT, before status changes to training.

The current runtime database and its contents cannot be inferred from GitHub documentation. The T6 ID must not be substituted blindly: it also needs a matching, approved row in the exact database selected by `shared.training_paths.training_db_path()`.

## Code change

- Added `GET /api/traders/datasets/approved` in nexus-ml. It reads the configured training database in read-only mode and returns only rows with approved status and approval evidence.
- Added the corresponding gateway proxy route `GET /api/ml/traders/datasets/approved`.
- Removed the hard-coded dataset ID from the ML Models page's training request. The page now discovers approved XAUUSD/M5 datasets, offers a selector when more than one exists, and disables Train Model if no approved dataset is available.
- Added tests for approved-only filtering and missing-registry behavior.

The existing strict `POST /train` gate remains unchanged. Discovery does not grant approval or bypass content/schema verification.

## Required local recovery

1. Update the local checkout only after the fix is ready and the branch head is confirmed.
2. Restart/rebuild the API, nexus-ml and dashboard processes so the new endpoint and page are loaded.
3. Refresh `/dashboard/ml-models`. If there is no approved dataset, the page will now say so and keep training disabled rather than submitting a stale ID.
4. Inspect the actual local training database using the read-only registry diagnostic procedure. Register the exact existing dataset using `migrations/approve_dataset.py --action register` only after its build parameters, row count, split bounds and content hash have been confirmed. Then approve it explicitly with the authorized owner identity.
5. Refresh the approved-dataset selector. The training POST still rechecks the complete dataset identity before scheduling any training.

Do not manually insert an approval row, invent an owner identity, change the ID in the frontend to a guessed value, or rebuild/delete the dataset as a first response.

## Verification status

- Source changes and tests are committed to `main`.
- No local API/database access was available in this repository-only session.
- Pytest, TypeScript build, service restart, endpoint integration, actual database registry state and a training run have **not** been verified here.
- No model was trained and no production/champion model was changed by this fix.

### Read-only local diagnostic

After updating the local checkout, run:

```bat
.venv\\Scripts\\python.exe scripts\\inspect_training_registry.py
```

The script uses the same `training_db_path()` resolver as the gate, opens DuckDB read-only, and reports each existing dataset ID, row/split counts, time bounds, feature hash, and registry/approval state. Share its output before registering or approving anything. It does not modify the database.
