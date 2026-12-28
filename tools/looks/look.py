"""Start of the tool; ../../add-look.sh calls it. Guide: README.md"""
import sys

from camlooks.main import main

sys.exit(main(sys.argv[1:]))
