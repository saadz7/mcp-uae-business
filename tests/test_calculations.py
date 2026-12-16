from datetime import date

import pytest

from mcp_uae_business import calculations as c


def line(amount, treatment="standard"):
    return c.VatLine(description="x", amount=amount, treatment=treatment)


# --- VAT -------------------------------------------------------------------------------


def test_vat_added_and_extracted():
    added = c.vat([line(1000)], prices_include_vat=False)
    assert (added.net, added.vat, added.gross) == (1000, 50, 1050)
    taken_out = c.vat([line(1050)], prices_include_vat=True)
    assert (taken_out.net, taken_out.vat, taken_out.gross) == (1000, 50, 1050)


def test_mixed_invoice():
    result = c.vat([line(100), line(200, "zero_rated"), line(50, "exempt")], False)
    assert (result.net, result.vat, result.gross) == (350, 5, 355)


def test_half_a_fils_rounds_up():
    assert c.vat([line(0.10)], False).vat == 0.01  # 0.005, which floats would round to 0.00 or 0.01
    assert c.vat([line(2.30)], False).vat == 0.12  # 0.115


@pytest.mark.parametrize("amount", [0.01, 1, 9.99, 104.37, 1234.56])
def test_net_plus_vat_always_equals_gross(amount):
    for inclusive in (True, False):
        r = c.vat([line(amount)], inclusive)
        assert round(r.net + r.vat, 2) == r.gross


@pytest.mark.parametrize(
    ("past", "ahead", "expenses", "status"),
    [
        (375_000, 0, 0, "voluntary"),  # must exceed the threshold, not just reach it
        (375_000.01, 0, 0, "mandatory"),
        (0, 400_000, 0, "mandatory"),
        (187_500, 0, 0, "not_available"),
        (0, 0, 200_000, "voluntary"),
        (0, 0, 900_000, "voluntary"),  # expenses never make it mandatory for residents
    ],
)
def test_registration_thresholds(past, ahead, expenses, status):
    assert c.vat_registration(past, ahead, expenses).status == status


# --- corporate tax ---------------------------------------------------------------------


def ct(income, revenue=5_000_000, previous=0, end=date(2026, 12, 31), **flags):
    flags = {"qualifying_free_zone_person": False, "large_multinational_group": False, **flags}
    return c.corporate_tax(income, revenue, previous, end, **flags)


@pytest.mark.parametrize(("income", "tax"), [(0, 0), (375_000, 0), (475_000, 9_000), (1_375_000, 90_000)])
def test_only_the_part_above_the_threshold_is_taxed(income, tax):
    assert ct(income).tax_without_relief == tax


def test_small_business_relief():
    assert ct(600_000, revenue=3_000_000).small_business_relief == "available"
    assert ct(600_000, revenue=3_000_000).tax_with_relief == 0
    assert ct(600_000, revenue=3_000_000.01).small_business_relief == "not_available"
    assert ct(600_000, revenue=100, previous=3_500_000).small_business_relief == "not_available"


def test_relief_uses_the_extended_end_date():
    assert ct(1, revenue=1, end=date(2029, 12, 31)).small_business_relief == "available"
    assert ct(1, revenue=1, end=date(2030, 1, 31)).small_business_relief == "not_available"


def test_cases_outside_the_estimate_are_refused():
    for extra in ({"qualifying_free_zone_person": True}, {"large_multinational_group": True}):
        with pytest.raises(c.InputProblem):
            ct(1, **extra)
    with pytest.raises(c.InputProblem):
        ct(1, end=date(2023, 12, 31))
    assert ct(1, end=date(2024, 5, 31)).return_and_payment_due == date(2025, 2, 28)


# --- gratuity --------------------------------------------------------------------------


def test_published_worked_example():
    """Khaleej Times calculator: basic AED 12,000, 8 years -> AED 78,000."""
    result = c.gratuity(12_000, date(2018, 1, 1), date(2025, 12, 31), 0)
    assert result.years_of_service == 8
    assert (result.first_five_years, result.later_years, result.total) == (42_000, 36_000, 78_000)


def test_less_than_a_year_earns_nothing():
    assert c.gratuity(10_000, date(2025, 1, 1), date(2025, 12, 30), 0).total == 0
    assert c.gratuity(10_000, date(2025, 1, 1), date(2025, 12, 31), 0).total == 7_000


def test_unpaid_days_shorten_service():
    full = c.gratuity(10_000, date(2025, 1, 1), date(2025, 12, 31), 0)
    short = c.gratuity(10_000, date(2025, 1, 1), date(2025, 12, 31), 1)
    assert full.entitled and not short.entitled


def test_part_years_are_pro_rated():
    result = c.gratuity(10_000, date(2023, 1, 1), date(2024, 7, 1), 0)
    assert result.years_of_service == pytest.approx(1 + 183 / 366, abs=1e-4)


def test_two_year_cap():
    result = c.gratuity(10_000, date(1990, 1, 1), date(2025, 12, 31), 0)
    assert result.capped and result.total == 240_000


def test_leap_day_start():
    assert c.gratuity(10_000, date(2024, 2, 29), date(2025, 2, 28), 0).years_of_service == 1


@pytest.mark.parametrize("unpaid", [-1, 400])
def test_impossible_service_is_refused(unpaid):
    with pytest.raises(c.InputProblem):
        c.gratuity(10_000, date(2025, 1, 1), date(2025, 12, 31), unpaid)
    with pytest.raises(c.InputProblem):
        c.gratuity(10_000, date(2025, 1, 2), date(2025, 1, 1), 0)


# --- deadlines -------------------------------------------------------------------------


def test_deadlines_match_dates_the_fta_has_announced():
    result = c.deadlines(date(2026, 8, 31), date(2025, 12, 31))
    assert result.vat_return_and_payment_due == date(2026, 9, 28)
    assert result.corporate_tax_return_and_payment_due == date(2026, 9, 30)


def test_one_deadline_is_enough_but_none_is_not():
    assert c.deadlines(date(2026, 8, 31), None).corporate_tax_return_and_payment_due is None
    with pytest.raises(c.InputProblem):
        c.deadlines(None, None)


# --- identifiers -----------------------------------------------------------------------

IBAN = "AE070331234567890123456"  # the usual published example, not a real account


def test_iban():
    result = c.check_iban("ae07 0331 2345 6789 0123 456")
    assert result.valid and result.bank_identifier == "033"
    assert result.formatted == "AE07 0331 2345 6789 0123 456"


def test_every_single_digit_typo_in_an_iban_is_caught():
    for i in range(2, 23):
        for digit in "0123456789":
            if digit != IBAN[i]:
                assert not c.check_iban(IBAN[:i] + digit + IBAN[i + 1 :]).valid


@pytest.mark.parametrize("bad", ["", "GB82WEST12345698765432", IBAN[:-1], IBAN[:-1] + "O", "AE" + "٠" * 21])
def test_malformed_ibans(bad):
    assert not c.check_iban(bad).valid


@pytest.mark.parametrize(
    ("trn", "valid"),
    [
        ("100123456700003", True),
        ("100-1234-5670-0003", True),
        ("10012345670003", False),
        ("200123456700003", False),
        ("100123456700004", False),
        ("10012345670000X", False),
    ],
)
def test_trn(trn, valid):
    assert c.check_trn(trn).valid is valid
