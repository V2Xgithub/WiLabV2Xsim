"""WiLabV2Xsim: open-source Python simulator of V2X networks."""

import logging

__version__ = "7.0.0b1.dev0"

# The package logs through ``logging.getLogger("wilabv2xsim")`` and leaves the handlers to the
# application: ``logging.basicConfig(level=logging.INFO)`` shows the start and end of every run.
logging.getLogger(__name__).addHandler(logging.NullHandler())
