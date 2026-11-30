from typing import Annotated

from fastapi import APIRouter, Body, Depends

from api_token_auth import get_api_token_organization
from partner_check_contract import MultiSourceCheckResult, PartnerCheckInput
from partner_check_openapi import OPENAPI_RESPONSE_EXAMPLES, REQUEST_EXAMPLES
from partner_check_service import SOURCE_ADAPTERS, get_source_timeouts, run_combined_check


router = APIRouter(tags=["partner-checks"])


@router.post(
    "/checks",
    response_model=MultiSourceCheckResult,
    dependencies=[Depends(get_api_token_organization)],
    responses={200: {"content": {"application/json": {"examples": OPENAPI_RESPONSE_EXAMPLES}}}},
)
async def create_combined_check(body: Annotated[PartnerCheckInput, Body(openapi_examples=REQUEST_EXAMPLES)]):
    """Run the available checks and return the combined result in the current request."""
    return await run_combined_check(body, SOURCE_ADAPTERS, get_source_timeouts())
