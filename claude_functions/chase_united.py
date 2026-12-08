"""
chase_united.py — parser for Chase United Explorer credit card statements

Key format facts (verified against the 11/21/26 statement):
- Transaction lines: MM/DD  Merchant Name or Description  99.99
- "PURCHASE" is the section header for purchases.
- Period: "Opening/Closing Date MM/DD/YY - MM/DD/YY"
- Account summary has "Purchases +$X", "Fees Charged $X", etc.

Not present on that statement, so handled based on the usual Chase layout:
- "PAYMENTS AND OTHER CREDITS", "FEES CHARGED", "INTEREST CHARGED" sections
- Amounts under $1 printed without a leading zero (e.g. ".99")
"""

import re
from typing import Optional

from base_parser import StatementResult, Transaction
from claude_functions.parse_log import LOG_PATH, write_log

# Works whether the extracted columns are separated by one space or many
_TXN_RE = re.compile(
    r'^(\d{2}/\d{2})\s+(.+?)\s+(-?\$?[\d,]*\.\d{2})$'
)

# Section header (whole line) -> transaction type
_SECTIONS = {
    "PAYMENTS AND OTHER CREDITS": "credit",
    "PURCHASE": "debit",
    "PURCHASES": "debit",
    "FEES CHARGED": "debit",
    "INTEREST CHARGED": "debit",
}

# Anything containing one of these ends the transaction area
_END_MARKERS = ("Totals Year-to-Date", "INTEREST CHARGES")


def is_united_explorer(lines: list[str]) -> bool:
    """True if these statement lines belong to a United Explorer card."""
    text = "\n".join(lines).lower()
    return "chase.com/united" in text or "miles transferred to united" in text


def parse(lines: list[str]) -> StatementResult:
    # Some extractors return several lines in one item
    lines = [part for item in lines for part in item.split('\n')]
    period = _find_period(lines)
    balance = _find_balance(lines)
    account_last4 = _find_account(lines)
    transactions, problems, trace = _find_transactions(lines)

    if period == "unknown":
        problems.append("Statement period not found")
    if balance is None:
        problems.append("New Balance not found")
    if account_last4 == "????":
        problems.append("Account number not found")
    if not transactions:
        problems.append("No transactions found")
    beginning = _summary_value(lines, "Previous Balance")
    problems += _check_totals(lines, transactions, beginning, balance)

    write_log("CHASE UNITED", period, beginning, balance,
              transactions, problems, trace)
    for problem in problems[:5]:
        print(f"WARNING: {problem}")
    if problems:
        print(f"WARNING: check {LOG_PATH} before using this CSV.")

    return StatementResult(
        institution="Chase United Explorer",
        account_last4=account_last4,
        period=period,
        balance=balance,
        transactions=transactions,
    )


def _clean_amount(raw: str) -> float:
    return float(raw.replace('$', '').replace(',', '').replace('+', ''))


def _find_period(lines: list[str]) -> str:
    for line in lines:
        m = re.search(r'Opening/Closing Date\s+(\d{2}/\d{2}/\d{2})\s*-\s*(\d{2}/\d{2}/\d{2})', line)
        if m:
            return f"{m.group(1)} - {m.group(2)}"
    return "unknown"


def _find_balance(lines: list[str]) -> Optional[float]:
    for line in lines:
        m = re.search(r'New Balance:?\s+(-?\$[\d,]*\.\d{2})', line)
        if m:
            return _clean_amount(m.group(1))
    return None


def _find_account(lines: list[str]) -> str:
    for line in lines:
        m = re.search(r'XXXX\s+XXXX\s+XXXX\s+(\d{4})', line)
        if m:
            return m.group(1)
    return "????"


def _find_transactions(lines: list[str]) -> tuple[list[Transaction], list[str], list[tuple[str, str]]]:
    """Return the transactions, any problems, and a (tag, line) trace for the log."""
    transactions = []
    problems = []
    trace = []
    section = None

    for number, raw in enumerate(lines, 1):
        line = raw.strip()
        m = _TXN_RE.match(line)

        header = " ".join(line.split())  # extractors vary the spacing

        if header in _SECTIONS:
            section = _SECTIONS[header]
            tag = "SECTION"
        elif any(marker in line for marker in _END_MARKERS):
            section = None
            tag = "END"
        elif section and m:
            date, desc, raw_amt = m.groups()
            transactions.append(Transaction(
                date=date,
                description=desc.lstrip('& ').strip(),
                amount=_clean_amount(raw_amt),
                ttype=section,
            ))
            tag = "TXN"
        elif section and re.match(r'\d{2}/\d{2}\s', line):
            tag = "UNPARSED"
            problems.append(f"Line {number} starts with a date but did not parse: {line}")
        elif m:
            tag = "OUTSIDE"
            problems.append(f"Line {number} looks like a transaction outside any section: {line}")
        else:
            tag = "skipped"

        trace.append((tag, raw))

    return transactions, problems, trace


def _summary_value(lines: list[str], label: str) -> Optional[float]:
    spaced = label.replace(" ", r"\s+")
    pattern = re.compile(rf'^{spaced}\s+([+-]?\$[\d,]*\.\d{{2}})')
    for line in lines:
        m = pattern.match(line.strip())
        if m:
            return _clean_amount(m.group(1))
    return None


def _check_totals(lines: list[str], transactions: list[Transaction],
                  beginning: Optional[float], ending: Optional[float]) -> list[str]:
    """Verify the parsed amounts against the statement's own summary and balances."""
    problems = []
    expected = sum(_summary_value(lines, label) or 0.0 for label in (
        "Payment, Credits", "Purchases", "Cash Advances",
        "Balance Transfers", "Fees Charged", "Interest Charged",
    ))
    actual = sum(t.amount for t in transactions)

    if abs(expected - actual) >= 0.005:
        problems.append(f"Parsed total {actual:.2f} does not match statement activity {expected:.2f}")

    if beginning is None:
        problems.append("Previous Balance not found")
    elif ending is not None and abs(beginning + actual - ending) >= 0.005:
        problems.append(f"Totals off: parsed ends at {beginning + actual:.2f}, "
                        f"statement ends at {ending:.2f}")
    return problems