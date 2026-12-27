import os
import pytest
import psycopg2
import redis

pytestmark = pytest.mark.skipif(os.getenv("UNISPY_TEST_SERVICES") != "1", reason="Requires isolated CI services")

def test_postgres_connection():
    with psycopg2.connect(host="127.0.0.1", dbname="unispy", user="unispy", password="test-only") as conn:
        with conn.cursor() as cursor:
            cursor.execute("SELECT 1")
            assert cursor.fetchone() == (1,)

def test_redis_roundtrip():
    client = redis.Redis(host="127.0.0.1", port=6379)
    try:
        assert client.ping()
        client.set("unispy:ci:probe", b"test", ex=30)
        assert client.get("unispy:ci:probe") == b"test"
    finally:
        client.delete("unispy:ci:probe")
        client.close()
