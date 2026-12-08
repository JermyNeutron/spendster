"""
chase_cc.py — parser for Chase Sapphire / Chase credit card statements

Key format facts (verified against real statement):
- Transaction page text (layout=True) aligns columns spatially.
- Each transaction line looks like:
    MM/DD   Merchant Name or Description   -99.99
  with 2+ spaces between columns.
- Section headers: "PAYMENTS AND OTHER CREDITS", "PURCHASE"
- Statement date line: "Statement Date: MM/DD/YY"
- Balance line: "New Balance  $X.XX" (appears in summary)
- Points line: "Total points available for\nredemption  NNN"
- The & prefix on a merchant means a transferred/replaced card transaction.
"""

import re
from typing import Optional
from base_parser import StatementResult, Transaction

# Matches: MM/DD  description  -99.99  (optional trailing balance column ignored)
_TXN_RE = re.compile(
    r'^(\d{2}/\d{2})\s{2,}(.+?)\s{2,}(-?\$?[\d,]+\.\d{2})',
)

# Matches dollar amounts like $0.00 or 174.91
_DOLLAR_RE = re.compile(r'\$?([\d,]+\.\d{2})')


def _clean_amount(raw: str) -> float:
    return float(raw.replace('$', '').replace(',', ''))


def parse(lines: list[str]) -> StatementResult:
    # --- Period / Statement date ---
    period = _find_period(lines)
    # --- Balance ---
    balance = _find_balance(lines)
    # --- Account last 4 ---
    account_last4 = _find_account(lines)
    # --- Transactions ---
    transactions = _find_transactions(lines)

    return StatementResult(
        institution="Chase Credit Card",
        account_last4=account_last4,
        period=period,
        balance=balance,
        transactions=transactions,
    )


def _find_period(lines: list[str]) -> str:
    for line in lines:
        m = re.search(r'Statement Date:\s*(\d{2}/\d{2}/\d{2,4})', line)
        if m:
            return m.group(1)
        # Also accept "Opening/Closing Date MM/DD/YY - MM/DD/YY"
        m2 = re.search(r'Opening/Closing Date\s+(\S+)\s*-\s*(\S+)', line)
        if m2:
            return f"{m2.group(1)} - {m2.group(2)}"
    return "unknown"


def _find_balance(lines: list[str]) -> Optional[float]:
    # Look for "New Balance $X.XX" — pick the summary one (first match)
    for line in lines:
        if re.match(r'New Balance\s+\$', line):
            m = _DOLLAR_RE.search(line)
            if m:
                return _clean_amount(m.group(1))
    return None


def _find_account(lines: list[str]) -> str:
    for line in lines:
        m = re.search(r'(\d{4})\s*$', line)  # last 4 digits at end of line
        if 'XXXX' in line and m:
            return m.group(1)
        if re.search(r'Account Number.*?(\d{4})$', line):
            return re.search(r'(\d{4})$', line).group(1)
    return "????"


def _find_transactions(lines: list[str]) -> list[Transaction]:
    transactions = []
    in_section = None

    for line in lines:
        # Track which section we're in for typing credits vs debits
        if "PAYMENTS AND OTHER CREDITS" in line:
            in_section = "credit"
            continue
        if line.strip() == "PURCHASE":
            in_section = "debit"
            continue
        if any(kw in line for kw in ("INTEREST CHARGED", "FEES CHARGED", "Year-to-date")):
            in_section = None
            continue

        m = _TXN_RE.match(line)
        if m and in_section:
            date, desc, raw_amt = m.group(1), m.group(2).strip(), m.group(3)
            # Strip leading & (transferred card marker)
            desc = desc.lstrip('& ').strip()
            amount = _clean_amount(raw_amt)
            # Payments are negative in the file; normalise sign by section
            ttype = in_section
            transactions.append(Transaction(date=date, description=desc, amount=amount, ttype=ttype))

    return transactions