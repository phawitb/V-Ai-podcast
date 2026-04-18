#!/usr/bin/env python3
"""Entry point — starts the AI Podcast server."""

import uvicorn
from config import HOST, PORT

if __name__ == "__main__":
    print(f"[Neural Waves] Starting AI Podcast at http://{HOST}:{PORT}")
    print("[Neural Waves] Open your browser to http://localhost:7865")
    uvicorn.run(
        "server:app",
        host=HOST,
        port=PORT,
        log_level="info",
        reload=False,
    )
