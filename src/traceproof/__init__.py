"""TraceProof finds the first broken step in recorded agent runs."""

from .loader import load_run, run_from_data
from .verdict import judge

__all__ = ["load_run", "run_from_data", "judge"]
__version__ = "0.1.0"
