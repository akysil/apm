APM_REAL_HOME_GUARD=0 uv run --extra dev pytest tests/integration/test_prune_transitive_local_orphan_lifecycle.py -n 0 -p no:cacheprovider -q -k keeps_the_chain_when_install_would_record
