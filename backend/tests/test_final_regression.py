"""Final regression: generated data must survive Python process/hash randomization."""

import json
import os
from pathlib import Path
import subprocess
import sys
import unittest


class CrossProcessDeterminismTests(unittest.TestCase):
    def test_sha256_payload_digest_survives_process_restart(self):
        script = """
import hashlib, json
from app.adapters.mock_data_adapter import MockDataAdapter, PRESETS
adapter = MockDataAdapter()
symbols = [*PRESETS, '600000', '301123', '920001']
payload = {symbol: {
    'quote': adapter.quote(symbol),
    'history': {period: adapter.history(symbol, period) for period in ('1D','5D','1M','1Y')}
} for symbol in symbols}
encoded = json.dumps(payload, sort_keys=True, ensure_ascii=True).encode('utf-8')
print(json.dumps({'symbols': len(symbols), 'sha256': hashlib.sha256(encoded).hexdigest()}))
"""
        results = []
        for hash_seed in ('1', '999'):
            result = subprocess.run(
                [sys.executable, '-c', script],
                cwd=Path(__file__).resolve().parents[1],
                env={**os.environ, 'PYTHONHASHSEED': hash_seed},
                text=True, capture_output=True, check=True, timeout=30,
            )
            results.append(json.loads(result.stdout))
        self.assertEqual(results[0], results[1])
        self.assertEqual(results[0]['symbols'], 10)
        print('Cross-process deterministic payload:', json.dumps(results[0]), flush=True)


if __name__ == '__main__':
    unittest.main()
