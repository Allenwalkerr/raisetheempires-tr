"""Run empires-server.py as if it were the PyInstaller onefile exe located in the current directory."""
import os, runpy, sys
src = os.environ["RTE_SRC"]
sys.path.insert(0, src)
sys.frozen = True
sys._MEIPASS = os.path.join(os.environ.get("TMPDIR", "/tmp"), "_MEI_fake")
sys.executable = os.path.join(os.getcwd(), "empires-server.exe")
sys.argv[0] = sys.executable
runpy.run_path(os.path.join(src, "empires-server.py"), run_name="__main__")
