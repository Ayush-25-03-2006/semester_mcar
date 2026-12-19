
import os
from pathlib import Path

from dotenv import load_dotenv
from supabase import create_client

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")


def get_supabase():

    if not SUPABASE_URL or not SUPABASE_KEY:
        raise ValueError("Supabase credentials are missing!")

    # Return a fresh client for each request
    return create_client(
        SUPABASE_URL,
        SUPABASE_KEY
    )
