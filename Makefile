.PHONY: run test eval dev docker clean

PYTHON := $(shell if [ -x backend/.venv/bin/python ]; then echo backend/.venv/bin/python; else echo python3; fi)

run:
	@echo "=== VoiceGuard AI: End-to-End Evaluation & Invariant Verification ==="
	PYTHONPATH=src $(PYTHON) scripts/run_eval.py
	PYTHONPATH=src:. $(PYTHON) -m pytest -v

eval:
	PYTHONPATH=src $(PYTHON) scripts/run_eval.py

test:
	node scripts/run_all_tests.mjs

dev:
	npm run dev

docker:
	docker compose up --build

clean:
	rm -f *.db backend/*.db
