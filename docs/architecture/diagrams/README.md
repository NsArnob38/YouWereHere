# UML and data diagrams

Mermaid source files are reviewable alongside the contracts. Open them in a Mermaid-capable viewer; the [validation record](../../planning/PHASE_1_REPORT.md) distinguishes syntax checks from rendered review.

- [Components](components.mmd): deployment and inward dependencies
- [Class contracts](classes.mmd): domain interfaces and adapter substitutions
- [Ingestion sequence](ingestion.mmd): auth, dedup, atomic persistence
- [Resume sequence](resume.mmd): explicit user command and verification
- [State machine](state.mmd): observation lifecycle
- [ERD](erd.mmd): physical entity relationships; full constraints are in SQL
