import os
from dotenv import load_dotenv
from google import genai

load_dotenv()
client = genai.Client()
MODELE = os.getenv("MODELE", "gemini-4-hydrogen")

def demander(prompt: str) -> str:
    reponse = client.models.generate_content(model=MODELE, contents=prompt)
    return reponse.text