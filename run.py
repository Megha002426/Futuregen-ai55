import sys
import os
import webbrowser
import time
import threading

# Force UTF-8 output on Windows
if sys.stdout.encoding != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

BASE = os.path.dirname(os.path.abspath(__file__))

def main():
    print("=" * 55)
    print("  GuardianAI - Safety & Security System")
    print("=" * 55)

    # Create required directories
    os.makedirs(os.path.join(BASE, "backend", "known_faces"), exist_ok=True)

    print("\nStarting server at http://localhost:8000")
    print("Press Ctrl+C to stop\n")

    def open_browser():
        time.sleep(2.5)
        webbrowser.open("http://localhost:8000")

    threading.Thread(target=open_browser, daemon=True).start()

    import uvicorn
    uvicorn.run(
        "backend.main:app",
        host="0.0.0.0",
        port=8000,
        reload=False,
        log_level="info"
    )

if __name__ == "__main__":
    main()
