---
name: start
description: Start, resume, or control an evidence-linked ZXY Research run
---

This build is a host-capability probe, not the research workflow. Run this exact Bash command and return its JSON without claiming research completion:

```bash
python "${KIMI_SKILL_DIR}/../../runtime/cli.py" host-probe --skill-dir "${KIMI_SKILL_DIR}" --output "${ZXY_PROBE_DIR}/skill-path.json"
```
