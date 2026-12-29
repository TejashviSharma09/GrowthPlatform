# Task 0.7 — Typed industry packs

Install the isolated demo dependency in a venv using
`python -m pip install -r phase0/requirements.txt`. Load the JSON files with
Pydantic; extra fields, unsupported keys, duplicate options and wrong intake
values fail closed. Each pack has a version, terminology, two synthetic
select fields, outcome and a simulated preview. No arbitrary code or URLs.
The same lead model handles either pack; each lead stores the pack version.

These are deliberately limited prototypes of the manifest in the roadmap:
future typed registry, capability/permission intersection, version migration,
branch policies and capacity strategies belong in later phases. A pack never
grants authorization. No live customer data, free-form text or integrations.
Run `python -m unittest discover -s tests -v`.
Learn: Pydantic validation, immutable schema, config strategy, versioning.
