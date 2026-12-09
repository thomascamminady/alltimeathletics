.PHONY: help sync data lint typecheck test scrape site serve all clean nuke ci-local trigger-update trigger-deploy watch browser-deps test-browser

PORT ?= 8766
# The dataset is published on GitHub Releases, not committed to git.
REPO ?= thomascamminady/alltimeathletics
DATA_URL ?= https://github.com/$(REPO)/releases/latest/download
DATA_DIR ?= data

help:
	@echo "alltimeathletics — local commands"
	@echo
	@echo "  sync           Install/refresh dependencies via uv"
	@echo "  data           Download the latest published parquet + manifest into data/"
	@echo "  lint           Check ruff formatting + lint src, tests, scripts"
	@echo "  typecheck      Run ty against src"
	@echo "  test           Run pytest (needs data/: make data or make scrape)"
	@echo "  browser-deps   Install Chromium for the browser smoke tests"
	@echo "  test-browser   Run only tests/test_browser_smoke.py (needs browser-deps)"
	@echo "  ci-local       lint + typecheck + test (mirrors .github/workflows/ci.yml)"
	@echo "  scrape         Re-scrape + parse locally (uses .cache/, ~2 min cold, secs warm)"
	@echo "  site           Render the static site into ./site/"
	@echo "  serve          Serve ./site/ at http://localhost:$(PORT)"
	@echo "  all            sync + data + ci-local + site"
	@echo "  clean          Remove site/ and data/events/"
	@echo "  nuke           clean + drop .cache/ (forces full re-scrape)"
	@echo
	@echo "GitHub automation (require gh auth):"
	@echo "  trigger-update Run the weekly data refresh workflow now"
	@echo "  trigger-deploy Run the Pages deploy workflow now"
	@echo "  watch          Tail the most recent workflow run"

sync:
	uv sync

data:
	mkdir -p $(DATA_DIR)
	curl -fsSL --retry 3 -o $(DATA_DIR)/alltime_athletics.parquet $(DATA_URL)/alltime_athletics.parquet
	curl -fsSL --retry 3 -o $(DATA_DIR)/manifest.json $(DATA_URL)/manifest.json

lint:
	uv run ruff format --check src tests scripts
	uv run ruff check src tests scripts

typecheck:
	uv run ty check src

test:
	uv run pytest

browser-deps:
	uv run playwright install chromium

test-browser:
	uv run pytest tests/test_browser_smoke.py -v

ci-local: lint typecheck test

scrape:
	uv run python -m alltimeathletics.pipeline --cache_dir .cache

site:
	uv run python -m alltimeathletics.site --out site/

serve:
	@echo "Serving site/ at http://localhost:$(PORT)/  (Ctrl-C to stop)"
	python3 -m http.server $(PORT) --directory site

all: sync data ci-local site
	@echo
	@echo "Done. Run 'make serve' to preview, or 'make site && make serve'."

clean:
	rm -rf site data/events

nuke: clean
	rm -rf .cache

trigger-update:
	gh workflow run update-data.yml

trigger-deploy:
	gh workflow run deploy.yml

watch:
	gh run watch
