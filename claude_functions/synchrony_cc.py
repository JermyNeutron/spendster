"""
synchrony_cc.py — parser for Synchrony Bank credit card statements (e.g. Synchrony Car Care)

Key format facts (verified against real statement):
- Transaction lines use full dates: "MM/DD/YYYY MM/DD/YYYY REFNUMBER DESCRIPTION $AMOUNT"
  Payments shown as ($31.75), purchases as $34.43
- Some descriptions have trailing junk line of zeros: "00000000000" — skip these.
- Stop collecting at "FEES" section header.
- Balance line: "New Balance $53.83"
- Closing date: "Statement Closing Date: MM/DD/YYYY"
"""

import re
from base_parser import StatementResult, Transaction
from typing import Optional

# Full date format MM/DD/YYYY for Synchrony
_TXN_RE = re.compile(
    r'^(\d{2}/\d{2}/\d{4})\s+\d{2}/\d{2}/\d{4}\s+\S+\s+(.+?)\s+(\(\$?[\d,]+\.\d{2}\)|\$?[\d,]+\.\d{2})\s*$'
)
_JUNK_LINE = re.compile(r'^0+$')
_STOP_PHRASES = {"FEES", "TOTAL FEES FOR THIS PERIOD", "INTEREST CHARGED"}
_DOLLAR_RE = re.compile(r'\(?\$?([\d,]+\.\d{2})\)?')


def _clean_amount(raw: str) -> float:
    negative = raw.startswith('(') and raw.endswith(')')
    val = float(raw.strip('()$').replace(',', ''))
    return -val if negative else val


def _short_date(full_date: str) -> str:
    """Convert MM/DD/YYYY to MM/DD for consistency with other parsers."""
    parts = full_date.split('/')
    return f"{parts[0]}/{parts[1]}"


def parse(lines: list[str]) -> StatementResult:
    period = _find_period(lines)
    balance = _find_balance(lines)
    account_last4 = _find_account(lines)
    transactions = _find_transactions(lines)

    return StatementResult(
        institution="Synchrony Bank Credit Card",
        account_last4=account_last4,
        period=period,
        balance=balance,
        transactions=transactions,
    )


def _find_period(lines: list[str]) -> str:
    for line in lines:
        m = re.search(r'Statement Closing Date[:\s]+(\d{2}/\d{2}/\d{4})', line)
        if m:
            return m.group(1)
    return "unknown"


def _find_balance(lines: list[str]) -> Optional[float]:
    for line in lines:
        if re.match(r'New Balance\s+\$', line):
            m = _DOLLAR_RE.search(line)
            if m:
                return float(m.group(1).replace(',', ''))
    return None


def _find_account(lines: list[str]) -> str:
    for line in lines:
        m = re.search(r'Account Number\s*[:\s]+([\dxX ]+)', line)
        if m:
            digits = re.findall(r'\d+', m.group(1))
            if digits:
                return digits[-1][-4:]
    return "????"


def _find_transactions(lines: list[str]) -> list[Transaction]:
    transactions = []
    in_section = False

    for line in lines:
        if "Transaction Summary" in line:
            in_section = True
            continue
        if line.strip() in _STOP_PHRASES:
            in_section = False
            continue
        if not in_section:
            continue
        if line.startswith("Tran Date") or line.startswith("Continued"):
            continue
        if _JUNK_LINE.match(line.strip()):
            continue

        m = _TXN_RE.match(line)
        if m:
            full_date, desc, raw_amt = m.group(1), m.group(2).strip(), m.group(3)
            date = _short_date(full_date)
            amount = _clean_amount(raw_amt)
            ttype = "credit" if amount < 0 else "debit"
            transactions.append(Transaction(date=date, description=desc, amount=amount, ttype=ttype))

    return transactions