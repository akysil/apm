APM_REAL_HOME_GUARD=0 uv run --extra dev pytest tests/integration/test_prune_generated_local_graphs.py -n 0 -p no:cacheprovider -q -k 'names_a_blocked_promotion and not control'
