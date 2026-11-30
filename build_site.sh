#!/bin/sh
# Puts the page and the latest model output together in _site/ (what GitHub Pages serves).
set -e
rm -rf _site
mkdir -p _site
cp -r web/. _site/
touch _site/.nojekyll
