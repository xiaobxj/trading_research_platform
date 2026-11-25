import json
import sys
import resource
from backtest.engine import simulate

if __name__ == "__main__":
    try:
        resource.setrlimit(resource.RLIMIT_CPU, (75, 80))
        print(json.dumps(simulate(**json.load(sys.stdin)), allow_nan=False))
    except Exception as error:
        print(type(error).__name__ + ": " + str(error), file=sys.stderr)
        sys.exit(1)
