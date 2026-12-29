"""Bind Linux key lookup to the portable worker only in cloud mode."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "apps/companion"))
from credentials import credential
from locate_worker import main
from semantic import locate

if __name__ == "__main__":
    from worker_limits import restrict
    main(credential, locate, restrict)
