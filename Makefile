SHELL := bash
SRC := $(shell find compiler std tools -name '*.lun') boot/seed.py boot/bootstrap.sh
VERSION = $(shell bin/lunula --version | cut -d' ' -f2)
NAME = lunula-$(VERSION)-$(shell uname -s | tr A-Z a-z)-$(shell uname -m)
N ?= 2000

.PHONY: all test fuzz bench bench-rust web dist clean
.DELETE_ON_ERROR:

all: bin/lunula            ## build bin/lunula, bin/lisp, bin/lunula-hot and bin/lunula-lsp

bin/lunula: $(SRC)
	boot/bootstrap.sh

test: bin/lunula           ## run every test group
	tests/all.sh

fuzz: bin/lunula           ## fuzz the verifier longer: make fuzz N=10000
	python3 tests/fuzz.py $(N)

bench: bin/lunula          ## time the benchmarks
	@set -eo pipefail; for f in bench/*.lun; do b=build/$$(basename $$f .lun); bin/lunula build $$f -o $$b; echo "== $$f"; (time -p $$b) 2>&1 | grep -v '^sys'; done

bench-rust: bin/lunula     ## compare the benchmarks with Rust (needs rustc)
	python3 bench/compare.py

web: bin/lunula            ## the home page and the tutorial with the compiler as wasm, in build/web: any web server can show it
	rm -rf build/web && mkdir -p build/web
	cp -R web/*.html web/*.css web/*.js web/home build/web/
	cp docs/TUTORIAL.md build/web/tutorial.md
	@for f in tools/web:lunula examples/counter:counter; do \
	  bin/lunula build --target wasm32 $${f%:*}.lun -o build/web/$${f#*:}.wasm 2> build/web.log || { cat build/web.log; exit 1; }; done
	@echo "now: python3 -m http.server -d build/web 8000      and open http://localhost:8000"

dist: bin/lunula web       ## pack a release archive (see docs/RELEASING.md)
	@grep -q '^## \[$(VERSION)\]' CHANGELOG.md || { echo "CHANGELOG.md has no section for $(VERSION)" >&2; exit 1; }
	rm -rf build/$(NAME) && mkdir -p build/$(NAME)
	cp -R bin std docs examples build/web README.md CHANGELOG.md LICENSE build/$(NAME)/
	COPYFILE_DISABLE=1 tar -czf build/$(NAME).tar.gz -C build $(NAME)
	@cd build && shasum -a 256 $(NAME).tar.gz | tee $(NAME).tar.gz.sha256
	@T=$$(mktemp -d) && tar -xzf build/$(NAME).tar.gz -C $$T && ln -s $$T/$(NAME)/bin/lunula $$T/lunula && \
	  (cd / && $$T/lunula run $$T/$(NAME)/examples/hello.lun > /dev/null); r=$$?; rm -rf $$T; \
	  [ $$r = 0 ] && echo "the archive works in an empty folder"; exit $$r

clean:                     ## remove everything that is built
	rm -rf build bin web/*.wasm
