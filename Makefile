PY ?= python3

.PHONY: all data extract analyze figures dashboard notebook readme test clean

all: data extract analyze figures dashboard notebook readme

data:
	$(PY) data/download_raw.py

extract:
	PYTHONPATH=src $(PY) -m evm.extract

analyze:
	PYTHONPATH=src $(PY) -m evm.analyze

figures:
	PYTHONPATH=src $(PY) -m evm.figures

dashboard:
	PYTHONPATH=src $(PY) -m evm.dashboard

notebook:
	$(PY) scripts/build_notebook.py
	cd notebooks && jupyter nbconvert --to notebook --execute --inplace evm_analysis.ipynb

readme:
	$(PY) scripts/build_readme.py

test:
	$(PY) -m unittest discover -s tests -v

clean:
	rm -rf src/evm/__pycache__ tests/__pycache__ notebooks/.ipynb_checkpoints
