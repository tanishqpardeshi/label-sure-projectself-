"""Run smoke and browser checks against a private, disposable Express server."""
import os
import socket
import subprocess
import sys
import tempfile

with tempfile.TemporaryDirectory() as directory, socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    port = str(sock.getsockname()[1])
    sock.close()
    env = dict(os.environ, PORT=port, NODE_ENV="test", ENABLE_DEMO_ACCOUNTS="true",
               LABELSURE_NODE_DATA=directory, LABELSURE_STORAGE="local",
               BASE_URL="http://127.0.0.1:"+port, CAPTURES=directory)
    server = subprocess.Popen(["node", "server.ts"], env=env, stdout=subprocess.PIPE)
    try:
        assert server.stdout.readline()
        subprocess.run([".venv/bin/python", "tests/smoke.py"], env=env, check=True)
        subprocess.run([sys.executable, "tests/browser.py"], env=env, check=True)
    finally:
        server.terminate()
        server.wait()
