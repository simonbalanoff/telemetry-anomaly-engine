.PHONY: pdf preview check-preview clean recorder transfer

pdf:
	mkdir -p build
	tectonic --keep-logs --outdir build main.tex

preview: pdf
	python3 ../python/snapshot_paper.py

check-preview:
	python3 ../python/snapshot_paper.py --check

clean:
	python3 -c "from pathlib import Path; [p.unlink() for p in Path('build').glob('*') if p.is_file()]"

recorder:
	mkdir -p build
	tectonic --keep-logs --outdir build recorder.tex
	cp build/recorder.pdf recorder.pdf

transfer:
	mkdir -p build
	tectonic --keep-logs --outdir build transfer.tex
	cp build/transfer.pdf transfer.pdf

.PHONY: consolidated abstract

consolidated:
	mkdir -p build
	tectonic --keep-logs --outdir build consolidated.tex
	cp build/consolidated.pdf consolidated.pdf

abstract:
	mkdir -p build
	tectonic --keep-logs --outdir build abstract-phm.tex
	cp build/abstract-phm.pdf abstract-phm.pdf
