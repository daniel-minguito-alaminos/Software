# Backend
Server code of BizPartnerCheck: REST API, API token handling, connections to the external services and storage of saved Checks.

## Partner identifiers (BIZ-50)

| Source | Required partner input | Normalisation and lookup rule |
| --- | --- | --- |
| VIES | `vat_number` | Uppercase and remove whitespace. Require a two-letter country prefix and an alphanumeric identifier. Austrian UIDs use `ATU` and eight digits. The service checks whether the VAT registration is valid. [European Commission](https://europa.eu/youreurope/business/finance-and-tax/vat/check-vat-number-vies/index_en.htm) |
| BMF | `company_name` | Strip surrounding whitespace. A name search can supply candidates. Which identifiers are available for an exact match must be confirmed against the official CSV before implementing a confirmed-match rule. [BMF list](https://www.bmf.gv.at/themen/betrugsbekaempfung/liste-scheinunternehmen.html) |
| HFU | Austrian `vat_number` | Use the normalised Austrian UID as the contractor identifier. The service also requires a caller identifier. Team access and caller configuration are pending for the adapter. [ÖGK service documentation](https://www.sozialversicherung.gv.at/cdscontent/load?contentid=10008.731907&version=1701784688) |
| Firmenbuch | `firmenbuch_number` | Strip surrounding whitespace and lowercase the suffix. Accept one to six digits followed by a letter. Preserve leading zeros in the value and treat the padded and unpadded forms as the same number during identity comparison. [Austrian Judiciary](https://edikte.justiz.gv.at/edikte/ex/edparm3.nsf/hb/oz_fn) |
| GISA V1 | `gisa_number` and `company_name` | Strip surrounding whitespace. The GISA number is one to ten digits and remains a string. Pass the licence-holder name with its internal spelling and spacing intact. V1 verifies a known licence. [GISA V1 interface](https://www.bmwet.gv.at/dam/jcr:7b9317cf-f5a6-462d-b441-84492e75c831/GISA%20Schnittstelle%20V1%20bf.pdf) |

Validate the full request with `PartnerCheckInput` before calling any adapter. Invalid fields are identified by the Pydantic validation errors. For a valid request, `missing_source_inputs()` supplies `missing_input` results with `details.missing_fields` for the sources to skip. Sources absent from that mapping can still run. For example, a non-Austrian VAT number can be sent to VIES while HFU reports missing input for its Austrian lookup.

Pass a candidate record's identifiers to `resolve_source_identity()` before reusing or merging them. Reuse is allowed when a supplied stable identifier agrees and no supplied stable identifier conflicts. An `identity_mismatch` reports the conflicting fields. Name-only candidates are `ambiguous_identity` and records without shared evidence are `unverified_identity`. Only a `verified` result provides identifiers for reuse. BIZ-51 connects these rules to the combined check endpoint.
