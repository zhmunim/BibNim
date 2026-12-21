"""Generate the synthetic demo dataset: python examples/make_demo_data.py demo"""

import sys

from bibnim.datasets import make_demo_data

if __name__ == "__main__":
    print(make_demo_data(*(sys.argv[1:2] or ["bibnim_demo"])))
