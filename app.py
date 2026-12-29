import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(_file_), "backend"))

from backend.app import app
