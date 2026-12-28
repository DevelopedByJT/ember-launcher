"""Starts a program with a game's launch options on the end. Used by stores.py.

    append.py '["-windowed"]' umu-run Game.exe ...
"""

import json
import os
import sys

if __name__ == "__main__":
    options, *command = sys.argv[1:]
    os.execvp(command[0], [*command, *json.loads(options)])
