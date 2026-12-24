import os
from dotenv import load_dotenv

load_dotenv()

MODELE = os.getenv("MODELE", "gemini-4-hydrogen")
MAX_ETAPES = 30
DELAI_TESTS = 10   # secondes