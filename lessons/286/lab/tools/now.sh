#!/bin/bash
# The time with milliseconds (macOS date has no %N).
python3 -c 'import time; t = time.time(); print(time.strftime("%H:%M:%S", time.localtime(t)) + ".%03d" % (t % 1 * 1000))'
