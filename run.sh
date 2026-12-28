#!/bin/sh
set -eu
python3 -m unittest -v >tests.log 2>&1
python3 engine.py > run.log
python3 score.py >> run.log
python3 summarize.py >> run.log
python3 diagnose.py > evidence.txt
python3 verify.py >> run.log
python3 build.py
