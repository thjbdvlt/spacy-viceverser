import sys
from pathlib import Path

# permet de lancer pytest sans installer le package
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
