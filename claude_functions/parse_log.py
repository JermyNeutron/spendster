"""
parse_log.py — writes temp/parse_log.txt for troubleshooting statement parsers
"""

import os
import re

LOG_PATH = os.path.join('temp', 'parse_log.txt')


def _mask(text: str) -> str:
    """Hide all but the last 4 digits of long numbers (account/reference numbers)."""
    return re.sub(r'\d{6,}', lambda m: '*' * (len(m.group()) - 4) + m.group()[-4:], text)


def _save(text: str, mode: str) -> None:
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
    with open(LOG_PATH, mode, encoding='utf-8') as f:
        f.write(_mask(text) + "\n")


def clear_log() -> None:
    """Remove the previous log so it is never mistaken for the current file's."""
    if os.path.exists(LOG_PATH):
        os.remove(LOG_PATH)


def write_log(parser_name, period, beginning, ending, transactions, problems, trace) -> None:
    out = [f"=== {parser_name} PARSE LOG ===",
           f"Period: {period}",
           f"Beginning: {beginning}  Ending: {ending}",
           f"Transactions: {len(transactions)}",
           "", "=== PROBLEMS ===", *(problems or ["none"]),
           "", "=== PARSED TRANSACTIONS ==="]
    out += [f"{i:3} | {t.date} | {t.amount:10.2f} | {t.description}" for i, t in enumerate(transactions, 1)]
    out += ["", "=== EVERY EXTRACTED LINE (tag | text) ==="]
    out += [f"{i:4} {tag:9} | {line}" for i, (tag, line) in enumerate(trace, 1)]
    _save("\n".join(out), 'w')


def log_failure(message: str, lines: list) -> None:
    """Add failure details to the log (covers problems outside the parser)."""
    text = f"\n=== FAILURE ===\n{message}"
    if lines and not os.path.exists(LOG_PATH):  # parser never ran: save the text
        text += "\n" + "\n".join(lines)
    _save(text, 'a')
    print(f"Details saved to {LOG_PATH}")