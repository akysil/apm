APM_REAL_HOME_GUARD=0 uv run --extra dev python proofs_7809/refused_promotions.py "$(uv run --extra dev which apm)" "$(mktemp -d)/w"
