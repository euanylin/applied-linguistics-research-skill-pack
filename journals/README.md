# Journal records

English | [简体中文](README.zh-CN.md)

Use a journal record when checking a submission or comparing a manuscript against a journal profile. The JSON files store rule provenance and applicability. Where a record defines `build_scope`, it also specifies the intended corpus selection.

| Journal | Record |
| --- | --- |
| Language Testing | [language-testing.json](language-testing.json) |
| 外语教育研究前沿 | [foreign-language-education-in-china.json](foreign-language-education-in-china.json) |
| System | [system.json](system.json) |
| Applied Linguistics | [applied-linguistics.json](applied-linguistics.json) |

## Check submission requirements

1. Identify the journal’s official article type and submission stage. Record the manuscript language, the instructions language, and the required submission language separately.
2. Read the applicable rule’s requirement status, value, source URL and location, date checked, and verification status. A mandatory rule supports a compliance decision only when it is applicable and verified. Keep recommendations optional. Treat null values, conflicts, and inaccessible instructions as unresolved.
3. Recheck the official instructions for a submission decision. Use the journal’s specified counting unit and scope, and list any material that was unavailable. When the journal leaves a detail unspecified, label any local preparation estimate and retain the formal question as unresolved.

The [submission procedure](../references/submission-checks.md) covers counting, anonymity, disclosures, and references.

## Build and apply a corpus profile

Use [BUILD](../references/journal-build.md) to screen comparable full texts and record exclusions, provenance, denominators, and source locations. A selection plan or discovery record does not establish eligibility. Include language, research orientation, design, article type, and study tags when matching the selection. Official submission rules may apply across multiple corpus scopes.

Use [APPLY](../references/journal-apply.md) to compare the manuscript with a matching profile. An eligible pool of fewer than 15 papers supports normative checks only. Pools of 15–29 are exploratory, 30–59 standard, and 60 or more extended. Each descriptive metric also needs a reviewed pool, a reviewed metric, and an effective sample of at least 15 matching non-synthetic papers. Quartiles and recurring rhetorical moves describe a sample and carry no submission authority.
