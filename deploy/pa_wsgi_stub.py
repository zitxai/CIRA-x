"""The file a shared Python host imports as its WSGI entry point.

Copy this over the host's generated WSGI configuration file. It puts this checkout on the
import path and hands over to deploy/wsgi.py, which adapts app.py to WSGI without changing it.
"""
import sys

sys.path.insert(0, "/home/ciraxai/app")

from deploy.wsgi import application  # noqa: E402,F401
