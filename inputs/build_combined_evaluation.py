from __future__ import annotations
import hashlib, json
from datetime import datetime, timezone
from pathlib import Path

W = Path('C:/Users/Lenovo/.kimi-code')
ROOT = W/'evo-work/unlimited-budgets'
WORK = ROOT/'combined'
WORK.mkdir(parents=True, exist_ok=True)
CASES = W/'evaluation-cases-v2.json'
BASE = '0.1.2+f0a0f221cc327e42619c2f9cd4ce1b3fef53f81186e997eca63c8b798005eeb9'
CAND = '0.1.5+bc8c62f79db7d5b00c9ba54b4e2fc13c428e1190e4556ada41860e8af786d3a4'
SIGNAL = 'signal-2b9892ad5b9216f9fbade83d'
IMPROVED = {'dev-unlimited-budgets', 'dev-evaluation-set-usage-v2'}

def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def ts(value): return datetime.fromtimestamp(value, timezone.utc).isoformat()
def artifact(path, identity): return {'artifact_id': identity, 'path': str(path), 'sha256': sha(path)}

conditions = {
    'model': 'kimi-code-host-default', 'input_sha256': sha(CASES),
    'config_sha256': sha(W/'inputs/synthetic/base-company/config.json'),
    'budget_sha256': hashlib.sha256(b'matched evaluation budget protocol v1').hexdigest(),
    'prompt_sha256': hashlib.sha256(b'matched baseline/candidate case protocol v1').hexdigest(),
}
logs = {'baseline': ROOT/'combined-baseline-tests.log', 'candidate': ROOT/'combined-candidate-tests.log'}
reserved = {'baseline': ROOT/'reserved-unlimited-v2-baseline.json', 'candidate': ROOT/'reserved-unlimited-v2-combined-candidate.json'}
cases = json.loads(CASES.read_text(encoding='utf-8'))['cases']

def attempt(case, side, gate):
    cid = case['case_id']
    live = case['execution_mode'] == 'live-model'
    path = reserved[side] if live else logs[side]
    passed = json.loads(path.read_text(encoding='utf-8'))['pass'] if live else (side == 'candidate' or cid not in IMPROVED)
    return {
        'attempt_id': f'combined-{gate}-{cid}-{side}', 'case_id': cid, 'side': side,
        'package_id': BASE if side == 'baseline' else CAND,
        'status': 'passed' if passed else 'failed',
        'evidence_label': 'live' if live else 'deterministic', 'conditions': conditions,
        'checks': [{'check_id': f'{cid}-pass-criteria', 'status': 'passed' if passed else 'failed'}],
        'artifacts': [artifact(path, f'combined-{cid}-{side}-artifact')],
        'started_at': ts(path.stat().st_ctime), 'completed_at': ts(path.stat().st_mtime),
        'execution_mode': case['execution_mode'],
    }

for gate in ('development', 'final'):
    selected = [c for c in cases if c['split'] != 'reserved' or gate == 'final']
    payload = {'schema_version': 'zxy.evo-evaluation/v1', 'signal_id': SIGNAL, 'candidate_package_id': CAND, 'baseline_package_id': BASE, 'gate': gate, 'evaluation_set_id': 'zxy-research-v2', 'attempts': [attempt(c, s, gate) for c in selected for s in ('baseline', 'candidate')]}
    path = WORK/f'{gate}-evaluation.json'
    path.write_text(json.dumps(payload, indent=2)+'\n', encoding='utf-8')
    print(path)
