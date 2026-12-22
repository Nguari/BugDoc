import os
from dotenv import load_dotenv

load_dotenv()

MODELE = os.getenv("MODELE", "gemini-3.5-flash-lite")
MAX_ETAPES = 12
DELAI_TESTS = 10   # secondes