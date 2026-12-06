"""Materialize reusable local role cards and Codex-compatible skill drafts.
No network, no dependencies, no execution of agents, no data ingestion.
Default destinations .agents/skills, .codex/agents and .agent-os/roles; never overwrite existing
files without --replace (review diff first)."""
from pathlib import Path
import argparse
import json
import re
import tomllib

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "governance" / "agent_workflow_catalog_v1.json"

def load_catalog(path=CATALOG):
    data = json.loads(path.read_text(encoding="utf-8"))
    roles, skills = data["agents"], data["skills"]
    ids = {x["id"] for x in skills}
    if len(roles) != 12 or len(skills) != 12 or len(ids) != 12:
        raise ValueError("Catalog count or duplicate skills")
    if len({r["id"] for r in roles}) != 12:
        raise ValueError("Duplicate roles")
    for role in roles:
        if not role["skills"] or not set(role["skills"]) <= ids:
            raise ValueError("Unresolved skill: " + role["id"])
    for skill in skills:
        for key in ("inputs", "procedure", "output", "acceptance"):
            if not skill.get(key):
                raise ValueError("Missing skill contract: " + skill["id"])
    return data

def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")

def render(data, root):
    files = {}
    for skill in data["skills"]:
        name = slug(skill["id"] + "-" + skill["name"])
        desc = skill["name"] + ". Use when performing " + skill["name"] + " under AI-WORKFLOW-001."
        front = "---\nname: " + name + "\ndescription: " + json.dumps(desc, ensure_ascii=False) + "\n---\n"
        files[root / ".agents" / "skills" / name / "SKILL.md"] = front + "\n# " + skill["name"] + "\n\nRead AGENTS.md and docs/AI-WORKFLOW-001.md first. Respect the project's existing gates.\n\n## Inputs\n" + skill["inputs"] + "\n\n## Procedure\n" + skill["procedure"] + "\n\n## Deliverable\n" + skill["output"] + "\n\n## Acceptance\n" + skill["acceptance"] + "\n\nRecord sources, versions, executed tests, limitations and next action. Do not claim execution without evidence.\n"
    for role in data["agents"]:
        files[root / ".agent-os" / "roles" / (role["id"] + ".md")] = "# " + role["id"] + " — " + role["name"] + "\n\nMission: " + role["mission"] + "\n\nSkills: " + ", ".join(role["skills"]) + "\n\nPermissions: " + role["permissions"] + "\n\nRead AGENTS.md and AI-WORKFLOW-001 before starting. Define scope, allowed data, budget and acceptance criteria; return artifact, provenance, tests, limitations, reviewer, status and next action. Do not initiate other agents or external actions unless supported and authorized.\n"
        agent_name = slug(role["id"] + "-" + role["name"]).replace("-", "_")
        instructions = (
            "Read AGENTS.md and docs/AI-WORKFLOW-001.md before starting. "
            + "Mission: " + role["mission"] + ". Skills: " + ", ".join(role["skills"]) + ". "
            + role["permissions"] + ". "
            + "Load the relevant SKILL.md, use allowed data only, and return evidence, tests, limitations and next action. "
            + "No claim of execution without proof. Review roles must not edit the implementation they review. "
            + "No new subagents, external communication, or spending unless the parent explicitly authorizes it. "
            + "The parent must enforce permissions and budgets; instructions do not replace sandbox controls."
        )
        config = "\n".join(
            key + " = " + json.dumps(value, ensure_ascii=False)
            for key, value in {
                "name": agent_name,
                "description": role["name"] + ": " + role["mission"],
                "developer_instructions": instructions,
            }.items()
        ) + "\n"
        tomllib.loads(config)
        files[root / ".codex" / "agents" / (agent_name + ".toml")] = config
    if len(files) != 36:
        raise ValueError("Unexpected generated file count")
    return files

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Validate catalog and render in memory only")
    parser.add_argument("--replace", action="store_true", help="Allow replacing generated files after inspection")
    args = parser.parse_args()
    data = load_catalog()
    files = render(data, ROOT)
    conflicts = [str(p.relative_to(ROOT)) for p, value in files.items() if p.exists() and p.read_text(encoding="utf-8") != value]
    if conflicts and not args.replace:
        raise SystemExit("Existing changed files; inspect before --replace: " + ", ".join(conflicts))
    if not args.check:
        for p, value in files.items():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(value, encoding="utf-8")
    print(f"{len(data['skills'])} skill drafts, {len(data['agents'])} role cards, 12 custom agent TOML profiles; " + ("validated in memory" if args.check else "materialized; not deployed"))

if __name__ == "__main__":
    main()
