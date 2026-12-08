"""
base_parser.py — shared data structures and universal PDF ingestion
"""

from dataclasses import dataclass, field
from typing import Optional
import pdfplumber


@dataclass
class Transaction:
    date: str
    description: str
    amount: float
    ttype: str = "unknown"   # "credit", "debit", "unknown"

    def to_tuple(self):
        return (self.date, self.amount, self.description)


@dataclass
class StatementResult:
    institution: str
    account_last4: str
    period: str
    balance: Optional[float]
    transactions: list[Transaction] = field(default_factory=list)

    def to_csv_rows(self):
        """Returns list of tuples ready for create_csv()."""
        rows = [("Date", "Amount", "Description")]
        rows.extend(t.to_tuple() for t in self.transactions)
        return rows


def get_all_lines(pdf_path: str) -> list[str]:
    """
    Open a PDF and return every non-empty line of text across all pages,
    using pdfplumber's layout=True mode which preserves spatial columns.
    This is the single source of truth for all parsers.
    """
    lines = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            text = page.extract_text(layout=True)
            if text:
                for line in text.split("\n"):
                    stripped = line.strip()
                    if stripped:
                        lines.append(stripped)
    return lines


def detect_institution(lines: list[str]) -> str:
    joined = "\n".join(lines)

    # Checking must come before CC — both share chase.com domain
    if "Chase Total Checking" in joined:
        return "chase_checking"
    if "PAYMENTS AND OTHER CREDITS" in joined and "chase.com/cardhelp" in joined:
        return "chase_cc"
    if "MileagePlus" in joined:
        return "chase_united"
    if "Trans Post Reference Number" in joined and "SCHOOLSFIRST" in joined:
        return "sfcu_cc"
    if "Tran Date" in joined and "SYNCHRONY" in joined:
        return "synchrony_cc"

    return "unknown"