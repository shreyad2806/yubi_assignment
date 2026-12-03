# Problem 4 — AI Voice Agent Safety & Invariant Verification

**Candidate Name:** Shreya Dubey  
**Institution & Roll Identifier:** VIT Bhopal University | [Roll Number]  
**GitHub Repository Link:** https://github.com/shreyad2806/yubi_assignment  
**Target Commit Hash:** [Freeze SHA before submission]

## 1. Problem Definition

Build a framework to continuously audit autonomous voice-agent interactions against policy violations and safety requirements at a target operating scale of 100,000 calls per day. The system must produce explainable findings and measurable evidence of correctness.

## 2. Solution Approach with Use Case

A call is ingested with metadata and transcript segments, normalized, and evaluated against a versioned policy set. Deterministic checks enforce explicit rules; semantic evaluators identify contextual risks that cannot be represented reliably as simple patterns. Findings are assigned severity, supported by evidence spans, and persisted for review and replay.

## 3. User Interface Design

The operations console provides an overview of audit volume and risk, a searchable call explorer, a detailed call/evaluation view, policy management, evaluation-run monitoring, and an audit evidence view.

## 4. System Architecture & Technical Approach

[Complete after implementation. Document the domain model, evaluation flow, concurrency model, data structures, and deployment design.]

## 5. Invariants, Concurrency & Edge Conditions

[Complete with implemented invariants and corresponding automated tests. Do not claim an invariant until it is enforced and tested.]

## 6. Empirical Benchmarks & Performance Metrics

[Insert measured results, workload size, hardware/runtime, dataset assumptions, and methodology. Clearly distinguish synthetic from production data.]

## 7. Trade-Off Analysis & Scalability Limits

[Document measured bottlenecks and the remediation plan at 10x input volume.]

## 8. AI Assistance Audit Log

[Record AI engines and development tools actually used. Include one concrete generated defect, how it was diagnosed, and the corrective change.]
