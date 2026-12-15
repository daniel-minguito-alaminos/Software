# Backend
Server code of BizPartnerCheck: REST API, API token handling, connections to the external services and storage of saved Checks.

## Partner identifiers (BIZ-50)

| Source | Required partner input | Normalisation and lookup rule |
| --- | --- | --- |
| VIES | `vat_number` | Uppercase and remove whitespace. Require a two-letter country prefix and an alphanumeric identifier. Austrian UIDs use `ATU` and eight digits. The service checks whether the VAT registration is valid. [European Commission](https://europa.eu/youreurope/business/finance-and-tax/vat/check-vat-number-vies/index_en.htm) |
| BMF | At least one of Austrian `vat_number`, `firmenbuch_number` or `company_name` | Compare supported identifiers exactly. The name is used to find possible matches. [BMF list](https://www.bmf.gv.at/themen/betrugsbekaempfung/liste-scheinunternehmen.html) |
| HFU | Austrian `vat_number` | Use the normalised Austrian UID as the contractor identifier. Set the authorised caller's UID separately in `HFU_CALLER_UID`. [ÖGK service documentation](https://www.sozialversicherung.gv.at/cdscontent/load?contentid=10008.731907&version=1701784688) |
| Firmenbuch | `firmenbuch_number` | Strip surrounding whitespace and lowercase the suffix. Accept one to six digits followed by a letter. Preserve leading zeros in the value and treat the padded and unpadded forms as the same number during identity comparison. [Austrian Judiciary](https://edikte.justiz.gv.at/edikte/ex/edparm3.nsf/hb/oz_fn) |
| GISA V2 | `gisa_number` or `firmenbuch_number` | A GISA number identifies one licence and takes precedence when both fields are supplied. A Firmenbuch number searches the company’s licences. [GISA interface](https://www.bmwet.gv.at/Themen/Unternehmen/GISA_Gewerbeinformationssystem/GISA_Schnittstelle.html) |

Validate the full request with `PartnerCheckInput` before calling any adapter. Invalid fields are identified by the Pydantic validation errors. For a valid request, `missing_source_inputs()` supplies `missing_input` results with `details.missing_fields` for the sources to skip. Sources absent from that mapping can still run. For example, a non-Austrian VAT number can be sent to VIES while HFU reports missing input for its Austrian lookup.

Pass a candidate record's identifiers to `resolve_source_identity()` before reusing or merging them. Reuse is allowed when a supplied stable identifier agrees and no supplied stable identifier conflicts. An `identity_mismatch` reports the conflicting fields. Name-only candidates are `ambiguous_identity` and records without shared evidence are `unverified_identity`. Only a `verified` result provides identifiers for reuse.

## Combined partner check (BIZ-51)

Send `POST /checks` with an organisation API token in the `Authorization: Bearer` header. The API validates the request and runs eligible source lookups in parallel. The response includes a UUID, completion status, an overall result and one entry per source. Missing source inputs and failed lookups keep the check partial. The existing VAT-only routes remain available.

Set `CHECK_VIES_TIMEOUT_SECONDS`, `CHECK_BMF_TIMEOUT_SECONDS`, `CHECK_HFU_TIMEOUT_SECONDS`, `CHECK_FIRMENBUCH_TIMEOUT_SECONDS` or `CHECK_GISA_TIMEOUT_SECONDS` in `backend/.env` to set the elapsed time limit for the corresponding lookup. Each defaults to 10 seconds and accepts a positive number.

VIES and BMF use their live sources. HFU uses its live source when the caller UID is configured. Firmenbuch and GISA V2 each use their live source when their API key is configured. Eligible sources without an adapter report `adapter_not_configured`. `POST /checks` returns the combined result immediately. Saved results and retrieval by UUID are covered by BIZ-52.

Adapters that claim to have identified a company record can pass its identifiers in `details.matched_identifiers`. The service checks that claim before accepting the result. Name-based candidates can be reported with their source-specific findings, such as `possible_match` for BMF, without claiming a matched record.

## BMF company list (BIZ-46)

The adapter downloads the [official BMF CSV](https://service.bmf.gv.at/service/allg/lsu/__Gen_Csv.asp) over HTTPS. The export is public and the adapter uses no credentials. It reads `Name`, `UID-Nr.`, `Firmenbuch-Nr` and the optional publication date. Other fields, including date of birth and the UR identifier, are outside this lookup. The live retrieval on 30 November 2026 returned HTTP 200 and 1,730 records. It used Windows-1252 encoding, `~` delimiters and a `Stand:` footer. The parser also accepts UTF-8 exports.

An exact supported identifier with no conflicting identifier gives `confirmed_match`. Name-only matches and candidates with conflicting identifiers give `possible_match`. Name comparison ignores case, punctuation and common legal suffixes. Similar names with at least eight characters and a similarity score of 0.9 or higher can also be candidates. `no_match` describes the result in the retrieved list. An unavailable or malformed export gives `unavailable`. The UTC retrieval time is returned as `details.dataset_retrieved_at`. BIZ-46 downloads on demand and BIZ-39 covers a separate import and refresh workflow.

## HFU membership (BIZ-47)

The adapter uses the [ÖGK SOAP v3 contract](https://www.sozialversicherung.gv.at/cdscontent/load?contentid=10008.731907&version=1701784688) and defaults to the official HTTPS production endpoint. In `backend/.env`, set `HFU_CALLER_UID` once to the Austrian UID that your team is authorised to use for HFU queries. Every lookup sends this caller UID as `uidAuftraggeber` and takes `uidAuftragnehmer` from the partner VAT number in that request. To select the official test service, set `HFU_URL=https://www.sozialversicherung.at/agh-ws-tt/DienstgeberAbfrageWS_3_0`. The response detail `source_url` records which endpoint was used.

The request uses the Austrian calendar date in `stichtag`. The operation wrapper uses the service namespace, with unqualified child elements as shown in the request sample and accepted by the test service. The request has no `SOAPAction` header.

The result is `listed` if either ÖGK membership flag is `J` and `not_listed` if both are explicitly `N`. A request without an Austrian partner UID gives `missing_input` for HFU. Malformed supplied identifiers are rejected by the existing request validation. Missing caller configuration, provider errors, timeouts and unverifiable responses give `unavailable`. The API returns the partner UID, reference date, membership flags and the UTC lookup time. The v3 response has no provider timestamp field. The manual check shows HFU in the result and in saved check details.

The [official ÖGK test endpoint](https://www.sozialversicherung.at/agh-ws-tt/DienstgeberAbfrageWS_3_0) accepted the published caller UID `ATU12345678` and reference date `2014-07-01`. Both lookups returned HTTP 200. The partner UID `ATU12345675` returned employer `N` and sole proprietor `J`, and `ATU12345678` returned `N` for both flags. The live production lookup requires the authorised caller UID, and these test identifiers are for the ÖGK test endpoint.

## Saved multi-source checks (BIZ-52)

`POST /checks` saves the original inputs, overall outcome and every source result in one transaction. That includes findings, lookup timestamps, structured errors and evidence for partial checks. Its response still supplies the check UUID and results. Use the same organisation bearer token with `GET /checks/{check_id}` to read the stored record, including the original inputs and the combined completion time. Retrieval performs no source lookups. A missing or invalid token receives `401`. Unknown UUIDs and checks belonging to another organisation receive `404`.

The migration adds `combined_partner_checks` and `combined_partner_check_sources`. Each check belongs to an organisation. Deleting a combined check also deletes its source rows and their evidence through the foreign key's `ON DELETE CASCADE`. Existing manual checks continue to use their integer IDs in `GET /partner-checks/{check_id}` and remain available in the manual check history.

From the `backend` directory, point `DATABASE_URL` at a test PostgreSQL database and run:

```text
python -m alembic current
python -m alembic upgrade head
```

Revision `0004_combined_partner_checks` follows `c41e7e4ac528`. The migration verification test uses an isolated schema and a database account with permission to create it. Set `BIZ52_TEST_DATABASE_URL` to a test PostgreSQL connection URL, then run:

```text
python -m pytest tests/test_saved_combined_checks.py -q
```

The PostgreSQL test upgrades from the previous revision with a VIES record already present, repeats the upgrade, saves and reloads a result with five simulated sources, verifies cascading deletion and rolls back before reapplying the migration. To roll back the application, switch to the previous backend revision. If the schema must also be rolled back, back up the database first and run `python -m alembic downgrade c41e7e4ac528`. The schema downgrade drops the two new tables and their saved combined results. Restore the backup to recover those records.

## GISA V2 business licences (BIZ-49)

Set `GISA_API_KEY` in `backend/.env` and restart the backend. Request the credential from the [GISA V2 key issuance portal](https://www.gisa.gv.at/sst-Neuausstellung). The key goes into the SOAP request sent by the backend. The application API bearer token authorises `POST /checks` separately.

Send `{"firmenbuch_number": "34160k"}` to search for licences held by PORR Bau GmbH via `SearchPersonJur`. The adapter verifies the holder's Firmenbuch number and retrieves details using `GetGewerbeV2`. For a known licence, send `{"gisa_number": "24028585", "firmenbuch_number": "34160k"}`. The shared identity check compares both identifiers when the provider supplies them. The `GISA` result contains its licences in `details.licences`, including available descriptions and responsible-person names.

A documented end date or full suspension gives an inactive result. A licence is marked active when its effective date has arrived and the suspension flag explicitly indicates it is not suspended. Missing status evidence gives `unknown`. The search and all detail requests share the `CHECK_GISA_TIMEOUT_SECONDS` deadline. If the licence list arrives before the deadline, verified search records remain available even when a detail request fails or times out. Each affected record includes a `detail_error`. A search result with insufficient holder evidence cannot produce an all-clear result. Missing lookup input, missing or rejected credentials, and provider failures have separate error codes.

The SOAP XML and response handling are tested with simulated replies. Confirm the configured key against the live service by running the example above in Swagger and checking the `GISA` source in the response.


## Firmenbuch register (BIZ-48)

The adapter calls the [JustizOnline HVD Auszug V2 SOAP service](https://justizonline.gv.at/jop/web/assets/iwg/WebService-HVD.zip) and requests the documented `Kurzinformation` scope. Set `FIRMENBUCH_API_KEY` in `backend/.env` to an approved JustizOnline HVD token and restart FastAPI. The adapter sends that token in the provider's `X-API-KEY` header. The application's own API bearer token authorises `POST /checks` separately. Use the [JustizOnline information reuse portal](https://justizonline.gv.at/jop/web/iwg) for access and approval.

The request uses the supplied `firmenbuch_number` and the current date in Austria. The response is linked to the requested company by its returned number. A verified extract gives `found`, with company name, available registration details and named representatives when the extract provides them. Representative identifiers are scoped to the extract. The provider scope, reference date, provider timestamp and checksum are retained when available. `ambiguous_match` flags a conflicting identity. An explicit no-record SOAP fault can give `no_record`. Generic faults, missing or rejected keys, malformed replies, rate limits and timeouts give `unavailable`. If no number was supplied, the source reports `missing_input`.

For a live check, run the web form with Firmenbuch number `61689w` and verify the Firmenbuch row and the saved **Check details** for STRABAG AG. Test the API with `{"firmenbuch_number": "61689w"}` in an authenticated `POST /checks` and inspect the Firmenbuch source, then retrieve the same check by ID. The automated tests use simulated SOAP replies. Verify the provider's live no-record response before relying on that outcome in a deployment.

See [role permissions and Super Admin provisioning](PERMISSIONS.md) for BIZ-17 and BIZ-43.

### BIZ-42 saved check deletion

Organization Admins can open **Check history → Manage saved checks**, select manual or API-created checks, and confirm a list containing the exact identifiers and check IDs. Each request removes up to 100 records. An ID outside the organization or an already missing check rejects the whole batch with HTTP 404. Source results on the manual row and source evidence linked to a combined check are deleted in the same transaction. The existing manual and combined deletion endpoints use the same deletion service.

### BIZ-67 recent check reuse

The WebApp checks for a matching saved result from the past 24 hours before calling the manual-check endpoint. The most recent match across manual and API checks is limited to the signed-in user's organization. It must share a validated VAT/UID or Firmenbuch number with the submitted request and must have no conflicting stable identifier. Manual checks created before the migration are matched using their stored primary identifier.

Opening the recent result reads the stored evidence and revalidates the match against the submitted identifiers and the organization. Request Users can reuse the matching result without accessing the general check history. Running a new check deliberately makes a separate request and stores a separate record. Apply Alembic revision `0006_manual_check_inputs` before running the updated backend.

### BIZ-38 combined registry results

The browser and REST API run eligible VIES, BMF, HFU, Firmenbuch and GISA adapters through the same orchestration and outcome rules. Every source remains visible. Missing identifiers skip only the affected sources. Failed or timed-out lookups retain an unavailable status and reason without discarding other results. The check is complete only when all five sources return checked results. Adverse or identity-review findings take precedence for the overall result. Otherwise incomplete results are inconclusive, and complete results without findings show no findings.

The browser retains its existing integer check IDs. Both browser and API checks persist their original results and summaries. Older browser records have no recorded summary and continue to reopen with their original source details. Apply Alembic revision `0007_manual_check_summary` for the new manual summary columns.

### BIZ-70 official BMF list refresh

After applying Alembic revision `0008_bmf_dataset`, FastAPI checks for a due import at startup and refreshes the [official BMF CSV](https://www.bmf.gv.at/themen/betrugsbekaempfung/liste-scheinunternehmen.html) every 24 hours while running. A failed attempt is retried after one hour. Each import validates the entire export before replacing the previous copy in one PostgreSQL transaction. Only normalized matching fields and publication dates are stored. If the download or validation fails, the previous data and its original import timestamp remain in use.

WebApp and REST checks read the same stored dataset. They record the lookup time separately from `details.dataset_imported_at`. The WebApp labels results made using data older than 24 hours, and the API records this in `details.dataset_stale`. Saved results keep the freshness and timestamp recorded when the check ran. If a usable copy is unavailable, the BMF result is unavailable and eligible lookups at the other registries still run.

For an immediate import into the configured test database, run `python -m scripts.refresh_bmf_dataset` from the backend folder. Set `BMF_AUTO_REFRESH=false` in a disposable test environment to try the no-copy scenario manually. The scheduled importer is enabled by default and requires no separate Azure service.
