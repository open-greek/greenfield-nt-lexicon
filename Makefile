.PHONY: build clean test

KINDLING ?= kindling-cli

build:
	python3 scripts/build_dictionary.py --kindling-bin "$(KINDLING)"

test:
	python3 -m unittest discover -s tests -v

clean:
	rm -rf build dist

