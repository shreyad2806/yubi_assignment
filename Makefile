.PHONY: help check

help:
	@echo "VoiceGuard scaffold"
	@echo "  make check  - verify repository scaffold files"

check:
	@test -f README.md
	@test -f SUBMISSION.md
	@test -f docs/product/frontend-design.md
	@echo "Scaffold checks passed."
