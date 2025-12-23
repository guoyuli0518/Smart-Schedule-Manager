import threading
import time
import uvicorn
import webview
import sys
import os

# Ensure we can import backend_api
sys.path.append(os.getcwd())
from backend_api import app

def start_server():
    """Starts the FastAPI server."""
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="info")

def main():
    # Start API in a separate thread
    t = threading.Thread(target=start_server, daemon=True)
    t.start()
    
    # Wait a bit for server to start
    time.sleep(1)

    # Create window
    import random
    cb = random.randint(1000, 9999)
    webview.create_window(
        title="Smart Schedule Manager", 
        url=f"http://127.0.0.1:8000/web/index.html?cb={cb}", 
        width=1200, 
        height=800,
        resizable=True
    )
    
    # Start webview (this blocks main thread)
    webview.start(debug=True)

if __name__ == "__main__":
    main()
