"""
sfcu_cc.py — parser for SchoolsFirst FCU credit card statements

Key format facts (verified against real statement):
- Transaction lines: "MM/DD MM/DD REFNUMBER DESCRIPTION AMOUNT"
  e.g. "04/14 04/15 5543286FT5WHB701R STARBUCKS 800-782-7282 WA 25.00"
- Amount is plain (no $), credits appear with parentheses: (31.75)
- Stop collecting at "Fees" or "TOTAL FEES FOR THIS PERIOD"
- Balance line: "New Balance $25.00"
- Closing date: "Statement Closing Date 04/26/24" or "As of Statement Date: 04/26/24"
"""

import re
from base_parser import StatementResult, Transaction
from typing import Optional

# Trans Date + Post Date + RefNum + Description + Amount
# e.g. "04/14 04/15 5543286FT5WHB701R STARBUCKS 800-782-7282 WA 25.00"
_TXN_RE = re.compile(
    r'^(\d{2}/\d{2})\s+\d{2}/\d{2}\s+\S+\s+(.+?)\s+(\(?\d+\.\d{2}\)?)\s*$'
)
_DOLLAR_RE = re.compile(r'\(?([\d,]+\.\d{2})\)?')
_STOP_PHRASES = {"Fees", "TOTAL FEES FOR THIS PERIOD", "Interest Charged", "TOTAL INTEREST FOR THIS PERIOD"}


def _clean_amount(raw: str) -> float:
    # Parentheses = negative (credit/payment)
    negative = raw.startswith('(') and raw.endswith(')')
    val = float(raw.strip('()').replace(',', ''))
    return -val if negative else val


def parse(lines: list[str]) -> StatementResult:
    period = _find_period(lines)
    balance = _find_balance(lines)
    account_last4 = _find_account(lines)
    transactions = _find_transactions(lines)

    return StatementResult(
        institution="SchoolsFirst FCU Credit Card",
        account_last4=account_last4,
        period=period,
        balance=balance,
        transactions=transactions,
    )


def _find_period(lines: list[str]) -> str:
    for line in lines:
        m = re.search(r'(?:Statement Closing Date|As of Statement Date)[:\s]+(\d{2}/\d{2}/\d{2,4})', line)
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
        m = re.search(r'Account Number\s+([\dX ]+)', line)
        if m:
            digits = re.findall(r'\d+', m.group(1))
            if digits:
                return digits[-1][-4:]
    return "????"


def _find_transactions(lines: list[str]) -> list[Transaction]:
    transactions = []
    in_section = False

    for line in lines:
        if line.strip() == "Transactions":
            in_section = True
            continue
        if line.strip() in _STOP_PHRASES:
            in_section = False
            continue
        if not in_section:
            continue
        # Skip header row
        if line.startswith("Trans") and "Date" in line:
            continue

        m = _TXN_RE.match(line)
        if m:
            date, desc, raw_amt = m.group(1), m.group(2).strip(), m.group(3)
            amount = _clean_amount(raw_amt)
            ttype = "credit" if amount < 0 else "debit"
            transactions.append(Transaction(date=date, description=desc, amount=amount, ttype=ttype))

    return transactions