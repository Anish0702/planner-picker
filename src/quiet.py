"""Keep logs readable.

The ompl 2.0.1 wheel's nanobind bindings print dozens of "nanobind: leaked N
instances/types/functions" lines when the interpreter shuts down. They are harmless
(the process is exiting) but they bury real output, and every worker prints them.
"""

from __future__ import annotations

import atexit
import os
import sys

_registered = False


def mute_exit_leak_reports() -> None:
    """Point stderr at /dev/null at the very end of interpreter shutdown.

    Python atexit handlers run before nanobind's leak check, so muting from one hides
    exactly the leak report. Uncaught exceptions print their traceback before atexit
    runs, so real errors still show.
    """
    global _registered
    if _registered:
        return
    _registered = True

    def _mute() -> None:
        sys.stdout.flush()
        sys.stderr.flush()
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, 2)

    atexit.register(_mute)
