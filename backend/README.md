# Backend
Server code of BizPartnerCheck: REST API, API token handling, connections to the external services and storage of saved Checks.

## Partner identifiers (BIZ-50)

| Source | Required partner input | Normalisation and lookup rule |
| --- | --- | --- |
| VIES | `vat_number` | Uppercase and remove whitespace. Require a two-letter country prefix and an alphanumeric identifier. Austrian UIDs use `ATU` and eight digits. The service checks whether the VAT registration is valid. [European Commission](https://europa.eu/youreurope/business/finance-and-tax/vat/check-vat-number-vies/index_en.htm) |
| BMF | At least one of Austrian `vat_number`, `firmenbuch_number` or `company_name` | Compare supported identifiers exactly. The name is used to find possible matches. [BMF list](https://www.bmf.gv.at/themen/betrugsbekaempfung/liste-scheinunternehmen.html) |
| HFU | Austrian `vat_number` | Use the normalised Austrian UID as the contractor identifier. The service also requires a caller identifier. Team access and caller configuration are pending for the adapter. [ÖGK service documentation](https://www.sozialversicherung.gv.at/cdscontent/load?contentid=10008.731907&version=1701784688) |
| Firmenbuch | `firmenbuch_number` | Strip surrounding whitespace and lowercase the suffix. Accept one to six digits followed by a letter. Preserve leading zeros in the value and treat the padded and unpadded forms as the same number during identity comparison. [Austrian Judiciary](https://edikte.justiz.gv.at/edikte/ex/edparm3.nsf/hb/oz_fn) |
| GISA V1 | `gisa_number` and `company_name` | Strip surrounding whitespace. The GISA number is one to ten digits and remains a string. Pass the licence-holder name with its internal spelling and spacing intact. V1 verifies a known licence. [GISA V1 interface](https://www.bmwet.gv.at/dam/jcr:7b9317cf-f5a6-462d-b441-84492e75c831/GISA%20Schnittstelle%20V1%20bf.pdf) |

Validate the full request with `PartnerCheckInput` before calling any adapter. Invalid fields are identified by the Pydantic validation errors. For a valid request, `missing_source_inputs()` supplies `missing_input` results with `details.missing_fields` for the sources to skip. Sources absent from that mapping can still run. For example, a non-Austrian VAT number can be sent to VIES while HFU reports missing input for its Austrian lookup.

Pass a candidate record's identifiers to `resolve_source_identity()` before reusing or merging them. Reuse is allowed when a supplied stable identifier agrees and no supplied stable identifier conflicts. An `identity_mismatch` reports the conflicting fields. Name-only candidates are `ambiguous_identity` and records without shared evidence are `unverified_identity`. Only a `verified` result provides identifiers for reuse.

## Combined partner check (BIZ-51)

Send `POST /checks` with an organisation API token in the `Authorization: Bearer` header. The API validates the request and runs eligible source lookups in parallel. The response includes a UUID, completion status, an overall result and one entry per source. Missing source inputs and failed lookups keep the check partial. The existing VAT-only routes remain available.

Set `CHECK_VIES_TIMEOUT_SECONDS`, `CHECK_BMF_TIMEOUT_SECONDS`, `CHECK_HFU_TIMEOUT_SECONDS`, `CHECK_FIRMENBUCH_TIMEOUT_SECONDS` or `CHECK_GISA_TIMEOUT_SECONDS` in `backend/.env` to set the elapsed time limit for the corresponding lookup. Each defaults to 10 seconds and accepts a positive number.

VIES and BMF are connected to their live sources. Other eligible sources report `adapter_not_configured` until their adapters are registered. `POST /checks` returns the combined result immediately. Saved results and retrieval by UUID are covered by BIZ-52.

Adapters that claim to have identified a company record can pass its identifiers in `details.matched_identifiers`. The service checks that claim before accepting the result. Name-based candidates can be reported with their source-specific findings, such as `possible_match` for BMF, without claiming a matched record.

## BMF company list (BIZ-46)

The adapter downloads the [official BMF CSV](https://service.bmf.gv.at/service/allg/lsu/__Gen_Csv.asp) over HTTPS. The export is public and the adapter uses no credentials. It reads `Name`, `UID-Nr.`, `Firmenbuch-Nr` and the optional publication date. Other fields, including date of birth and the UR identifier, are outside this lookup. The live retrieval on 30 November 2026 returned HTTP 200 and 1,730 records. It used Windows-1252 encoding, `~` delimiters and a `Stand:` footer. The parser also accepts UTF-8 exports.

An exact supported identifier with no conflicting identifier gives `confirmed_match`. Name-only matches and candidates with conflicting identifiers give `possible_match`. Name comparison ignores case, punctuation and common legal suffixes. Similar names with at least eight characters and a similarity score of 0.9 or higher can also be candidates. `no_match` describes the result in the retrieved list. An unavailable or malformed export gives `unavailable`. The UTC retrieval time is returned as `details.dataset_retrieved_at`. BIZ-46 downloads on demand and BIZ-39 covers a separate import and refresh workflow.
