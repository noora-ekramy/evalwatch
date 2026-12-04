"""evalwatch: evals and monitoring for RAG and agent pipelines."""

from importlib.metadata import PackageNotFoundError, version

from evalwatch.dataset import Dataset, DatasetError, TestCase, load_dataset

try:
    __version__ = version("evalwatch")
except PackageNotFoundError:  # running from a source tree without an install
    __version__ = "0.0.0"

__all__ = ["Dataset", "DatasetError", "TestCase", "__version__", "load_dataset"]
