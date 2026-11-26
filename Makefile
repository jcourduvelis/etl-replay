WORK ?= $(CURDIR)/work
PARALLEL ?= 6
VENV ?= $(CURDIR)/.venv
VENV_SMOKE ?= $(CURDIR)/.venv-smoke
PY := $(VENV)/bin/python
PY_SMOKE := $(VENV_SMOKE)/bin/python
export PATH := $(VENV)/bin:$(PATH)
.PHONY: all reproduce tool-tests unit-tests smoke venv venv-smoke setup run compare
all: tool-tests reproduce          ## everything: tool unit tests + smoke suite, then the full study

reproduce: venv setup run compare  ## STUDY ONLY: 267 dbt runs, all study results, compare to expected/ (~1-1.5 h)
tool-tests: unit-tests smoke       ## TOOL ONLY: 8 unit tests + 10 smoke cases (regenerates results/tool_smoke/, ~10 min)

venv:
	test -x $(PY) || python3 -m venv $(VENV)
	$(PY) -m pip install -q -r requirements.txt
venv-smoke:
	test -x $(PY_SMOKE) || python3 -m venv $(VENV_SMOKE)
	$(PY_SMOKE) -m pip install -q -r requirements-smoke.txt
setup: venv
	WORK=$(WORK) scripts/setup.sh
run:
	WORK=$(WORK) PARALLEL=$(PARALLEL) scripts/run_all.sh
compare:
	$(PY) scripts/compare.py
unit-tests: venv
	$(PY) tools/tests/test_order_check.py
smoke: setup venv-smoke
	WORK=$(WORK) PY_STUDY=$(PY) PY_SMOKE=$(PY_SMOKE) scripts/smoke.sh
