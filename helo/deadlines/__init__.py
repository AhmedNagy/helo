"""Deadline rules. Plain, tested code: no AI in this package, ever.

Sources and review status live in docs/german-letters.md. Change both together.
"""

from .letter import Deadline, Stated, deadlines_for_letter
from .rules import RULES, Dates, Outcome, Rule, calculate

__all__ = ["RULES", "Dates", "Deadline", "Outcome", "Rule", "Stated", "calculate", "deadlines_for_letter"]
