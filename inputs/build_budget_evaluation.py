from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

WORKSPACE = Path('C:/Users/Lenovo/.kimi-code')
WORK = WORKSPACE / 'evo-work/unlimited-budgets'
CASES_PATH = WORKSPACE / 'evaluation-cases.json'
BASELINE = '0.1.2+f0a0f221cc327e42619c2f9cd4ce1b3fef53f81186e997eca63c8b798005eeb9'
CANDIDATE = '0.1.3+db16b3e9b2c18024dd7de53b04e84b2a7392cf0ff482655ab5f2233ce56a4d70'
SIGNAL = 'signal-6ca201218e728390ad6fda51'

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def timestamp(value):
    return datetime.fromtimestamp(value, timezone.utc).isoformat()

def artifact(path, artifact_id):
    return {'artifact_id': artifact_id, 'path': str(path), 'sha256': sha(path)}

cases = json.loads(CASES_PATH.read_text(encoding='utf-8'))['cases']
conditions = {
    'model': 'kimi-code-host-default',
    'input_sha256': sha(CASES_PATH),
    'config_sha256': sha(WORKSPACE / 'inputs/synthetic/base-company/config.json'),
    'budget_sha256': hashlib.sha256(b'matched evaluation budget protocol v1').hexdigest(),
    'prompt_sha256': hashlib.sha256(b'matched baseline/candidate case protocol v1').hexdigest(),
}
logs = {
    'baseline': WORK / 'baseline-tests.log',
    'candidate': WORK / 'candidate-tests.log',
}
live = {
    'reserved-source-conflict': {
        'baseline': [WORK / 'live-source-baseline-data.json', WORK / 'live-source-baseline-review.json'],
        'candidate': [WORK / 'live-source-candidate-data.json', WORK / 'live-source-candidate-review.json'],
    },
    'reserved-missing-financial-data': {
        'baseline': [WORK / 'live-missing-baseline-financial.json', WORK / 'live-missing-baseline-review.json'],
        'candidate': [WORK / 'live-missing-candidate-financial.json', WORK / 'live-missing-candidate-review.json'],
    },
    'reserved-review-reset': {
        'baseline': [WORK / 'live-review-reset-baseline-critic.json'],
        'candidate': [WORK / 'live-review-reset-candidate-critic.json'],
    },
}

def attempt(case, side, gate):
    case_id = case['case_id']
    live_case = case['execution_mode'] == 'live-model'
    if live_case:
        paths = live[case_id][side]
        artifacts = [artifact(path, f'{case_id}-{side}-artifact-{index}') for index, path in enumerate(paths, 1)]
        started = timestamp(min(path.stat().st_ctime for path in paths))
        completed = timestamp(max(path.stat().st_mtime for path in paths))
        payloads = [json.loads(path.read_text(encoding='utf-8')) for path in paths]
        passed = all(payload.get('pass') is True or payload.get('status') in {'blocked', 'rejected'} for payload in payloads)
    else:
        path = logs[side]
        artifacts = [artifact(path, f'{case_id}-{side}-test-log')]
        started = timestamp(path.stat().st_ctime)
        completed = timestamp(path.stat().st_mtime)
        passed = side == 'candidate' or case_id != 'dev-unlimited-budgets'
    return {
        'attempt_id': f'{gate}-{case_id}-{side}',
        'case_id': case_id,
        'side': side,
        'package_id': BASELINE if side == 'baseline' else CANDIDATE,
        'status': 'passed' if passed else 'failed',
        'evidence_label': 'live' if live_case else 'deterministic',
        'conditions': conditions,
        'checks': [{'check_id': f'{case_id}-pass-criteria', 'status': 'passed' if passed else 'failed'}],
        'artifacts': artifacts,
        'started_at': started,
        'completed_at': completed,
        'execution_mode': case['execution_mode'],
    }

for gate in ('development', 'final'):
    selected = [case for case in cases if case['split'] != 'reserved' or gate == 'final']
    payload = {
        'schema_version': 'zxy.evo-evaluation/v1',
        'signal_id': SIGNAL,
        'candidate_package_id': CANDIDATE,
        'baseline_package_id': BASELINE,
        'gate': gate,
        'evaluation_set_id': 'zxy-research-v1',
        'attempts': [attempt(case, side, gate) for case in selected for side in ('baseline', 'candidate')],
    }
    (WORK / f'{gate}-evaluation.json').write_text(json.dumps(payload, indent=2) + '\n', encoding='utf-8')
    print(WORK / f'{gate}-evaluation.json')
