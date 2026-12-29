#!/bin/sh
# Put together the static site in _site. Run it from the project folder.
set -eu
rm -rf _site
mkdir -p _site/tubesift _site/.streamlit
cp site/index.html app.py sample.json _site/
cp .streamlit/config.toml _site/.streamlit/
cp src/tubesift/*.py _site/tubesift/
if [ -f example.json ]; then cp example.json _site/; fi
cd _site
find . -name '*.py' -o -name '*.json' -o -name '*.toml' | sed 's|^\./||' | sort |
  python3 -c 'import json, sys; print(json.dumps(sys.stdin.read().split()))' > ../files.tmp
mv ../files.tmp files.json
