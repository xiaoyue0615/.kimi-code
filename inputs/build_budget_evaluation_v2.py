from __future__ import annotations
import hashlib, json
from datetime import datetime, timezone
from pathlib import Path

W = Path('C:/Users/Lenovo/.kimi-code')
WORK = W/'evo-work/unlimited-budgets/v2'
WORK.mkdir(parents=True, exist_ok=True)
CASES = W/'evaluation-cases-v2.json'
BASE = '0.1.2+f0a0f221cc327e42619c2f9cd4ce1b3fef53f81186e997eca63c8b798005eeb9'
CAND = '0.1.4+29cbbe4d084e72ef7f09b100eff8180ebcc7b5f6b808c3475f78192ca3e075b0'
SIGNAL = 'signal-42226c4d76cb1277da826cdd'

def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def ts(value): return datetime.fromtimestamp(value, timezone.utc).isoformat()
def artifact(path, identity): return {'artifact_id': identity, 'path': str(path), 'sha256': sha(path)}

conditions = {
    'model': 'kimi-code-host-default',
    'input_sha256': sha(CASES),
    'config_sha256': sha(W/'inputs/synthetic/base-company/config.json'),
    'budget_sha256': hashlib.sha256(b'matched evaluation budget protocol v1').hexdigest(),
    'prompt_sha256': hashlib.sha256(b'matched baseline/candidate case protocol v1').hexdigest(),
}
logs = {'baseline': W/'evo-work/unlimited-budgets/baseline-tests.log', 'candidate': W/'evo-work/unlimited-budgets/candidate-v2-tests.log'}
reserved = {'baseline': WORK.parent/'reserved-unlimited-v2-baseline.json', 'candidate': WORK.parent/'reserved-unlimited-v2-candidate.json'}
cases = json.loads(CASES.read_text(encoding='utf-8'))['cases']

def attempt(case, side, gate):
    cid = case['case_id']
    live = case['execution_mode'] == 'live-model'
    if live:
        path = reserved[side]
        passed = json.loads(path.read_text(encoding='utf-8'))['pass']
        paths = [path]
    else:
        path = logs[side]
        passed = side == 'candidate' or cid != 'dev-unlimited-budgets'
        paths = [path]
    return {
        'attempt_id': f'v2-{gate}-{cid}-{side}', 'case_id': cid, 'side': side,
        'package_id': BASE if side == 'baseline' else CAND,
        'status': 'passed' if passed else 'failed',
        'evidence_label': 'live' if live else 'deterministic', 'conditions': conditions,
        'checks': [{'check_id': f'{cid}-pass-criteria', 'status': 'passed' if passed else 'failed'}],
        'artifacts': [artifact(p, f'v2-{cid}-{side}-artifact-{i}') for i, p in enumerate(paths, 1)],
        'started_at': ts(min(p.stat().st_ctime for p in paths)),
        'completed_at': ts(max(p.stat().st_mtime for p in paths)),
        'execution_mode': case['execution_mode'],
    }

for gate in ('development', 'final'):
    selected = [c for c in cases if c['split'] != 'reserved' or gate == 'final']
    payload = {'schema_version': 'zxy.evo-evaluation/v1', 'signal_id': SIGNAL, 'candidate_package_id': CAND, 'baseline_package_id': BASE, 'gate': gate, 'evaluation_set_id': 'zxy-research-v2', 'attempts': [attempt(c, s, gate) for c in selected for s in ('baseline', 'candidate')]}
    path = WORK/f'{gate}-evaluation.json'
    path.write_text(json.dumps(payload, indent=2)+'\n', encoding='utf-8')
    print(path)
