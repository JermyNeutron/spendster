"""
chase_checking.py — parser for Chase Total Checking statements

Key format facts (verified against real statement):
- Transactions start after the "DATE DESCRIPTION AMOUNT BALANCE" header on each page.
  The hidden *start*/*end* markers are not relied on to open the section, because
  their spacing and position change with the PDF text extractor.
- Each transaction line: MM/DD  description  ±amount  running_balance
  e.g. "02/22 Zelle Payment To Justin Jpm99A9Tsn18 -33.00 3,736.97"
- Some descriptions wrap (e.g. "Card 2906"). Depending on the extractor, the wrapped
  text comes after the full line, or between the description and "amount balance".
- Every run writes temp/parse_log.txt (see parse_log.py) for troubleshooting.
- Amounts without a minus sign are credits (deposits); negative are debits.
- "Beginning Balance" and "Ending Balance" lines are NOT transactions.
"""

import re
from base_parser import StatementResult, Transaction
from typing import Optional
from claude_functions.parse_log import LOG_PATH, write_log

_MONEY = r'-?\$?[\d,]+\.\d{2}'
# Start of a transaction: date, optional second date, rest of line
_DATE_RE = re.compile(r'^(\d{2}/\d{2})\s+(?:\d{2}/\d{2}\s+)?(.*)$')
# "amount balance" at the end of a line (or on a line of its own)
_TAIL_RE = re.compile(rf'(?:^|\s+)({_MONEY})\s+({_MONEY})$')
# Page headers/footers and markers: the transaction table has stopped
_STOP_RE = re.compile(r'^(\*|Ending Balance|Page\s*\d|\d+ \d+\s*Page|\d{15,}$)|\d{4}\s*through\s')
_MAX_WRAP = 2  # most wrapped lines one description can have


def _clean_amount(raw: str) -> float:
    return float(raw.replace(',', '').replace('$', ''))


def parse(lines: list[str]) -> StatementResult:
    trace = []  # one (tag, line) pair per input line
    period = _find_period(lines)
    balance = _find_balance(lines, "Ending Balance")
    beginning = _find_balance(lines, "Beginning Balance")
    account_last4 = _find_account(lines)
    transactions, balances = _find_transactions(lines, trace)
    problems = _check(transactions, balances, beginning, balance)
    write_log("CHASE CHECKING", period, beginning, balance, transactions, problems, trace)

    for problem in problems[:5]:
        print(f"WARNING: {problem}")
    if problems:
        print(f"WARNING: check {LOG_PATH} before using this CSV.")

    return StatementResult(
        institution="Chase Total Checking",
        account_last4=account_last4,
        period=period,
        balance=balance,
        transactions=transactions,
    )


def _find_period(lines: list[str]) -> str:
    for line in lines:
        m = re.search(r'(\w+ \d+, \d{4})\s*through\s*(\w+ \d+, \d{4})', line)
        if m:
            return f"{m.group(1)} - {m.group(2)}"
    return "unknown"


def _find_balance(lines: list[str], label: str) -> Optional[float]:
    for line in lines:
        m = re.match(rf'\s*{label}\s+({_MONEY})', line)
        if m:
            return _clean_amount(m.group(1))
    return None


def _find_account(lines: list[str]) -> str:
    for line in lines:
        m = re.search(r'Account Number[:\s]+(\d{10,})', line)
        if m:
            return m.group(1)[-4:]
    return "????"


def _find_transactions(lines: list[str], trace: list) -> tuple[list[Transaction], list[float]]:
    transactions, balances = [], []
    in_section = False
    pending = None  # [date, description] still waiting for its amount
    wraps = 0

    def add(date, desc, tail):
        amount = _clean_amount(tail.group(1))
        ttype = "credit" if amount > 0 else "debit"
        transactions.append(Transaction(date=date, description=desc.strip(), amount=amount, ttype=ttype))
        balances.append(_clean_amount(tail.group(2)))

    def drop():
        nonlocal pending
        if pending:
            trace.append(("NO_AMOUNT", f"{pending[0]} {pending[1]}"))
            pending = None

    for raw in (part for item in lines for part in item.split('\n')):
        line = raw.strip()
        if line.replace(' ', '').upper() == "DATEDESCRIPTIONAMOUNTBALANCE":
            drop()
            in_section, wraps = True, _MAX_WRAP
            tag = "HEADER"
        elif not in_section:
            tag = "outside"
        elif _STOP_RE.search(line):
            drop()
            in_section = False
            tag = "STOP"
        elif line.startswith("Beginning Balance"):
            tag = "skip"
        elif m := _DATE_RE.match(line):
            drop()
            date, rest = m.groups()
            wraps = 0
            if tail := _TAIL_RE.search(rest):
                add(date, rest[:tail.start()], tail)
                tag = "TXN"
            else:
                pending = [date, rest]
                tag = "TXN_START"
        elif pending:
            if tail := _TAIL_RE.search(line):
                add(pending[0], pending[1] + " " + line[:tail.start()], tail)
                pending = None
                tag = "TXN_END"
            else:
                pending[1] += " " + line
                tag = "WRAP"
        elif line and transactions and wraps < _MAX_WRAP:
            transactions[-1].description += " " + line
            wraps += 1
            tag = "WRAP"
        else:
            tag = "IGNORED"
        trace.append((tag, line))

    drop()
    return transactions, balances


def _check(transactions, balances, beginning, ending) -> list[str]:
    """Verify the parsed amounts against the statement's own balances."""
    problems = []
    if not transactions:
        problems.append("No transactions found.")
    if beginning is None or ending is None:
        problems.append("Beginning or ending balance not found.")
        return problems
    running = beginning
    for i, (txn, bal) in enumerate(zip(transactions, balances), 1):
        if abs(running + txn.amount - bal) > 0.005:
            problems.append(f"Balance mismatch at transaction #{i} ({txn.date} {txn.amount:.2f}): "
                            f"expected {running + txn.amount:.2f}, statement shows {bal:.2f}")
        running = bal
    total = beginning + sum(t.amount for t in transactions)
    if abs(total - ending) > 0.005:
        problems.append(f"Totals off: parsed ends at {total:.2f}, statement ends at {ending:.2f}")
    return problems