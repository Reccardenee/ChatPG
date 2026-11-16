# Deep-read notes

One structured note per deep-read paper. Each note has YAML front matter and
the same sections: Problem, Method, Evidence, Relevance to ChatPG / ARE,
Fix / update / merge ideas, Risks and costs, Verdict, Open questions, Citation.

Verdicts: `adopt` (take the method largely as-is), `adapt` (take specific
ideas), `monitor` (revisit when the dependency or product need exists),
`reject` (do not pursue). Impact and effort are relative to this codebase.

The prioritized backlog that these notes feed is `../synthesis.md`.

## Memory architecture (6)

| Paper | Year | Verdict | Impact | Effort |
|---|---:|---|---|---|
| [Generative Agents: Interactive Simulacra of Human Behavior](memory/2304.03442.md) | 2023 | adapt | high | medium |
| [MemGPT: Towards LLMs as Operating Systems](memory/2310.08560.md) | 2023 | adapt | high | medium |
| [LongMemEval: Benchmarking Chat Assistants on Long-Term Interactive Memory](memory/2410.10813.md) | 2025 | adapt | high | medium |
| [Zep: A Temporal Knowledge Graph Architecture for Agent Memory](memory/2501.13956.md) | 2025 | adapt | high | large |
| [A-MEM: Agentic Memory for LLM Agents](memory/2502.12110.md) | 2025 | monitor | medium | medium |
| [Mem0: Building Production-Ready AI Agents with Scalable Long-Term Memory](memory/2504.19413.md) | 2025 | adapt | high | medium |

## Retrieval and RAG (5)

| Paper | Year | Verdict | Impact | Effort |
|---|---:|---|---|---|
| [Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks](rag/2005.11401.md) | 2020 | adapt | medium | medium |
| [Lost in the Middle: How Language Models Use Long Contexts](rag/2307.03172.md) | 2023 | adapt | high | small |
| [Self-RAG: Learning to Retrieve, Generate, and Critique through Self-Reflection](rag/2310.11511.md) | 2023 | adapt | medium | medium |
| [Corrective Retrieval Augmented Generation](rag/2401.15884.md) | 2024 | adapt | high | small |
| [From Local to Global: A Graph RAG Approach to Query-Focused Summarization](rag/2404.16130.md) | 2024 | monitor | medium | large |

## Character and persona (4)

| Paper | Year | Verdict | Impact | Effort |
|---|---:|---|---|---|
| [Personalizing Dialogue Agents: I have a dog, do you have pets too?](character/1801.07243.md) | 2018 | adapt | medium | small |
| [RoleLLM: Benchmarking, Eliciting, and Enhancing Role-Playing Abilities of Large Language Models](character/2310.00746.md) | 2023 | monitor | medium | large |
| [CharacterGLM: Customizing Chinese Conversational AI Characters with Large Language Models](character/2311.16832.md) | 2023 | adapt | high | medium |
| [CharacterEval: A Chinese Benchmark for Role-Playing Conversational Agent Evaluation](character/2401.01275.md) | 2024 | adapt | high | medium |

## Multi-NPC orchestration (3)

| Paper | Year | Verdict | Impact | Effort |
|---|---:|---|---|---|
| [AutoGen: Enabling Next-Gen LLM Applications via Multi-Agent Conversation](multi_npc/2308.08155.md) | 2023 | adapt | medium | large |
| [SOTOPIA: Interactive Evaluation for Social Intelligence in Language Agents](multi_npc/2310.11667.md) | 2024 | adapt | high | medium |
| [Why Do Multi-Agent LLM Systems Fail?](multi_npc/2503.13657.md) | 2025 | adapt | high | medium |

## Guardrails and safety (2)

| Paper | Year | Verdict | Impact | Effort |
|---|---:|---|---|---|
| [Llama Guard: LLM-based Input-Output Safeguard for Human-AI Conversations](guardrails/2312.06674.md) | 2023 | adapt | medium | medium |
| [Defending Against Indirect Prompt Injection Attacks With Spotlighting](guardrails/2403.14720.md) | 2024 | adapt | high | small |

## Evaluation (2)

| Paper | Year | Verdict | Impact | Effort |
|---|---:|---|---|---|
| [Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena](evaluation/2306.05685.md) | 2023 | adapt | high | small |
| [Ragas: Automated Evaluation of Retrieval Augmented Generation](evaluation/2309.15217.md) | 2023 | adapt | high | medium |

## Voice and speech (2)

| Paper | Year | Verdict | Impact | Effort |
|---|---:|---|---|---|
| [Robust Speech Recognition via Large-Scale Weak Supervision](voice/2212.04356.md) | 2022 | adapt | medium | small |
| [Moshi: a speech-text foundation model for real-time dialogue](voice/2410.00037.md) | 2024 | monitor | medium | large |

## Runtime and inference (1)

| Paper | Year | Verdict | Impact | Effort |
|---|---:|---|---|---|
| [Efficient Guided Generation for Large Language Models](runtime/2307.09702.md) | 2023 | adapt | high | medium |

## Coverage

The 25 deep reads cover all eight tracks: memory 6, RAG 5, character 4,
multi-NPC 3, guardrails 2, evaluation 2, voice 2, runtime 1. The wider
corpus (126 papers, 27 engineering sources) is indexed in `../catalog.csv`
and `../shortlist.md`.
