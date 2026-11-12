"""Emulator harness only: start empires-server with AMF object references turned off (Ruffle cannot read them yet).
The server code is not changed; only the encoder never writes a back reference, so a shared object is written again."""
import runpy, sys
import pyamf.codec
pyamf.codec.Context.getObjectReference = lambda self, obj: -1
sys.argv = ["empires-server.py"] + sys.argv[1:]
runpy.run_path("empires-server.py", run_name="__main__")
