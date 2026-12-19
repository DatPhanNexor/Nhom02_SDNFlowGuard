"""Validate .agent workspace structure, frontmatter, rule budget, and MCP schema."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AGENT = ROOT / ".agent"

EXPECTED_RULES = {
    "engineering-standards.md", "network-security.md", "sdn-openflow.md",
    "real-data-integrity.md", "database-consistency.md", "api-contracts.md",
    "frontend-quality.md", "testing-and-verification.md", "devsecops.md",
    "token-efficiency.md",
}
EXPECTED_SKILLS = {
    "sdn-network-engineering", "tcp-ip-network-analysis", "openflow-onos-engineering",
    "mininet-openvswitch", "network-telemetry", "intrusion-detection",
    "soc-siem-engineering", "elasticsearch-logstash-kibana", "network-evidence-correlation",
    "defensive-policy-engineering", "python-flask-backend", "react-frontend",
    "sqlite-data-engineering", "api-security-owasp", "docker-devsecops",
    "observability-sre", "performance-profiling", "automated-testing",
    "architecture-code-review", "technical-documentation",
}

errors = []
if not (ROOT / "AGENTS.md").is_file():
    errors.append("Missing root AGENTS.md adapter")

rules_dir = AGENT / "rules"
found_rules = {p.name for p in rules_dir.glob("*.md")} if rules_dir.is_dir() else set()
missing_rules = EXPECTED_RULES - found_rules
if missing_rules:
    errors.append(f"Missing rules: {sorted(missing_rules)}")

total_rule_bytes = 0
for p in sorted(rules_dir.glob("*.md")):
    txt = p.read_text(encoding="utf-8")
    b = len(txt.encode("utf-8"))
    total_rule_bytes += b
    if b > 24000:
        errors.append(f"Rule exceeds 24KB limit: {p.name} ({b} bytes)")
    if not txt.startswith("---"):
        errors.append(f"Rule missing frontmatter: {p.name}")

skills_dir = AGENT / "skills"
found_skills = {p.parent.name for p in skills_dir.glob("*/SKILL.md")} if skills_dir.is_dir() else set()
missing_skills = EXPECTED_SKILLS - found_skills
if missing_skills:
    errors.append(f"Missing skills: {sorted(missing_skills)}")

for sk in sorted(skills_dir.glob("*/SKILL.md")):
    txt = sk.read_text(encoding="utf-8")
    if not txt.startswith("---") or "name:" not in txt or "description:" not in txt:
        errors.append(f"Skill missing YAML frontmatter name/description: {sk}")

mcp_path = AGENT / "mcp.json"
try:
    mcp = json.loads(mcp_path.read_text(encoding="utf-8"))
    if not isinstance(mcp.get("mcpServers"), dict):
        errors.append(".agent/mcp.json missing mcpServers object")
except Exception as exc:
    errors.append(f"Invalid .agent/mcp.json: {exc}")

workflows_count = len(list((AGENT / "workflows").glob("*.md")))
subagents_count = len(list((AGENT / "subagents").glob("*.md")))

if errors:
    for e in errors:
        print("FAIL:", e)
    sys.exit(1)

print(
    f"PASS: .agent validated | rules={len(found_rules)} ({total_rule_bytes}B) "
    f"| skills={len(found_skills)} | workflows={workflows_count} | subagents={subagents_count} | mcpServers={len(mcp['mcpServers'])}"
)
