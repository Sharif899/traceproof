#!/usr/bin/env python3
"""Score extracted TRAIL JSON. Run python3 -I from another directory."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from traceproof.datasets import score_trail
if __name__ == "__main__":
    result = score_trail(sys.argv[1])
    print(json.dumps(result, indent=2, sort_keys=True, default=str))
