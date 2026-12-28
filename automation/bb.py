"""Compatibilidade com o nome antigo: o comando agora é meshrelay.py."""
import os, runpy
runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "meshrelay.py"), run_name=__name__)
