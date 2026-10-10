# Build and upload to PyPI. Run scripts/check.ps1 first; confirm the name is free.
$ErrorActionPreference = "Stop"

Remove-Item -Recurse -Force dist -ErrorAction SilentlyContinue
python -m build
python -m twine check dist/*
python -m twine upload dist/*
