import os

# Tests drop and recreate tables. Force the throwaway test DB so running pytest
# never wipes the seeded development database.
os.environ["APP_ENV"] = "test"
