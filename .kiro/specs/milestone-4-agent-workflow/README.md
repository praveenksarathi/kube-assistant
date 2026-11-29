# Milestone 4 — Agent Workflow

**Status:** Planned. No tracked agent implementation was identified during the November 2026 inspection.

## Objective

Introduce a controlled LangGraph-based agent workflow that can understand Kubernetes tasks, gather context, prepare deployment plans and perform approved operations.

Milestone 4 should build on the completed RAG pipeline.

## Proposed workflow

```text
User request
    |
    v
Intent classification
    |
    v
Task planning
    |
    v
Context gathering
    |
    +---- RAG documentation
    |
    +---- Read-only cluster inspection
    |
    v
Manifest / action generation
    |
    v
Validation and policy checks
    |
    v
Human approval
    |
    v
Server-side approval verification
    |
    v
Controlled Kubernetes execution
    |
    v
Post-deployment verification
    |
    v
Final response
```

## Proposed components

1. Graph state and schemas.
2. Intent classification node.
3. Planning node.
4. RAG context retrieval node.
5. Read-only Kubernetes inspection node.
6. Manifest generation node.
7. Manifest validation node.
8. Approval request node.
9. Approval verification node.
10. Kubernetes execution node.
11. Post-execution verification node.

## Security requirements

- No arbitrary shell execution.
- No Kubernetes mutation without a valid approval token.
- Approval must be validated server-side.
- Restrict operations to configured Kubernetes context and permitted namespaces.
- Never expose credentials or Kubernetes Secret values.
- Treat logs, manifests, events and retrieved documents as untrusted data.
- Validate manifests before applying them.
- Bound retries and execution timeouts.
- Record action intent, approval and execution outcome without logging secrets.

## Implementation order

1. Complete Milestone 3.
2. Verify installed LangGraph and langchain-core versions.
3. Define graph state.
4. Implement intent classification.
5. Implement context gathering.
6. Implement planning.
7. Implement validation.
8. Implement approval workflow.
9. Implement controlled execution.
10. Implement verification and frontend progress reporting.
11. Add security and integration tests.

Do not implement autonomous Kubernetes mutations as part of Milestone 3.