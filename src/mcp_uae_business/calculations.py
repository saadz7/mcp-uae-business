"""Plain functions with no MCP in them, so they are easy to test and reuse."""

from __future__ import annotations

import calendar
import re
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from pydantic import BaseModel, Field

from . import rules as r


class InputProblem(ValueError):
    """The question cannot be answered as asked. The message says what to change."""


class Answer(BaseModel):
    assumptions: list[str] = Field(default_factory=list, description="Tell the user about these")
    sources: list[str] = Field(default_factory=list, description="Official pages for the rules applied")


def _sources(*keys: str) -> list[str]:
    return [r.RULES[k].source for k in keys]


def money(value: Decimal) -> float:
    return float(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _amount(value: float, name: str) -> Decimal:
    number = Decimal(str(value))
    if not number.is_finite() or number < 0:
        raise InputProblem(f"{name} must be zero or more")
    return number


def _add_months(day: date, months: int) -> date:
    """Month arithmetic where the end of one month maps to the end of another."""
    index = day.year * 12 + day.month - 1 + months
    year, month = divmod(index, 12)
    last = calendar.monthrange(year, month + 1)[1]
    is_month_end = day.day == calendar.monthrange(day.year, day.month)[1]
    return date(year, month + 1, last if is_month_end else min(day.day, last))


# --- VAT ---------------------------------------------------------------------------------

Treatment = Literal["standard", "zero_rated", "exempt"]


class VatLine(BaseModel):
    description: str
    amount: float = Field(ge=0, description="Line total in AED")
    treatment: Treatment = Field("standard", description="How the supply is taxed")


class VatLineResult(BaseModel):
    description: str
    net: float
    vat: float
    gross: float


class VatResult(Answer):
    lines: list[VatLineResult]
    net: float
    vat: float
    gross: float


def vat(lines: list[VatLine], prices_include_vat: bool) -> VatResult:
    if not lines:
        raise InputProblem("give at least one line")
    results, net_total, vat_total = [], Decimal(0), Decimal(0)
    for line in lines:
        rate = r.VAT_RATE if line.treatment == "standard" else Decimal(0)
        amount = _amount(line.amount, line.description)
        cent = Decimal("0.01")
        if prices_include_vat:
            gross = amount.quantize(cent, ROUND_HALF_UP)
            tax = (gross * rate / (1 + rate)).quantize(cent, ROUND_HALF_UP)
            net = gross - tax
        else:
            net = amount.quantize(cent, ROUND_HALF_UP)
            tax = (net * rate).quantize(cent, ROUND_HALF_UP)
            gross = net + tax
        net_total += net
        vat_total += tax
        results.append(
            VatLineResult(description=line.description, net=money(net), vat=money(tax), gross=money(gross))
        )
    return VatResult(
        lines=results,
        net=money(net_total),
        vat=money(vat_total),
        gross=money(net_total + vat_total),
        assumptions=[
            "VAT is rounded to the nearest fils on each line.",
            "The treatment of each line was taken as given. Zero-rating and exemption have conditions.",
        ],
        sources=_sources("vat_rate"),
    )


class VatRegistration(Answer):
    status: Literal["mandatory", "voluntary", "not_available"]
    reason: str
    room_before_mandatory: float = Field(description="AED left before registration becomes mandatory")


def vat_registration(supplies_12m: float, expected_30d: float, expenses_12m: float) -> VatRegistration:
    past = _amount(supplies_12m, "supplies in the past 12 months")
    ahead = _amount(expected_30d, "supplies expected in the next 30 days")
    expenses = _amount(expenses_12m, "taxable expenses")
    if past > r.VAT_MANDATORY or ahead > r.VAT_MANDATORY:
        period = "past 12 months" if past > r.VAT_MANDATORY else "next 30 days"
        status, reason = "mandatory", f"taxable supplies in the {period} exceed AED 375,000"
    elif max(past, ahead, expenses) > r.VAT_VOLUNTARY:
        status, reason = "voluntary", "taxable supplies or expenses exceed AED 187,500 but not AED 375,000"
    else:
        status, reason = "not_available", "taxable supplies and expenses do not exceed AED 187,500"
    return VatRegistration(
        status=status,
        reason=reason,
        room_before_mandatory=money(max(Decimal(0), r.VAT_MANDATORY - past)),
        assumptions=[
            "The business is resident in the UAE. Different rules apply to non-residents.",
            "Supplies include imports and zero-rated supplies, and leave out exempt supplies.",
        ],
        sources=_sources("vat_registration"),
    )


# --- corporate tax -----------------------------------------------------------------------


class CorporateTax(Answer):
    taxable_income: float
    tax_without_relief: float
    effective_rate_percent: float
    small_business_relief: Literal["available", "not_available"]
    relief_reason: str
    tax_with_relief: float | None = Field(description="Zero if relief is elected, null if unavailable")
    return_and_payment_due: date


def corporate_tax(
    taxable_income: float,
    revenue: float,
    highest_previous_revenue: float,
    period_end: date,
    qualifying_free_zone_person: bool,
    large_multinational_group: bool,
) -> CorporateTax:
    if qualifying_free_zone_person:
        raise InputProblem(
            "Qualifying Free Zone Persons split income into qualifying and other income, which this "
            "estimate does not do. Ask a tax adviser."
        )
    if large_multinational_group:
        raise InputProblem("Large multinational groups can owe a 15% top-up tax, which this does not cover.")
    if period_end < _add_months(r.CT_START, 12) - timedelta(days=1):
        raise InputProblem("Corporate tax applies to tax periods starting on or after 1 June 2023.")
    income = _amount(taxable_income, "taxable income")
    current, previous = _amount(revenue, "revenue"), _amount(highest_previous_revenue, "previous revenue")
    tax = max(Decimal(0), income - r.CT_THRESHOLD) * r.CT_RATE

    if period_end > r.SBR_LAST_PERIOD_END:
        relief, why = "not_available", "the relief covers tax periods ending by 31 December 2029"
    elif current > r.SBR_REVENUE:
        relief, why = "not_available", "revenue in this period is above AED 3,000,000"
    elif previous > r.SBR_REVENUE:
        relief, why = "not_available", "revenue was above AED 3,000,000 in an earlier period"
    else:
        relief, why = "available", "revenue is AED 3,000,000 or less in this and every previous period"
    return CorporateTax(
        taxable_income=money(income),
        tax_without_relief=money(tax),
        effective_rate_percent=float(round(tax / income * 100, 2)) if income else 0.0,
        small_business_relief=relief,
        relief_reason=why,
        tax_with_relief=0.0 if relief == "available" else None,
        return_and_payment_due=_add_months(period_end, r.CT_RETURN_MONTHS),
        assumptions=[
            "A resident business with a 12-month tax period.",
            "Taxable income already includes the adjustments in the tax law. They were not checked.",
            "The relief must be elected in the return. A return is due either way.",
        ],
        sources=_sources(
            "corporate_tax_rate", "small_business_relief", "small_business_relief_end", "corporate_tax_return"
        ),
    )


# --- end-of-service gratuity -------------------------------------------------------------


class Gratuity(Answer):
    entitled: bool
    years_of_service: float
    daily_wage: float
    first_five_years: float
    later_years: float
    capped: bool
    total: float
    payment_due: date


def _years(start: date, end: date) -> Decimal:
    """Whole years by anniversary, plus the remaining days as a share of the current year."""
    whole = end.year - start.year
    anniversary = _anniversary(start, start.year + whole)
    if anniversary > end:
        whole -= 1
        anniversary = _anniversary(start, start.year + whole)
    following = _anniversary(start, start.year + whole + 1)
    return whole + Decimal((end - anniversary).days) / Decimal((following - anniversary).days)


def _anniversary(start: date, year: int) -> date:
    if (start.month, start.day) == (2, 29) and not calendar.isleap(year):
        return date(year, 3, 1)
    return start.replace(year=year)


def gratuity(basic_monthly_wage: float, first_day: date, last_day: date, unpaid_days: int) -> Gratuity:
    wage = _amount(basic_monthly_wage, "basic monthly wage")
    if last_day < first_day:
        raise InputProblem("the last day is before the first day")
    counted_end = last_day + timedelta(days=1 - unpaid_days)
    if unpaid_days < 0 or counted_end < first_day:
        raise InputProblem("unpaid days must be between zero and the days worked")
    years = _years(first_day, counted_end)
    daily = wage / 30
    entitled = years >= 1
    early = later = Decimal(0)
    if entitled:
        early = min(years, r.GRATUITY_EARLY_YEARS) * r.GRATUITY_DAYS_EARLY * daily
        later = max(Decimal(0), years - r.GRATUITY_EARLY_YEARS) * r.GRATUITY_DAYS_LATER * daily
    cap = wage * r.GRATUITY_CAP_MONTHS
    return Gratuity(
        entitled=entitled,
        years_of_service=float(round(years, 4)),
        daily_wage=money(daily),
        first_five_years=money(early),
        later_years=money(later),
        capped=early + later > cap,
        total=money(min(early + later, cap)),
        payment_due=last_day + timedelta(days=r.GRATUITY_PAYMENT_DAYS),
        assumptions=[
            "A full-time foreign worker in the mainland private sector. UAE nationals have pensions instead, "
            "and DIFC and ADGM have their own rules.",
            "The wage is the last basic wage, without allowances. One day is the monthly wage divided by 30.",
            "The two-year cap was applied to the basic wage. The law says 'wage', so it may be higher.",
            "Nothing was deducted for money owed to the employer or an alternative savings scheme.",
        ],
        sources=_sources("gratuity"),
    )


# --- deadlines ---------------------------------------------------------------------------


class Deadlines(Answer):
    vat_return_and_payment_due: date | None
    corporate_tax_return_and_payment_due: date | None


def deadlines(vat_period_end: date | None, financial_year_end: date | None) -> Deadlines:
    if vat_period_end is None and financial_year_end is None:
        raise InputProblem("give a VAT period end, a financial year end, or both")
    keys = (["vat_return"] if vat_period_end else []) + (
        ["corporate_tax_return"] if financial_year_end else []
    )
    return Deadlines(
        vat_return_and_payment_due=vat_period_end and vat_period_end + timedelta(days=r.VAT_RETURN_DAYS),
        corporate_tax_return_and_payment_due=financial_year_end
        and _add_months(financial_year_end, r.CT_RETURN_MONTHS),
        assumptions=["On an official holiday, the next working day applies. Confirm the date in EmaraTax."],
        sources=_sources(*keys),
    )


# --- identifiers -------------------------------------------------------------------------


class IdentifierCheck(Answer):
    valid: bool
    problem: str | None
    formatted: str | None
    bank_identifier: str | None = None


def check_iban(value: str) -> IdentifierCheck:
    iban = re.sub(r"[\s-]", "", value).upper()
    problem = None
    if not iban.startswith("AE"):
        problem = "a UAE IBAN starts with AE"
    elif len(iban) != 23:
        problem = f"a UAE IBAN has 23 characters, this has {len(iban)}"
    elif not re.fullmatch(r"AE[0-9]{21}", iban):
        problem = "only digits may follow AE"
    else:
        moved = iban[4:] + iban[:4]
        if int("".join(str(int(c, 36)) for c in moved)) % 97 != 1:
            problem = "the check digits do not match, so at least one character is wrong"
    return IdentifierCheck(
        valid=problem is None,
        problem=problem,
        formatted=None if problem else " ".join(iban[i : i + 4] for i in range(0, 23, 4)),
        bank_identifier=None if problem else iban[4:7],
        assumptions=["This checks the number, not whether the account exists or who owns it."],
        sources=_sources("iban"),
    )


def check_trn(value: str) -> IdentifierCheck:
    trn = re.sub(r"[\s-]", "", value)
    problem = None
    if not re.fullmatch(r"[0-9]+", trn):
        problem = "a TRN contains only digits"
    elif len(trn) != 15:
        problem = f"a TRN has 15 digits, this has {len(trn)}"
    elif not trn.startswith("1"):
        problem = "a TRN starts with 1"
    elif not trn.endswith("03"):
        problem = "a TRN ends with 03"
    return IdentifierCheck(
        valid=problem is None,
        problem=problem,
        formatted=None if problem else f"{trn[:3]}-{trn[3:7]}-{trn[7:11]}-{trn[11:]}",
        assumptions=[
            "This checks the format only. Confirm the TRN and the business name with the TRN search at "
            "https://tax.gov.ae before relying on it."
        ],
        sources=_sources("trn"),
    )
