#!/usr/bin/env python3
import os, sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
os.chdir(BASE_DIR)
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

if __name__ == "__main__":
    try:
        from engine.render import qdot_exchange_ui as main
        if hasattr(main, "main"):
            main.main()
    except Exception as e:
        print(f"[QDotMarket_exec Error] {e}")
        raise
