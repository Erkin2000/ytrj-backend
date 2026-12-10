from typing import Annotated, Literal

from fastapi import Query
from pydantic import BaseModel, Field

CATEGORIES = Literal[
    "usd_capital",
    "usd_conversion",
    "usd_conversion_return",
    "usd_repay_interest",
    "usd_repay_principal",
    "usd_repay_mixed",
    "deposit_placed",
    "deposit_matured",
    "venture_capital",
    "credit_to_bank",
    "credit_returned",
    "direct_loan",
    "opex_salary",
    "opex_social_tax",
    "opex_travel",
    "opex_supplies",
    "opex_telecom",
    "opex_services",
    "opex_equipment",
    "opex_software",
    "opex_sick_leave",
    "opex_commission",
    "opex_other",
    "other_in",
    "other_out",
]


class TreasuryTransactionFilterDTO(BaseModel):
    year: Annotated[int | None, Query(None, ge=2000, le=2100)]
    account: Annotated[str | None, Query(None, max_length=32)]
    category: Annotated[CATEGORIES | None, Query(None)]
    direction: Annotated[Literal["in", "out"] | None, Query(None)]
    search: Annotated[str | None, Query(None, max_length=100)]


class TreasuryAccountUpdateDTO(BaseModel):
    name: str = Field(min_length=1, max_length=255)
