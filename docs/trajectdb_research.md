# TrajectDB Research Notes

Public research checked 1 Jan 2027. Participant practice format still unpublished publicly.

TrajectDB spans carry trace_id, span_id, parent_span_id, name, kind, tool_name, status, status_message, start_ns, end_ns, attributes, input_text, output_text, tool_args, tool_result and step_index. Kind values include AGENT, LLM, TOOL, MCP, RETRIEVER, GUARDRAIL and EVALUATOR. Status values are UNSET, OK and ERROR. Step index convention is ambiguous in public docs, so TraceProof normalises display numbering and preserves source step.

ATQL supports TRAJECTORY patterns with immediate step, later step and repeat operators, SHOW TREE, SHOW TIMELINE, DIFF TRAJECTORIES and REPLAY. TraceProof generates read only ATQL suggestions and implements split step comparison locally.

Future AGI local metrics run offline with agent learning kit 0.3.8. Hosted Turing needs FI_API_KEY, FI_SECRET_KEY and organisation credits, so it is optional and off by default. Expected answer metrics cannot be used on unseen runs without a legitimate expected call.
