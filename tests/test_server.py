"""Talk to the server the way an MCP client does."""

import asyncio
import sys

from mcp import Client, StdioServerParameters

from mcp_uae_business.server import server


def ask(target, action):
    async def run():
        async with Client(target) as client:
            return await action(client)

    return asyncio.run(run())


def call(name, **arguments):
    return ask(server, lambda client: client.call_tool(name, arguments))


def test_tools_are_described_and_read_only():
    tools = ask(server, lambda client: client.list_tools()).tools
    assert len(tools) == 7
    for tool in tools:
        assert tool.description and tool.output_schema
        assert tool.annotations.read_only_hint


def test_results_carry_assumptions_and_sources():
    result = call(
        "estimate_corporate_tax",
        taxable_income=600_000,
        revenue=2_500_000,
        highest_previous_revenue=0,
        period_end="2026-12-31",
    ).structured_content
    assert result["tax_without_relief"] == 20_250 and result["tax_with_relief"] == 0
    assert result["return_and_payment_due"] == "2027-09-30"
    assert result["assumptions"] and all(s.startswith("https://") for s in result["sources"])


def test_input_problems_reach_the_model_as_readable_errors():
    result = call("find_tax_deadlines")
    assert result.is_error and "financial year end" in result.content[0].text


def test_negative_amounts_are_rejected_by_the_schema():
    assert call("check_vat_registration", taxable_supplies_past_12_months=-1).is_error


def test_rules_resource_lists_every_source():
    text = ask(server, lambda client: client.read_resource("uae://rules")).contents[0].text
    assert text.count("Source: https://") == text.count("## ") == 10


def test_invoice_prompt():
    result = ask(server, lambda c: c.get_prompt("check_supplier_invoice", {"invoice": "INV-1"}))
    assert "INV-1" in result.messages[0].content.text


def test_runs_over_stdio():
    command = StdioServerParameters(command=sys.executable, args=["-m", "mcp_uae_business.server"])
    result = ask(command, lambda c: c.call_tool("validate_iban", {"iban": "AE070331234567890123456"}))
    assert result.structured_content["valid"] is True
