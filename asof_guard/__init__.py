"""Version-aware evidence contracts, without a model or API key."""
from .core import Corpus, ContractError, Decision, Query, Record, grade

from .suite import grade_suite
from .batch import assemble_batch, pending_batch_queries, assemble_context_batch
from .openai_batch import openai_batch_plan, assemble_openai_batch
from .snapshots import import_snapshots
from .context import grade_context_suite
from .audit import audit_corpus
from .plan import make_query_plan
from .delta import plan_changes
from .history import audit_history
from .repeat import grade_repeated_suites, grade_repeated_context_suites
from .explain import explain_response
from .schema import response_schema
from .compare import compare_suites, compare_context_suites
from .report import junit_xml, markdown_summary, comparison_junit_xml, comparison_markdown_summary, context_junit_xml, context_markdown_summary, context_comparison_junit_xml, context_comparison_markdown_summary, repeated_markdown_summary, repeated_context_markdown_summary
from .capture import CaptureError, capture_suite, capture_suite_async, capture_context_suite, capture_context_suite_async

__all__ = ["Corpus", "ContractError", "Decision", "Query", "Record", "grade", "grade_suite", "assemble_batch", "assemble_context_batch", "pending_batch_queries", "import_snapshots", "grade_context_suite", "openai_batch_plan", "assemble_openai_batch", "audit_corpus", "compare_suites", "compare_context_suites", "junit_xml", "comparison_junit_xml", "comparison_markdown_summary", "context_junit_xml", "context_markdown_summary", "context_comparison_junit_xml", "context_comparison_markdown_summary", "markdown_summary", "CaptureError", "capture_suite", "capture_suite_async", "capture_context_suite", "capture_context_suite_async", "response_schema", "make_query_plan", "explain_response", "plan_changes", "audit_history", "grade_repeated_suites", "grade_repeated_context_suites", "repeated_markdown_summary", "repeated_context_markdown_summary"]
__version__ = "0.6.0"
