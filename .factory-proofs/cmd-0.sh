APM_REAL_HOME_GUARD=0 uv run --extra dev python proofs_7809/minimal_graph.py "$(uv run --extra dev which apm)" "$(mktemp -d)/w"
