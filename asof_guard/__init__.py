"""Version-aware evidence contracts, without a model or API key."""
from .core import Corpus, ContractError, Decision, Query, Record, grade

from .suite import grade_suite
from .report import junit_xml
from .capture import CaptureError, capture_suite

__all__ = ["Corpus", "ContractError", "Decision", "Query", "Record", "grade", "grade_suite", "junit_xml", "CaptureError", "capture_suite"]
__version__ = "0.1.0"
