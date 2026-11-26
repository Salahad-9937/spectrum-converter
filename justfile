# Python executable used to create the virtual environment.
system_python := if os() == "windows" { "py -3" } else { "python3" }
# Python executable inside the project virtual environment.
venv_python := if os() == "windows" { ".venv/Scripts/python.exe" } else { ".venv/bin/python" }

# Show available tasks
default:
    @just --list

# Create the virtual environment and install the project with development tools.
install-dev:
    {{system_python}} -m venv .venv
    {{venv_python}} -m pip install --upgrade pip
    {{venv_python}} -m pip install -e ".[dev]"

# Run static checks. Run `just install-dev` once before the first use.
check:
    {{venv_python}} -m ruff check src tests scripts
    {{venv_python}} -m compileall -q src

# Run tests. Run `just install-dev` once before the first use.
test:
    {{venv_python}} -m pytest -v

scan path=".":
    {{venv_python}} -m spectrum_tool scan "{{path}}"

convert path=".":
    {{venv_python}} -m spectrum_tool convert "{{path}}"

convert-events path=".":
    {{venv_python}} -m spectrum_tool convert "{{path}}" --events

inspect-sp3 path:
    {{venv_python}} -m spectrum_tool inspect-sp3 "{{path}}"

build:
    {{venv_python}} scripts/build_portable.py

clean:
    {{venv_python}} -c "import shutil; shutil.rmtree('build', ignore_errors=True); shutil.rmtree('dist', ignore_errors=True)"
