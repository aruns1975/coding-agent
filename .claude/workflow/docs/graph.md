# Workflow graph

Generated from the compiled LangGraph by `sdlc-workflow graph --output docs/graph.md`; do not edit by hand. Solid edges are fixed; dashed edges are routing decisions (`clarify` and `gate` return `Command(goto=...)`, `coding` loops once per use case).

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	setup(setup)
	requirement(requirement)
	architecture(architecture)
	integration_tests(integration_tests)
	coding(coding)
	review(review)
	it_run(it_run)
	clarify(clarify)
	gate(gate)
	finish(finish)
	__end__([<p>__end__</p>]):::last
	__start__ --> setup;
	architecture --> clarify;
	clarify -.-> architecture;
	clarify -.-> coding;
	clarify -.-> finish;
	clarify -.-> gate;
	clarify -.-> integration_tests;
	clarify -.-> requirement;
	clarify -.-> review;
	coding -.-> clarify;
	gate -.-> architecture;
	gate -.-> coding;
	gate -.-> finish;
	gate -.-> integration_tests;
	gate -.-> requirement;
	gate -.-> review;
	integration_tests --> clarify;
	it_run --> clarify;
	requirement --> clarify;
	review --> it_run;
	setup --> requirement;
	finish --> __end__;
	coding -.-> coding;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc
```
