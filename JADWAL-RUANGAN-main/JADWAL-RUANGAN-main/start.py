"""Start both local servers: python start.py. Stop with Ctrl+C."""
from pathlib import Path
import os
import subprocess
import sys
import time

if __name__ == '__main__':
    os.chdir(Path(__file__).resolve().parent)
    children = []
    try:
        for script in ['api.py', 'web_dashboard.py']:
            children.append(subprocess.Popen([sys.executable, script]))
        print('Dashboard: http://127.0.0.1:5001', flush=True)
        while all(p.poll() is None for p in children):
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        for child in children:
            if child.poll() is None:
                child.terminate()
        for child in children:
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill(); child.wait()
