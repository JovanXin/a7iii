#!/bin/sh
# ibis-report.sh FILE.MLG [more files or folders]  |  ibis-report.sh --compare ON_FOLDER OFF_FOLDER
here=$(cd "$(dirname "$0")" && pwd)
exec "$here/../../re_venv/bin/python" "$here/ibis_report.py" "$@"
