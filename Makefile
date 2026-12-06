IMAGE := yubi-voice-audit

.PHONY: run local test docker-test

# One-command, end-to-end run (builds container, audits a full day of 100k calls)
run:
	docker build -t $(IMAGE) .
	docker run --rm $(IMAGE)

# Same thing without Docker (needs Python 3.12)
local:
	PYTHONPATH=src python3 -m voiceaudit.run

test:
	python3 -m pytest -q

docker-test:
	docker build -t $(IMAGE) .
	docker run --rm $(IMAGE) python -m pytest -q
