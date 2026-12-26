"""Version-aware evidence contracts, without a model or API key."""
from .core import Corpus, ContractError, Decision, Query, Record, grade

__all__ = ["Corpus", "ContractError", "Decision", "Query", "Record", "grade"]
__version__ = "0.1.0"
