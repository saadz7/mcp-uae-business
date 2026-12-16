# mcp-uae-business

[![tests](https://github.com/saadz7/mcp-uae-business/actions/workflows/ci.yml/badge.svg)](https://github.com/saadz7/mcp-uae-business/actions/workflows/ci.yml)

**An MCP server that gives Claude UAE business tools: VAT, corporate tax, gratuity, deadlines, IBAN and TRN
checks.**

Ask a model for someone's end-of-service gratuity and it can explain the method well, then slip on the
arithmetic or use an old threshold. This server does the calculation in tested code, and returns the assumptions it made
and the official page each rule comes from, so Claude can show both.

> Estimates only. This is not tax, legal or financial advice, and it is not connected to or endorsed by any
> government body.

## Tools

| Tool | Answers |
|---|---|
| `calculate_vat` | Net, VAT and gross per line, from prices with or without VAT |
| `check_vat_registration` | Must, may or cannot register |
| `estimate_corporate_tax` | Tax due, and whether Small Business Relief is available |
| `estimate_gratuity` | End-of-service gratuity, with unpaid leave and the two-year cap |
| `find_tax_deadlines` | When VAT and corporate tax returns are due |
| `validate_iban` | Length, structure and check digits |
| `validate_trn` | Tax registration number format |

There is also a resource, `uae://rules`, that lists every rule with its source and the date it was checked,
and a prompt, `check_supplier_invoice`, that checks an invoice before it is paid.

## Connect it

**Claude Code**

```bash
claude mcp add uae-business -- uvx --from git+https://github.com/saadz7/mcp-uae-business mcp-uae-business
```

**Claude Desktop**, in `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "uae-business": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/saadz7/mcp-uae-business", "mcp-uae-business"]
    }
  }
}
```

Both need [uv](https://docs.astral.sh/uv/). The server runs on your computer, makes no network requests and
stores nothing.

Then ask, for example:

> An employee on a basic wage of AED 12,000 worked from 1 January 2018 to 31 December 2025. What is the
> gratuity?

`estimate_gratuity` returns this (assumptions and sources left out):

```json
{
  "entitled": true,
  "years_of_service": 8.0,
  "daily_wage": 400.0,
  "first_five_years": 42000.0,
  "later_years": 36000.0,
  "capped": false,
  "total": 78000.0,
  "payment_due": "2026-01-14"
}
```

## Design decisions

**One file holds every figure.** Rates, thresholds and dates live in
[`rules.py`](src/mcp_uae_business/rules.py) with a source link and a check date. Rules do move: Small
Business Relief was due to end in December 2026 and was extended to the end of 2029 in August 2026.

**Assumptions are part of the answer.** Every result has an `assumptions` list, and the server instructions
ask Claude to mention the ones that matter. "Basic wage, not total package" changes a gratuity more than any
rounding does.

**Refuse what it cannot do.** Qualifying Free Zone Persons and large multinational groups follow rules this
server does not model. It says so instead of returning a number that looks right.

**Errors are written for the model.** A missing input returns a sentence Claude can act on, not a stack trace.

**Money is decimal.** Calculations use `Decimal` and round half up to the fils.

## Tests

The tests check published figures, not just internal consistency: a worked gratuity example from a
newspaper calculator, and the September 2026 VAT and corporate tax deadlines announced by the Federal Tax
Authority. Others try every single-digit typo in an IBAN, and run the server over stdio with a real MCP client.

```bash
pip install -e ".[dev]"
pytest && ruff check . && ruff format --check .
```

## Limits

- Rules were last checked on 16 December 2026. Check the sources before you rely on an old version.
- Gratuity covers full-time foreign workers in the mainland private sector. DIFC, ADGM, part-time work and
  UAE national pensions are different.
- An identifier that passes is well formed. That does not prove it exists or belongs to the person who sent it.

MIT licensed. Python 3.11+, built on version 2 of the
[MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk).
