"""evalwatch: evals and monitoring for RAG and agent pipelines."""

from importlib.metadata import PackageNotFoundError, version

from evalwatch.dataset import Dataset, DatasetError, TestCase, load_dataset
from evalwatch.pricing import ModelPrice, PricingTable, load_pricing
from evalwatch.runner import CaseResult, RunResult, load_run, run
from evalwatch.target import CallableTarget, HttpTarget, Response

try:
    __version__ = version("evalwatch")
except PackageNotFoundError:  # running from a source tree without an install
    __version__ = "0.0.0"

__all__ = [
    "CallableTarget",
    "CaseResult",
    "Dataset",
    "DatasetError",
    "HttpTarget",
    "ModelPrice",
    "PricingTable",
    "Response",
    "RunResult",
    "TestCase",
    "__version__",
    "load_dataset",
    "load_pricing",
    "load_run",
    "run",
]
