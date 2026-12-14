import os

import psycopg
from dotenv import load_dotenv

load_dotenv()  # .env 파일 읽기

with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
    row = conn.execute("SELECT current_user, version();").fetchone()
    print("접속 계정:", row[0])
    print("DB 버전:", row[1])
