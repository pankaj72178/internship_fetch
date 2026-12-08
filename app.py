"""app.py - read-only API. Run: uvicorn app:app --reload"""
import os
import sqlite3

from fastapi import FastAPI, HTTPException, Query

import store

app = FastAPI(title="Internship finder")


@app.get("/internships")
def internships(q: str = Query("", max_length=100), limit: int = Query(50, ge=1, le=200)):
    # Only checked ("ok") records are ever served. Rejected, needs_review,
    # incomplete and expired records stay hidden; there is no way to ask for them.
    if not os.path.exists(store.DB_PATH):
        raise HTTPException(503, "no data yet - run pipeline.py first")
    try:
        conn = store.connect_readonly()
    except sqlite3.Error:
        raise HTTPException(503, "database unavailable")
    try:
        return store.search(conn, q=q, status="ok", limit=limit)
    except sqlite3.OperationalError:  # e.g. table not created yet
        raise HTTPException(503, "no data yet - run pipeline.py first")
    finally:
        conn.close()
