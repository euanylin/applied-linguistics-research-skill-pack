# Project conventions

- Use [the original product plan](应用语言学研究技能包方案.md) as the design basis. Complete and accept stage one before expanding.
- Base acceptance on task behavior, evidence accuracy, output contracts, and file protection.
- Follow the [long-term project scope](docs/ROADMAP.md#long-term-project-scope). Omit the three permanently excluded activities from future tasks, acceptance gates and gap reports.
- Write all skills, shared rules, UI metadata, and behavioral case definitions in English. Maintain explanatory documentation such as README and status pages in English with a matching `*.zh-CN.md` companion; keep both versions synchronized and link them to each other. Preserve the original Chinese product plan and historical test artifacts as source records.
- Keep `skills/*/SKILL.md` concise. Store shared protocols and field/method rules in the root `references/` directory; relative links must resolve.
- This repository is the source pack. Use the complete project-local distribution for installations and keep the user's global configuration intact. See the [installation guide](docs/INSTALL.md).
- During development, keep one local installer at `outputs/distribution/applied-linguistics-skills.pyz`. Assign a release number only when the user requests one.
- Protect research facts and original manuscripts. Do not mark unverified journal rules, sources, or model outputs as passed.
- Scripts use the Python 3.10+ standard library. Run `python3 -m unittest discover -s tests -v`; new branches need corresponding behavioral tests.
- Clearly label test fixtures as synthetic. Keep script tests, model behavioral tests, and human acceptance distinct; none substitutes for another.
- Do not commit or publish unpublished manuscripts, restricted full texts, or private outputs. Do not select a project license without authorization.
