import logging, sys
logging.basicConfig(stream=sys.stdout, level=logging.INFO, format="LOG %(levelname)s %(message)s")
log = logging.getLogger("fake")
