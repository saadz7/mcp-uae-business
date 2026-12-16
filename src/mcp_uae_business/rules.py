"""Every legal figure the server uses, with its source and the date it was checked.

Nothing else in the package contains a rate or a threshold. When a rule changes, change it here.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class Rule:
    key: str
    summary: str
    source: str
    checked: date = date(2026, 12, 16)


VAT_RATE = Decimal("0.05")
VAT_MANDATORY = Decimal(375_000)
VAT_VOLUNTARY = Decimal(187_500)
VAT_RETURN_DAYS = 28

CT_RATE = Decimal("0.09")
CT_THRESHOLD = Decimal(375_000)
CT_START = date(2023, 6, 1)
CT_RETURN_MONTHS = 9
SBR_REVENUE = Decimal(3_000_000)
SBR_LAST_PERIOD_END = date(2029, 12, 31)

GRATUITY_DAYS_EARLY = Decimal(21)
GRATUITY_DAYS_LATER = Decimal(30)
GRATUITY_EARLY_YEARS = Decimal(5)
GRATUITY_CAP_MONTHS = Decimal(24)
GRATUITY_PAYMENT_DAYS = 14

RULES = {
    r.key: r
    for r in [
        Rule(
            "vat_registration",
            "Resident businesses must register for VAT when taxable supplies and imports exceeded "
            "AED 375,000 in the past 12 months or will in the next 30 days. They may register above "
            "AED 187,500.",
            "https://tax.gov.ae/en/services/vat.registration.aspx",
        ),
        Rule(
            "vat_rate",
            "The standard VAT rate is 5%. Some supplies are zero-rated or exempt.",
            "https://mof.gov.ae/en/public-finance/tax/vat/",
        ),
        Rule(
            "vat_return",
            "VAT returns and payments are due within 28 days of the end of the tax period.",
            "https://u.ae/en/information-and-services/finance-and-investment/taxation/vat/"
            "filing-a-tax-return-for-vat",
        ),
        Rule(
            "corporate_tax_rate",
            "Corporate tax is 0% on taxable income up to AED 375,000 and 9% above it (Cabinet Decision 116 "
            "of 2022).",
            "https://mof.gov.ae/en/news/ministry-of-finance-confirms-applicable-taxable-income-threshold-"
            "for-corporate-tax-abu-dhabi-uae/",
        ),
        Rule(
            "small_business_relief",
            "A resident business with revenue of AED 3,000,000 or less in this and every previous tax period "
            "can elect to be treated as having no taxable income. Qualifying Free Zone Persons and members "
            "of large multinational groups cannot.",
            "https://tax.gov.ae/en/taxes/corporate.tax/corporate.tax.topics/small.business.relief.23.aspx",
        ),
        Rule(
            "small_business_relief_end",
            "The relief covers tax periods ending on or before 31 December 2029 (Ministerial Decision 131 of "
            "2026, which replaced the earlier end date of 31 December 2026).",
            "https://mof.gov.ae/en/news/ministry-of-finance-announces-extension-of-small-business-relief-"
            "for-corporate-tax-purposes-until-31-december-2029/",
        ),
        Rule(
            "corporate_tax_return",
            "The corporate tax return and payment are due within nine months of the end of the tax period. "
            "This includes businesses that elect Small Business Relief.",
            "https://tax.gov.ae/en/media.centre/news/pr.2809.aspx",
        ),
        Rule(
            "gratuity",
            "Full-time foreign workers in the private sector with at least one year of service get 21 days "
            "of basic wage for each of the first five years and 30 days for each year after that, pro rata, "
            "up to two years' wage. Unpaid absence does not count. Payment is due within 14 days. (Federal "
            "Decree-Law 33 of 2021, Articles 51 and 53.)",
            "https://uaelegislation.gov.ae/en/legislations/1541",
        ),
        Rule(
            "iban",
            "A UAE IBAN has 23 characters: AE, two check digits (ISO 13616, modulo 97), a three-digit bank "
            "identifier and a 16-digit account number.",
            "https://www.centralbank.ae/en/services/iban",
        ),
        Rule(
            "trn",
            "In the UAE e-invoicing specification (PINT-AE, rule ibr-132-ae) a tax registration number has "
            "15 digits, starts with 1 and ends with 03.",
            "https://docs.peppol.eu/poac/ae/upcoming/pint-ae/trn-invoice/rule/ibr-132-ae/",
        ),
    ]
}
