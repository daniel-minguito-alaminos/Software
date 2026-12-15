import re

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from api_token_auth import ApiTokenOrganization
from auth_session import CurrentUser
from database import engine
from partner_check_contract import VAT_NUMBER_PATTERN, normalize_vat_number
from partner_check_openapi import add_partner_check_contract
from permissions import require_org_permission
from routers import api_tokens, auth, combined_checks, housekeeping, members, partner_checks
from vies import check_vat_number

app = FastAPI(title="BizPartnerCheck API")
app.include_router(auth.router)
app.include_router(members.router)
app.include_router(api_tokens.router)
app.include_router(partner_checks.router)
app.include_router(combined_checks.router)
app.include_router(housekeeping.router)

fastapi_openapi = app.openapi


def openapi():
    return add_partner_check_contract(fastapi_openapi())


app.openapi = openapi


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.get("/health/database")
def database_health_check():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1")).scalar_one()
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=503,
            detail="Database unavailable",
        ) from exc

    return {"database": "connected"}


class VatCheckRequest(BaseModel):
    vat_number: str


@app.post("/checks/vat")
async def check_vat(body: VatCheckRequest, user: CurrentUser):
    require_org_permission(user, "run_checks")
    vat_number = normalize_vat_number(body.vat_number)

    if not re.fullmatch(VAT_NUMBER_PATTERN, vat_number):
        raise HTTPException(
            status_code=422,
            detail="Enter a VAT number with a country prefix, for example ATU12345678.",
        )

    valid = await check_vat_number(vat_number)
    return {"vat_number": vat_number, "valid": valid}


@app.get("/test/api-token")
def test_api_token(organization_id: ApiTokenOrganization):
    return {"organization_id": organization_id}
