// Allowlisted projection of Phase 4 development journals. Regenerate with scripts/export_recorded_studio.py.
export const recordedSourceSha256 = 'aa163a657e49f72a67ffc8918a86baee1106b6340e200a1f50996dc8fd8421bc'
const traces = [
  {
    "slug": "capability",
    "title": "Capability routing",
    "category": "Reasoning",
    "difficulty": "Moderate",
    "task": "Every Dee token is a Ava token. No Ava token is a Bo token. Can a Dee token be a Bo token? Answer yes or no. Return only the answer.",
    "status": "completed",
    "client_wall_ms": 5547.000000020489,
    "definition": {
      "id": "13292e7d-72bb-56d3-830e-5f9c002a2909",
      "family": "language",
      "revision": 0,
      "verify_answer": false,
      "outputs": [
        "result"
      ],
      "budget": {
        "deadline_seconds": 120.0,
        "max_output_tokens": 304
      },
      "max_attempts": 12,
      "nodes": [
        {
          "id": "analysis",
          "operation": "analysis",
          "component": null,
          "dependencies": [],
          "resource": "internal",
          "output": [
            "text",
            "texts"
          ],
          "input_ports": []
        },
        {
          "id": "prompt",
          "operation": "route",
          "component": null,
          "dependencies": [
            "analysis"
          ],
          "resource": "internal",
          "output": [
            "text"
          ],
          "input_ports": [
            "text"
          ]
        },
        {
          "id": "generate",
          "operation": "adapter",
          "component": "qwen-fast",
          "dependencies": [
            "prompt"
          ],
          "resource": "ollama",
          "output": [
            "answer",
            "stop_reason"
          ],
          "input_ports": [
            "text"
          ]
        },
        {
          "id": "result",
          "operation": "format",
          "component": null,
          "dependencies": [
            "generate"
          ],
          "resource": "internal",
          "output": [
            "answer"
          ],
          "input_ports": [
            "value"
          ]
        }
      ]
    },
    "routing": {
      "policy": "capability",
      "profile": "balanced",
      "decision": {
        "selected": "qwen-fast",
        "status": "selected",
        "reason_codes": [
          "CAPABILITY_PRIORITY"
        ],
        "explanation": "Selected the first eligible, feasible route in capability order.",
        "candidates": {
          "symbolic": {
            "correctness": null,
            "latency": null,
            "budget_latency": null,
            "compute": null,
            "eligible": false,
            "budget_feasible": false,
            "utility": null,
            "reason_codes": [
              "ROUTE_DISALLOWED",
              "CAPABILITY_MISMATCH",
              "INSUFFICIENT_EVIDENCE",
              "LATENCY_BUDGET_UNVERIFIABLE"
            ],
            "method": "unavailable",
            "output_cap": 256
          },
          "qwen-fast": {
            "correctness": 0.7435982733292897,
            "latency": 1706.49340000818,
            "budget_latency": 2699.06509999419,
            "compute": 433.5,
            "eligible": true,
            "budget_feasible": true,
            "utility": 0.6105668825800588,
            "reason_codes": [
              "RESIDENT_MODEL_ADVANTAGE"
            ],
            "method": "raw",
            "output_cap": 256
          },
          "qwen-strong": {
            "correctness": 0.7435982733292897,
            "latency": 11312.983900003,
            "budget_latency": 11338.2810000039,
            "compute": 2023.0,
            "eligible": true,
            "budget_feasible": true,
            "utility": -0.09613524786057026,
            "reason_codes": [],
            "method": "raw",
            "output_cap": 256
          }
        }
      }
    },
    "events": [
      {
        "sequence": 1,
        "kind": "graph.created",
        "node_id": null,
        "graph_id": "13292e7d-72bb-56d3-830e-5f9c002a2909",
        "payload": {}
      },
      {
        "sequence": 2,
        "kind": "graph.validated",
        "node_id": null,
        "graph_id": "13292e7d-72bb-56d3-830e-5f9c002a2909",
        "payload": {}
      },
      {
        "sequence": 3,
        "kind": "graph.started",
        "node_id": null,
        "graph_id": "13292e7d-72bb-56d3-830e-5f9c002a2909",
        "payload": {}
      },
      {
        "sequence": 4,
        "kind": "node.queued",
        "node_id": "analysis",
        "graph_id": "13292e7d-72bb-56d3-830e-5f9c002a2909",
        "payload": {
          "reason": "dependencies_satisfied"
        }
      },
      {
        "sequence": 5,
        "kind": "node.started",
        "node_id": "analysis",
        "graph_id": "13292e7d-72bb-56d3-830e-5f9c002a2909",
        "payload": {
          "resource": "internal"
        }
      },
      {
        "sequence": 6,
        "kind": "node.completed",
        "node_id": "analysis",
        "graph_id": "13292e7d-72bb-56d3-830e-5f9c002a2909",
        "payload": {
          "status": "succeeded",
          "output": {},
          "attempts": [],
          "wall_ms": 307.1019999915734
        }
      },
      {
        "sequence": 7,
        "kind": "node.queued",
        "node_id": "prompt",
        "graph_id": "13292e7d-72bb-56d3-830e-5f9c002a2909",
        "payload": {
          "reason": "dependencies_satisfied"
        }
      },
      {
        "sequence": 8,
        "kind": "node.started",
        "node_id": "prompt",
        "graph_id": "13292e7d-72bb-56d3-830e-5f9c002a2909",
        "payload": {
          "resource": "internal"
        }
      },
      {
        "sequence": 9,
        "kind": "node.completed",
        "node_id": "prompt",
        "graph_id": "13292e7d-72bb-56d3-830e-5f9c002a2909",
        "payload": {
          "status": "succeeded",
          "output": {},
          "attempts": [],
          "wall_ms": 280.1558999926783
        }
      },
      {
        "sequence": 10,
        "kind": "node.queued",
        "node_id": "generate",
        "graph_id": "13292e7d-72bb-56d3-830e-5f9c002a2909",
        "payload": {
          "reason": "dependencies_satisfied"
        }
      },
      {
        "sequence": 11,
        "kind": "node.started",
        "node_id": "generate",
        "graph_id": "13292e7d-72bb-56d3-830e-5f9c002a2909",
        "payload": {
          "resource": "ollama"
        }
      },
      {
        "sequence": 12,
        "kind": "node.completed",
        "node_id": "generate",
        "graph_id": "13292e7d-72bb-56d3-830e-5f9c002a2909",
        "payload": {
          "status": "succeeded",
          "output": {
            "answer": "No.",
            "stop_reason": "stop"
          },
          "attempts": [
            {
              "wall_ms": 137.3277999809943,
              "queue_ms": 0.05269999383017421,
              "model": "qwen2.5:1.5b",
              "load_ns": 8622700,
              "prefill_ns": 25174000,
              "generation_ns": 25320000,
              "input_tokens": 79,
              "output_tokens": 3,
              "missing_reason": null
            }
          ],
          "wall_ms": 415.58560001431033
        }
      },
      {
        "sequence": 13,
        "kind": "node.queued",
        "node_id": "result",
        "graph_id": "13292e7d-72bb-56d3-830e-5f9c002a2909",
        "payload": {
          "reason": "dependencies_satisfied"
        }
      },
      {
        "sequence": 14,
        "kind": "node.started",
        "node_id": "result",
        "graph_id": "13292e7d-72bb-56d3-830e-5f9c002a2909",
        "payload": {
          "resource": "internal"
        }
      },
      {
        "sequence": 15,
        "kind": "node.completed",
        "node_id": "result",
        "graph_id": "13292e7d-72bb-56d3-830e-5f9c002a2909",
        "payload": {
          "status": "succeeded",
          "output": {
            "answer": "No."
          },
          "attempts": [],
          "wall_ms": 291.7468000086956
        }
      },
      {
        "sequence": 16,
        "kind": "graph.completed",
        "node_id": null,
        "graph_id": "13292e7d-72bb-56d3-830e-5f9c002a2909",
        "payload": {
          "status": "completed",
          "wall_ms": 3945.3495999914594,
          "outputs": {
            "result": {
              "answer": "No."
            }
          }
        }
      }
    ]
  },
  {
    "slug": "learned",
    "title": "Learned routing and abstention",
    "category": "Reasoning",
    "difficulty": "Moderate",
    "task": "Every Dee token is a Ava token. No Ava token is a Bo token. Can a Dee token be a Bo token? Answer yes or no. Return only the answer.",
    "status": "abstained",
    "client_wall_ms": 6733.99999999674,
    "definition": {
      "id": "a803ffd7-98d0-5c94-a23f-9b294362c064",
      "family": "language",
      "revision": 0,
      "verify_answer": true,
      "outputs": [
        "result"
      ],
      "budget": {
        "deadline_seconds": 120.0,
        "max_output_tokens": 304
      },
      "max_attempts": 12,
      "nodes": [
        {
          "id": "analysis",
          "operation": "analysis",
          "component": null,
          "dependencies": [],
          "resource": "internal",
          "output": [
            "text",
            "texts"
          ],
          "input_ports": []
        },
        {
          "id": "prompt",
          "operation": "route",
          "component": null,
          "dependencies": [
            "analysis"
          ],
          "resource": "internal",
          "output": [
            "text"
          ],
          "input_ports": [
            "text"
          ]
        },
        {
          "id": "generate",
          "operation": "adapter",
          "component": "qwen-fast",
          "dependencies": [
            "prompt"
          ],
          "resource": "ollama",
          "output": [
            "answer",
            "stop_reason"
          ],
          "input_ports": [
            "text"
          ]
        },
        {
          "id": "result",
          "operation": "format",
          "component": null,
          "dependencies": [
            "generate"
          ],
          "resource": "internal",
          "output": [
            "answer"
          ],
          "input_ports": [
            "value"
          ]
        }
      ]
    },
    "routing": {
      "policy": "learned",
      "profile": "balanced",
      "decision": {
        "selected": "qwen-fast",
        "status": "selected",
        "reason_codes": [
          "MAXIMUM_PARETO_UTILITY"
        ],
        "explanation": "Selected the highest-utility route on the predicted Pareto frontier.",
        "candidates": {
          "symbolic": {
            "correctness": null,
            "latency": null,
            "budget_latency": null,
            "compute": null,
            "eligible": false,
            "budget_feasible": false,
            "utility": null,
            "reason_codes": [
              "ROUTE_DISALLOWED",
              "CAPABILITY_MISMATCH",
              "INSUFFICIENT_EVIDENCE",
              "LATENCY_BUDGET_UNVERIFIABLE"
            ],
            "method": "unavailable",
            "output_cap": 256
          },
          "qwen-fast": {
            "correctness": 0.7435982733292897,
            "latency": 1706.49340000818,
            "budget_latency": 2699.06509999419,
            "compute": 433.5,
            "eligible": true,
            "budget_feasible": true,
            "utility": 0.6105668825800588,
            "reason_codes": [
              "RESIDENT_MODEL_ADVANTAGE"
            ],
            "method": "raw",
            "output_cap": 256
          },
          "qwen-strong": {
            "correctness": 0.7435982733292897,
            "latency": 11312.983900003,
            "budget_latency": 11338.2810000039,
            "compute": 2023.0,
            "eligible": true,
            "budget_feasible": true,
            "utility": -0.09613524786057026,
            "reason_codes": [],
            "method": "raw",
            "output_cap": 256
          }
        }
      }
    },
    "events": [
      {
        "sequence": 1,
        "kind": "graph.created",
        "node_id": null,
        "graph_id": "a803ffd7-98d0-5c94-a23f-9b294362c064",
        "payload": {}
      },
      {
        "sequence": 2,
        "kind": "graph.validated",
        "node_id": null,
        "graph_id": "a803ffd7-98d0-5c94-a23f-9b294362c064",
        "payload": {}
      },
      {
        "sequence": 3,
        "kind": "graph.started",
        "node_id": null,
        "graph_id": "a803ffd7-98d0-5c94-a23f-9b294362c064",
        "payload": {}
      },
      {
        "sequence": 4,
        "kind": "node.queued",
        "node_id": "analysis",
        "graph_id": "a803ffd7-98d0-5c94-a23f-9b294362c064",
        "payload": {
          "reason": "dependencies_satisfied"
        }
      },
      {
        "sequence": 5,
        "kind": "node.started",
        "node_id": "analysis",
        "graph_id": "a803ffd7-98d0-5c94-a23f-9b294362c064",
        "payload": {
          "resource": "internal"
        }
      },
      {
        "sequence": 6,
        "kind": "node.completed",
        "node_id": "analysis",
        "graph_id": "a803ffd7-98d0-5c94-a23f-9b294362c064",
        "payload": {
          "status": "succeeded",
          "output": {},
          "attempts": [],
          "wall_ms": 291.1996999755502
        }
      },
      {
        "sequence": 7,
        "kind": "node.queued",
        "node_id": "prompt",
        "graph_id": "a803ffd7-98d0-5c94-a23f-9b294362c064",
        "payload": {
          "reason": "dependencies_satisfied"
        }
      },
      {
        "sequence": 8,
        "kind": "node.started",
        "node_id": "prompt",
        "graph_id": "a803ffd7-98d0-5c94-a23f-9b294362c064",
        "payload": {
          "resource": "internal"
        }
      },
      {
        "sequence": 9,
        "kind": "node.completed",
        "node_id": "prompt",
        "graph_id": "a803ffd7-98d0-5c94-a23f-9b294362c064",
        "payload": {
          "status": "succeeded",
          "output": {},
          "attempts": [],
          "wall_ms": 286.4773999899626
        }
      },
      {
        "sequence": 10,
        "kind": "node.queued",
        "node_id": "generate",
        "graph_id": "a803ffd7-98d0-5c94-a23f-9b294362c064",
        "payload": {
          "reason": "dependencies_satisfied"
        }
      },
      {
        "sequence": 11,
        "kind": "node.started",
        "node_id": "generate",
        "graph_id": "a803ffd7-98d0-5c94-a23f-9b294362c064",
        "payload": {
          "resource": "ollama"
        }
      },
      {
        "sequence": 12,
        "kind": "node.completed",
        "node_id": "generate",
        "graph_id": "a803ffd7-98d0-5c94-a23f-9b294362c064",
        "payload": {
          "status": "succeeded",
          "output": {
            "answer": "No.",
            "stop_reason": "stop"
          },
          "attempts": [
            {
              "wall_ms": 407.3711999808438,
              "queue_ms": 0.037299992982298136,
              "model": "qwen2.5:1.5b",
              "load_ns": 10463100,
              "prefill_ns": 163722000,
              "generation_ns": 172701000,
              "input_tokens": 79,
              "output_tokens": 3,
              "missing_reason": null
            }
          ],
          "wall_ms": 716.7103000101633
        }
      },
      {
        "sequence": 13,
        "kind": "node.queued",
        "node_id": "result",
        "graph_id": "a803ffd7-98d0-5c94-a23f-9b294362c064",
        "payload": {
          "reason": "dependencies_satisfied"
        }
      },
      {
        "sequence": 14,
        "kind": "node.started",
        "node_id": "result",
        "graph_id": "a803ffd7-98d0-5c94-a23f-9b294362c064",
        "payload": {
          "resource": "internal"
        }
      },
      {
        "sequence": 15,
        "kind": "node.completed",
        "node_id": "result",
        "graph_id": "a803ffd7-98d0-5c94-a23f-9b294362c064",
        "payload": {
          "status": "succeeded",
          "output": {
            "answer": "No."
          },
          "attempts": [],
          "wall_ms": 286.9162999559194
        }
      },
      {
        "sequence": 16,
        "kind": "verification.started",
        "node_id": null,
        "graph_id": "a803ffd7-98d0-5c94-a23f-9b294362c064",
        "payload": {
          "revision": 0
        }
      },
      {
        "sequence": 17,
        "kind": "verification.completed",
        "node_id": null,
        "graph_id": "a803ffd7-98d0-5c94-a23f-9b294362c064",
        "payload": {
          "revision": 0,
          "truncated": false,
          "route_success_estimate": null,
          "findings": [
            {
              "verifier": "graph-verification",
              "status": "unsupported",
              "reason": "unsupported_answer_contract",
              "wall_ms": 0.008100003469735384
            }
          ]
        }
      },
      {
        "sequence": 18,
        "kind": "graph.abstained",
        "node_id": null,
        "graph_id": "a803ffd7-98d0-5c94-a23f-9b294362c064",
        "payload": {
          "status": "abstained",
          "wall_ms": 4803.734299959615,
          "outputs": {},
          "verification": {
            "decision": {
              "action": "ABSTAIN",
              "reason": "verification_unresolved"
            }
          }
        }
      }
    ]
  },
  {
    "slug": "symbolic",
    "title": "Symbolic correction",
    "category": "Arithmetic",
    "difficulty": "Advanced",
    "task": "Evaluate (5 - 14)^2 + 7. Give a number or fraction only. Return only the answer.",
    "status": "completed",
    "client_wall_ms": 17515.00000001397,
    "definition": {
      "id": "a61d81b3-8eab-5dba-859d-a0827b508a90",
      "family": "language",
      "revision": 0,
      "verify_answer": true,
      "outputs": [
        "result"
      ],
      "budget": {
        "deadline_seconds": 120.0,
        "max_output_tokens": 304
      },
      "max_attempts": 12,
      "nodes": [
        {
          "id": "analysis",
          "operation": "analysis",
          "component": null,
          "dependencies": [],
          "resource": "internal",
          "output": [
            "text",
            "texts"
          ],
          "input_ports": []
        },
        {
          "id": "prompt",
          "operation": "arithmetic_prompt",
          "component": null,
          "dependencies": [
            "analysis"
          ],
          "resource": "internal",
          "output": [
            "text"
          ],
          "input_ports": []
        },
        {
          "id": "generate",
          "operation": "adapter",
          "component": "qwen-fast",
          "dependencies": [
            "prompt"
          ],
          "resource": "ollama",
          "output": [
            "answer",
            "stop_reason"
          ],
          "input_ports": [
            "text"
          ]
        },
        {
          "id": "result",
          "operation": "format",
          "component": null,
          "dependencies": [
            "generate"
          ],
          "resource": "internal",
          "output": [
            "answer"
          ],
          "input_ports": [
            "value"
          ]
        }
      ]
    },
    "routing": {
      "policy": "capability",
      "profile": "balanced",
      "decision": {
        "selected": "qwen-fast",
        "status": "selected",
        "reason_codes": [
          "CAPABILITY_PRIORITY"
        ],
        "explanation": "Selected the first eligible, feasible route in capability order.",
        "candidates": {
          "symbolic": {
            "correctness": null,
            "latency": null,
            "budget_latency": null,
            "compute": null,
            "eligible": false,
            "budget_feasible": false,
            "utility": null,
            "reason_codes": [
              "ROUTE_DISALLOWED",
              "CAPABILITY_MISMATCH",
              "INSUFFICIENT_EVIDENCE",
              "LATENCY_BUDGET_UNVERIFIABLE"
            ],
            "method": "unavailable",
            "output_cap": 256
          },
          "qwen-fast": {
            "correctness": 0.1284651229863436,
            "latency": 7301.026899993305,
            "budget_latency": 7632.49659999565,
            "compute": 414.0,
            "eligible": true,
            "budget_feasible": true,
            "utility": -0.3692698886803698,
            "reason_codes": [],
            "method": "raw",
            "output_cap": 256
          },
          "qwen-strong": {
            "correctness": 0.1284651229863436,
            "latency": 1920.8564609246766,
            "budget_latency": 3434.36590000056,
            "compute": 1932.0,
            "eligible": true,
            "budget_feasible": true,
            "utility": -0.09286791981656009,
            "reason_codes": [
              "RESIDENT_MODEL_ADVANTAGE"
            ],
            "method": "raw",
            "output_cap": 256
          }
        }
      }
    },
    "events": [
      {
        "sequence": 1,
        "kind": "graph.created",
        "node_id": null,
        "graph_id": "a61d81b3-8eab-5dba-859d-a0827b508a90",
        "payload": {}
      },
      {
        "sequence": 2,
        "kind": "graph.validated",
        "node_id": null,
        "graph_id": "a61d81b3-8eab-5dba-859d-a0827b508a90",
        "payload": {}
      },
      {
        "sequence": 3,
        "kind": "graph.started",
        "node_id": null,
        "graph_id": "a61d81b3-8eab-5dba-859d-a0827b508a90",
        "payload": {}
      },
      {
        "sequence": 4,
        "kind": "node.queued",
        "node_id": "analysis",
        "graph_id": "a61d81b3-8eab-5dba-859d-a0827b508a90",
        "payload": {
          "reason": "dependencies_satisfied"
        }
      },
      {
        "sequence": 5,
        "kind": "node.started",
        "node_id": "analysis",
        "graph_id": "a61d81b3-8eab-5dba-859d-a0827b508a90",
        "payload": {
          "resource": "internal"
        }
      },
      {
        "sequence": 6,
        "kind": "node.completed",
        "node_id": "analysis",
        "graph_id": "a61d81b3-8eab-5dba-859d-a0827b508a90",
        "payload": {
          "status": "succeeded",
          "output": {},
          "attempts": [],
          "wall_ms": 298.4980999608524
        }
      },
      {
        "sequence": 7,
        "kind": "node.queued",
        "node_id": "prompt",
        "graph_id": "a61d81b3-8eab-5dba-859d-a0827b508a90",
        "payload": {
          "reason": "dependencies_satisfied"
        }
      },
      {
        "sequence": 8,
        "kind": "node.started",
        "node_id": "prompt",
        "graph_id": "a61d81b3-8eab-5dba-859d-a0827b508a90",
        "payload": {
          "resource": "internal"
        }
      },
      {
        "sequence": 9,
        "kind": "node.completed",
        "node_id": "prompt",
        "graph_id": "a61d81b3-8eab-5dba-859d-a0827b508a90",
        "payload": {
          "status": "succeeded",
          "output": {},
          "attempts": [],
          "wall_ms": 291.2648000055924
        }
      },
      {
        "sequence": 10,
        "kind": "node.queued",
        "node_id": "generate",
        "graph_id": "a61d81b3-8eab-5dba-859d-a0827b508a90",
        "payload": {
          "reason": "dependencies_satisfied"
        }
      },
      {
        "sequence": 11,
        "kind": "node.started",
        "node_id": "generate",
        "graph_id": "a61d81b3-8eab-5dba-859d-a0827b508a90",
        "payload": {
          "resource": "ollama"
        }
      },
      {
        "sequence": 12,
        "kind": "node.completed",
        "node_id": "generate",
        "graph_id": "a61d81b3-8eab-5dba-859d-a0827b508a90",
        "payload": {
          "status": "succeeded",
          "output": {
            "answer": "105",
            "stop_reason": "stop"
          },
          "attempts": [
            {
              "wall_ms": 5682.722700003069,
              "queue_ms": 0.059699988923966885,
              "model": "qwen2.5:1.5b",
              "load_ns": 5412251400,
              "prefill_ns": 135482000,
              "generation_ns": 59379000,
              "input_tokens": 68,
              "output_tokens": 4,
              "missing_reason": null
            }
          ],
          "wall_ms": 5998.194100044202
        }
      },
      {
        "sequence": 13,
        "kind": "node.queued",
        "node_id": "result",
        "graph_id": "a61d81b3-8eab-5dba-859d-a0827b508a90",
        "payload": {
          "reason": "dependencies_satisfied"
        }
      },
      {
        "sequence": 14,
        "kind": "node.started",
        "node_id": "result",
        "graph_id": "a61d81b3-8eab-5dba-859d-a0827b508a90",
        "payload": {
          "resource": "internal"
        }
      },
      {
        "sequence": 15,
        "kind": "node.completed",
        "node_id": "result",
        "graph_id": "a61d81b3-8eab-5dba-859d-a0827b508a90",
        "payload": {
          "status": "succeeded",
          "output": {
            "answer": "105"
          },
          "attempts": [],
          "wall_ms": 316.34700001450256
        }
      },
      {
        "sequence": 16,
        "kind": "verification.started",
        "node_id": null,
        "graph_id": "a61d81b3-8eab-5dba-859d-a0827b508a90",
        "payload": {
          "revision": 0
        }
      },
      {
        "sequence": 17,
        "kind": "verification.completed",
        "node_id": null,
        "graph_id": "a61d81b3-8eab-5dba-859d-a0827b508a90",
        "payload": {
          "revision": 0,
          "truncated": false,
          "route_success_estimate": null,
          "findings": [
            {
              "verifier": "arithmetic-residual",
              "status": "contradicted",
              "reason": "nonzero_residual",
              "wall_ms": 656.3472999841906
            }
          ]
        }
      },
      {
        "sequence": 18,
        "kind": "escalation.requested",
        "node_id": null,
        "graph_id": "a61d81b3-8eab-5dba-859d-a0827b508a90",
        "payload": {
          "reason": "hard_verification_failure",
          "action": "symbolic_correction",
          "revision": 0
        }
      },
      {
        "sequence": 19,
        "kind": "graph.revised",
        "node_id": null,
        "graph_id": "a61d81b3-8eab-5dba-859d-a0827b508a90",
        "payload": {
          "definition": {
            "id": "a61d81b3-8eab-5dba-859d-a0827b508a90",
            "family": "symbolic",
            "revision": 1,
            "verify_answer": true,
            "outputs": [
              "result"
            ],
            "budget": {
              "deadline_seconds": 120.0,
              "max_output_tokens": 304
            },
            "max_attempts": 12,
            "nodes": [
              {
                "id": "analysis",
                "operation": "analysis",
                "component": null,
                "dependencies": [],
                "resource": "internal",
                "output": [
                  "text",
                  "texts"
                ],
                "input_ports": []
              },
              {
                "id": "calculate-1",
                "operation": "adapter",
                "component": "symbolic",
                "dependencies": [
                  "analysis"
                ],
                "resource": "isolated_cpu",
                "output": [
                  "result"
                ],
                "input_ports": []
              },
              {
                "id": "result",
                "operation": "format",
                "component": null,
                "dependencies": [
                  "calculate-1"
                ],
                "resource": "internal",
                "output": [
                  "answer"
                ],
                "input_ports": [
                  "exact"
                ]
              }
            ]
          },
          "retained": [
            "analysis"
          ]
        }
      },
      {
        "sequence": 20,
        "kind": "graph.started",
        "node_id": null,
        "graph_id": "a61d81b3-8eab-5dba-859d-a0827b508a90",
        "payload": {}
      },
      {
        "sequence": 21,
        "kind": "node.queued",
        "node_id": "calculate-1",
        "graph_id": "a61d81b3-8eab-5dba-859d-a0827b508a90",
        "payload": {
          "reason": "dependencies_satisfied"
        }
      },
      {
        "sequence": 22,
        "kind": "node.started",
        "node_id": "calculate-1",
        "graph_id": "a61d81b3-8eab-5dba-859d-a0827b508a90",
        "payload": {
          "resource": "isolated_cpu"
        }
      },
      {
        "sequence": 23,
        "kind": "node.completed",
        "node_id": "calculate-1",
        "graph_id": "a61d81b3-8eab-5dba-859d-a0827b508a90",
        "payload": {
          "status": "succeeded",
          "output": {
            "result": "88"
          },
          "attempts": [
            {
              "wall_ms": 438.89029999263585,
              "queue_ms": 0.015300000086426735,
              "model": null,
              "load_ns": null,
              "prefill_ns": null,
              "generation_ns": null,
              "input_tokens": null,
              "output_tokens": null,
              "missing_reason": "provider_metrics_inapplicable"
            }
          ],
          "wall_ms": 770.2757000224665
        }
      },
      {
        "sequence": 24,
        "kind": "node.queued",
        "node_id": "result",
        "graph_id": "a61d81b3-8eab-5dba-859d-a0827b508a90",
        "payload": {
          "reason": "dependencies_satisfied"
        }
      },
      {
        "sequence": 25,
        "kind": "node.started",
        "node_id": "result",
        "graph_id": "a61d81b3-8eab-5dba-859d-a0827b508a90",
        "payload": {
          "resource": "internal"
        }
      },
      {
        "sequence": 26,
        "kind": "node.completed",
        "node_id": "result",
        "graph_id": "a61d81b3-8eab-5dba-859d-a0827b508a90",
        "payload": {
          "status": "succeeded",
          "output": {
            "answer": "Exact result: 88"
          },
          "attempts": [],
          "wall_ms": 278.77600002102554
        }
      },
      {
        "sequence": 27,
        "kind": "verification.started",
        "node_id": null,
        "graph_id": "a61d81b3-8eab-5dba-859d-a0827b508a90",
        "payload": {
          "revision": 1
        }
      },
      {
        "sequence": 28,
        "kind": "verification.completed",
        "node_id": null,
        "graph_id": "a61d81b3-8eab-5dba-859d-a0827b508a90",
        "payload": {
          "revision": 1,
          "truncated": null,
          "route_success_estimate": null,
          "findings": [
            {
              "verifier": "arithmetic-residual",
              "status": "verified",
              "reason": "zero_residual",
              "wall_ms": 428.56159998336807
            }
          ]
        }
      },
      {
        "sequence": 29,
        "kind": "graph.completed",
        "node_id": null,
        "graph_id": "a61d81b3-8eab-5dba-859d-a0827b508a90",
        "payload": {
          "status": "completed",
          "wall_ms": 3570.7333000027575,
          "outputs": {
            "result": {
              "answer": "Exact result: 88"
            }
          },
          "verification": {
            "decision": {
              "action": "ACCEPT",
              "reason": "required_checks_passed"
            }
          }
        }
      }
    ]
  },
  {
    "slug": "stronger",
    "title": "Larger-model retry",
    "category": "Structured output",
    "difficulty": "Advanced",
    "task": "Return only JSON. Include string fields museum, exhibit, city, curator, accession with values Cedar Museum, Glass Birds, Hill City, Noor Lee, CT-2026-041 respectively.",
    "status": "abstained",
    "client_wall_ms": 22875.0,
    "definition": {
      "id": "5e69d9e3-0375-5860-9a8f-796325c6f6c6",
      "family": "language",
      "revision": 0,
      "verify_answer": true,
      "outputs": [
        "result"
      ],
      "budget": {
        "deadline_seconds": 120.0,
        "max_output_tokens": 304
      },
      "max_attempts": 12,
      "nodes": [
        {
          "id": "analysis",
          "operation": "analysis",
          "component": null,
          "dependencies": [],
          "resource": "internal",
          "output": [
            "text",
            "texts"
          ],
          "input_ports": []
        },
        {
          "id": "prompt",
          "operation": "route",
          "component": null,
          "dependencies": [
            "analysis"
          ],
          "resource": "internal",
          "output": [
            "text"
          ],
          "input_ports": [
            "text"
          ]
        },
        {
          "id": "generate",
          "operation": "adapter",
          "component": "qwen-fast",
          "dependencies": [
            "prompt"
          ],
          "resource": "ollama",
          "output": [
            "answer",
            "stop_reason"
          ],
          "input_ports": [
            "text"
          ]
        },
        {
          "id": "result",
          "operation": "format",
          "component": null,
          "dependencies": [
            "generate"
          ],
          "resource": "internal",
          "output": [
            "answer"
          ],
          "input_ports": [
            "value"
          ]
        }
      ]
    },
    "routing": {
      "policy": "capability",
      "profile": "balanced",
      "decision": {
        "selected": "qwen-fast",
        "status": "selected",
        "reason_codes": [
          "CAPABILITY_PRIORITY"
        ],
        "explanation": "Selected the first eligible, feasible route in capability order.",
        "candidates": {
          "symbolic": {
            "correctness": null,
            "latency": null,
            "budget_latency": null,
            "compute": null,
            "eligible": false,
            "budget_feasible": false,
            "utility": null,
            "reason_codes": [
              "ROUTE_DISALLOWED",
              "CAPABILITY_MISMATCH",
              "INSUFFICIENT_EVIDENCE",
              "LATENCY_BUDGET_UNVERIFIABLE"
            ],
            "method": "unavailable",
            "output_cap": 256
          },
          "qwen-fast": {
            "correctness": 0.26631646990615354,
            "latency": 1706.49340000818,
            "budget_latency": 2699.06509999419,
            "compute": 447.0,
            "eligible": true,
            "budget_feasible": true,
            "utility": 0.13261579595097334,
            "reason_codes": [
              "RESIDENT_MODEL_ADVANTAGE"
            ],
            "method": "raw",
            "output_cap": 256
          },
          "qwen-strong": {
            "correctness": null,
            "latency": null,
            "budget_latency": null,
            "compute": null,
            "eligible": false,
            "budget_feasible": false,
            "utility": null,
            "reason_codes": [
              "ROUTE_DISALLOWED",
              "INSUFFICIENT_EVIDENCE",
              "LATENCY_BUDGET_UNVERIFIABLE"
            ],
            "method": "unavailable",
            "output_cap": 256
          }
        }
      }
    },
    "events": [
      {
        "sequence": 1,
        "kind": "graph.created",
        "node_id": null,
        "graph_id": "5e69d9e3-0375-5860-9a8f-796325c6f6c6",
        "payload": {}
      },
      {
        "sequence": 2,
        "kind": "graph.validated",
        "node_id": null,
        "graph_id": "5e69d9e3-0375-5860-9a8f-796325c6f6c6",
        "payload": {}
      },
      {
        "sequence": 3,
        "kind": "graph.started",
        "node_id": null,
        "graph_id": "5e69d9e3-0375-5860-9a8f-796325c6f6c6",
        "payload": {}
      },
      {
        "sequence": 4,
        "kind": "node.queued",
        "node_id": "analysis",
        "graph_id": "5e69d9e3-0375-5860-9a8f-796325c6f6c6",
        "payload": {
          "reason": "dependencies_satisfied"
        }
      },
      {
        "sequence": 5,
        "kind": "node.started",
        "node_id": "analysis",
        "graph_id": "5e69d9e3-0375-5860-9a8f-796325c6f6c6",
        "payload": {
          "resource": "internal"
        }
      },
      {
        "sequence": 6,
        "kind": "node.completed",
        "node_id": "analysis",
        "graph_id": "5e69d9e3-0375-5860-9a8f-796325c6f6c6",
        "payload": {
          "status": "succeeded",
          "output": {},
          "attempts": [],
          "wall_ms": 310.1594999898225
        }
      },
      {
        "sequence": 7,
        "kind": "node.queued",
        "node_id": "prompt",
        "graph_id": "5e69d9e3-0375-5860-9a8f-796325c6f6c6",
        "payload": {
          "reason": "dependencies_satisfied"
        }
      },
      {
        "sequence": 8,
        "kind": "node.started",
        "node_id": "prompt",
        "graph_id": "5e69d9e3-0375-5860-9a8f-796325c6f6c6",
        "payload": {
          "resource": "internal"
        }
      },
      {
        "sequence": 9,
        "kind": "node.completed",
        "node_id": "prompt",
        "graph_id": "5e69d9e3-0375-5860-9a8f-796325c6f6c6",
        "payload": {
          "status": "succeeded",
          "output": {},
          "attempts": [],
          "wall_ms": 285.0322999875061
        }
      },
      {
        "sequence": 10,
        "kind": "node.queued",
        "node_id": "generate",
        "graph_id": "5e69d9e3-0375-5860-9a8f-796325c6f6c6",
        "payload": {
          "reason": "dependencies_satisfied"
        }
      },
      {
        "sequence": 11,
        "kind": "node.started",
        "node_id": "generate",
        "graph_id": "5e69d9e3-0375-5860-9a8f-796325c6f6c6",
        "payload": {
          "resource": "ollama"
        }
      },
      {
        "sequence": 12,
        "kind": "node.completed",
        "node_id": "generate",
        "graph_id": "5e69d9e3-0375-5860-9a8f-796325c6f6c6",
        "payload": {
          "status": "succeeded",
          "output": {
            "answer": "```json\n{\n  \"museum\": \"Cedar Museum\",\n  \"exhibit\": \"Glass Birds\",\n  \"city\": \"Hill City\",\n  \"curator\": \"Noor Lee\",\n  \"accession\": \"CT-2026-041\"\n}\n```",
            "stop_reason": "stop"
          },
          "attempts": [
            {
              "wall_ms": 891.8522000312805,
              "queue_ms": 0.05570001667365432,
              "model": "qwen2.5:1.5b",
              "load_ns": 10847900,
              "prefill_ns": 75528000,
              "generation_ns": 717244000,
              "input_tokens": 87,
              "output_tokens": 62,
              "missing_reason": null
            }
          ],
          "wall_ms": 1187.3628000030294
        }
      },
      {
        "sequence": 13,
        "kind": "node.queued",
        "node_id": "result",
        "graph_id": "5e69d9e3-0375-5860-9a8f-796325c6f6c6",
        "payload": {
          "reason": "dependencies_satisfied"
        }
      },
      {
        "sequence": 14,
        "kind": "node.started",
        "node_id": "result",
        "graph_id": "5e69d9e3-0375-5860-9a8f-796325c6f6c6",
        "payload": {
          "resource": "internal"
        }
      },
      {
        "sequence": 15,
        "kind": "node.completed",
        "node_id": "result",
        "graph_id": "5e69d9e3-0375-5860-9a8f-796325c6f6c6",
        "payload": {
          "status": "succeeded",
          "output": {
            "answer": "```json\n{\n  \"museum\": \"Cedar Museum\",\n  \"exhibit\": \"Glass Birds\",\n  \"city\": \"Hill City\",\n  \"curator\": \"Noor Lee\",\n  \"accession\": \"CT-2026-041\"\n}\n```"
          },
          "attempts": [],
          "wall_ms": 312.7199999871664
        }
      },
      {
        "sequence": 16,
        "kind": "verification.started",
        "node_id": null,
        "graph_id": "5e69d9e3-0375-5860-9a8f-796325c6f6c6",
        "payload": {
          "revision": 0
        }
      },
      {
        "sequence": 17,
        "kind": "verification.completed",
        "node_id": null,
        "graph_id": "5e69d9e3-0375-5860-9a8f-796325c6f6c6",
        "payload": {
          "revision": 0,
          "truncated": false,
          "route_success_estimate": null,
          "findings": [
            {
              "verifier": "required-json-fields",
              "status": "invalid",
              "reason": "invalid_json_object",
              "wall_ms": 0.041300023440271616
            }
          ]
        }
      },
      {
        "sequence": 18,
        "kind": "escalation.requested",
        "node_id": null,
        "graph_id": "5e69d9e3-0375-5860-9a8f-796325c6f6c6",
        "payload": {
          "reason": "hard_verification_failure",
          "action": "larger_model",
          "revision": 0,
          "from_component": "qwen-fast",
          "to_component": "qwen-strong",
          "reserved_output_tokens": 48
        }
      },
      {
        "sequence": 19,
        "kind": "graph.revised",
        "node_id": null,
        "graph_id": "5e69d9e3-0375-5860-9a8f-796325c6f6c6",
        "payload": {
          "definition": {
            "id": "5e69d9e3-0375-5860-9a8f-796325c6f6c6",
            "family": "language",
            "revision": 1,
            "verify_answer": true,
            "outputs": [
              "result"
            ],
            "budget": {
              "deadline_seconds": 120.0,
              "max_output_tokens": 304
            },
            "max_attempts": 12,
            "nodes": [
              {
                "id": "analysis",
                "operation": "analysis",
                "component": null,
                "dependencies": [],
                "resource": "internal",
                "output": [
                  "text",
                  "texts"
                ],
                "input_ports": []
              },
              {
                "id": "prompt",
                "operation": "route",
                "component": null,
                "dependencies": [
                  "analysis"
                ],
                "resource": "internal",
                "output": [
                  "text"
                ],
                "input_ports": [
                  "text"
                ]
              },
              {
                "id": "generate",
                "operation": "adapter",
                "component": "qwen-strong",
                "dependencies": [
                  "prompt"
                ],
                "resource": "ollama",
                "output": [
                  "answer",
                  "stop_reason"
                ],
                "input_ports": [
                  "text"
                ]
              },
              {
                "id": "result",
                "operation": "format",
                "component": null,
                "dependencies": [
                  "generate"
                ],
                "resource": "internal",
                "output": [
                  "answer"
                ],
                "input_ports": [
                  "value"
                ]
              }
            ]
          },
          "retained": [
            "analysis",
            "prompt"
          ]
        }
      },
      {
        "sequence": 20,
        "kind": "graph.started",
        "node_id": null,
        "graph_id": "5e69d9e3-0375-5860-9a8f-796325c6f6c6",
        "payload": {}
      },
      {
        "sequence": 21,
        "kind": "node.queued",
        "node_id": "generate",
        "graph_id": "5e69d9e3-0375-5860-9a8f-796325c6f6c6",
        "payload": {
          "reason": "dependencies_satisfied"
        }
      },
      {
        "sequence": 22,
        "kind": "node.started",
        "node_id": "generate",
        "graph_id": "5e69d9e3-0375-5860-9a8f-796325c6f6c6",
        "payload": {
          "resource": "ollama"
        }
      },
      {
        "sequence": 23,
        "kind": "node.completed",
        "node_id": "generate",
        "graph_id": "5e69d9e3-0375-5860-9a8f-796325c6f6c6",
        "payload": {
          "status": "succeeded",
          "output": {
            "answer": "```json\n{\n  \"museum\": \"Cedar Museum\",\n  \"exhibit\": \"Glass Birds\",\n  \"city\": \"Hill City\",\n  \"curator\": \"Noor Lee\",\n  \"accession\": \"",
            "stop_reason": "length"
          },
          "attempts": [
            {
              "wall_ms": 11964.208899997175,
              "queue_ms": 0.049600028432905674,
              "model": "qwen2.5:7b",
              "load_ns": 8906142300,
              "prefill_ns": 359281000,
              "generation_ns": 2621525000,
              "input_tokens": 87,
              "output_tokens": 48,
              "missing_reason": null
            }
          ],
          "wall_ms": 12281.04319999693
        }
      },
      {
        "sequence": 24,
        "kind": "node.queued",
        "node_id": "result",
        "graph_id": "5e69d9e3-0375-5860-9a8f-796325c6f6c6",
        "payload": {
          "reason": "dependencies_satisfied"
        }
      },
      {
        "sequence": 25,
        "kind": "node.started",
        "node_id": "result",
        "graph_id": "5e69d9e3-0375-5860-9a8f-796325c6f6c6",
        "payload": {
          "resource": "internal"
        }
      },
      {
        "sequence": 26,
        "kind": "node.completed",
        "node_id": "result",
        "graph_id": "5e69d9e3-0375-5860-9a8f-796325c6f6c6",
        "payload": {
          "status": "succeeded",
          "output": {
            "answer": "```json\n{\n  \"museum\": \"Cedar Museum\",\n  \"exhibit\": \"Glass Birds\",\n  \"city\": \"Hill City\",\n  \"curator\": \"Noor Lee\",\n  \"accession\": \""
          },
          "attempts": [],
          "wall_ms": 316.4116999832913
        }
      },
      {
        "sequence": 27,
        "kind": "verification.started",
        "node_id": null,
        "graph_id": "5e69d9e3-0375-5860-9a8f-796325c6f6c6",
        "payload": {
          "revision": 1
        }
      },
      {
        "sequence": 28,
        "kind": "verification.completed",
        "node_id": null,
        "graph_id": "5e69d9e3-0375-5860-9a8f-796325c6f6c6",
        "payload": {
          "revision": 1,
          "truncated": true,
          "route_success_estimate": null,
          "findings": [
            {
              "verifier": "required-json-fields",
              "status": "invalid",
              "reason": "invalid_json_object",
              "wall_ms": 0.04579999949783087
            }
          ]
        }
      },
      {
        "sequence": 29,
        "kind": "graph.abstained",
        "node_id": null,
        "graph_id": "5e69d9e3-0375-5860-9a8f-796325c6f6c6",
        "payload": {
          "status": "abstained",
          "wall_ms": 14712.362300022505,
          "outputs": {},
          "verification": {
            "decision": {
              "action": "ABSTAIN",
              "reason": "truncated_answer"
            }
          }
        }
      }
    ]
  },
  {
    "slug": "retrieval",
    "title": "Evidence retrieval retry",
    "category": "Retrieval",
    "difficulty": "Advanced",
    "task": "What is the official landing beacon call sign for the North Terrace field station?",
    "status": "abstained",
    "client_wall_ms": 32297.00000002049,
    "definition": {
      "id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
      "family": "evidence",
      "revision": 0,
      "verify_answer": true,
      "outputs": [
        "result"
      ],
      "budget": {
        "deadline_seconds": 120.0,
        "max_output_tokens": 304
      },
      "max_attempts": 12,
      "nodes": [
        {
          "id": "analysis",
          "operation": "evidence_analysis",
          "component": null,
          "dependencies": [],
          "resource": "internal",
          "output": [
            "text",
            "texts",
            "retry_texts"
          ],
          "input_ports": []
        },
        {
          "id": "embed",
          "operation": "adapter",
          "component": "minilm",
          "dependencies": [
            "analysis"
          ],
          "resource": "ollama",
          "output": [
            "dimensions",
            "vectors"
          ],
          "input_ports": [
            "texts"
          ]
        },
        {
          "id": "retrieve",
          "operation": "retrieve",
          "component": null,
          "dependencies": [
            "embed"
          ],
          "resource": "database",
          "output": [
            "evidence"
          ],
          "input_ports": [
            "vectors"
          ]
        },
        {
          "id": "prompt",
          "operation": "evidence_select",
          "component": null,
          "dependencies": [
            "retrieve",
            "analysis"
          ],
          "resource": "internal",
          "output": [
            "text",
            "evidence"
          ],
          "input_ports": [
            "evidence",
            "question"
          ]
        },
        {
          "id": "generate",
          "operation": "adapter",
          "component": "qwen-fast",
          "dependencies": [
            "prompt"
          ],
          "resource": "ollama",
          "output": [
            "answer",
            "stop_reason"
          ],
          "input_ports": [
            "text"
          ]
        },
        {
          "id": "result",
          "operation": "cite",
          "component": null,
          "dependencies": [
            "generate",
            "prompt"
          ],
          "resource": "internal",
          "output": [
            "answer",
            "citations"
          ],
          "input_ports": [
            "answer",
            "evidence"
          ]
        }
      ]
    },
    "routing": {
      "policy": "capability",
      "profile": "balanced",
      "decision": {
        "selected": "qwen-fast",
        "status": "selected",
        "reason_codes": [
          "CAPABILITY_PRIORITY"
        ],
        "explanation": "Selected the first eligible, feasible route in capability order.",
        "candidates": {
          "symbolic": {
            "correctness": null,
            "latency": null,
            "budget_latency": null,
            "compute": null,
            "eligible": false,
            "budget_feasible": false,
            "utility": null,
            "reason_codes": [
              "ROUTE_DISALLOWED",
              "CAPABILITY_MISMATCH",
              "INSUFFICIENT_EVIDENCE",
              "LATENCY_BUDGET_UNVERIFIABLE"
            ],
            "method": "unavailable",
            "output_cap": 256
          },
          "qwen-fast": {
            "correctness": 0.514470015547134,
            "latency": 1706.49340000818,
            "budget_latency": 2699.06509999419,
            "compute": 415.5,
            "eligible": true,
            "budget_feasible": true,
            "utility": 0.38233100240583523,
            "reason_codes": [
              "RESIDENT_MODEL_ADVANTAGE"
            ],
            "method": "raw",
            "output_cap": 256
          },
          "qwen-strong": {
            "correctness": 0.514470015547134,
            "latency": 11312.983900003,
            "budget_latency": 11338.2810000039,
            "compute": 1939.0,
            "eligible": true,
            "budget_feasible": true,
            "utility": -0.3210990768057088,
            "reason_codes": [],
            "method": "raw",
            "output_cap": 256
          }
        }
      }
    },
    "events": [
      {
        "sequence": 1,
        "kind": "graph.created",
        "node_id": null,
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {}
      },
      {
        "sequence": 2,
        "kind": "graph.validated",
        "node_id": null,
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {}
      },
      {
        "sequence": 3,
        "kind": "graph.started",
        "node_id": null,
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {}
      },
      {
        "sequence": 4,
        "kind": "node.queued",
        "node_id": "analysis",
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "reason": "dependencies_satisfied"
        }
      },
      {
        "sequence": 5,
        "kind": "node.started",
        "node_id": "analysis",
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "resource": "internal"
        }
      },
      {
        "sequence": 6,
        "kind": "node.completed",
        "node_id": "analysis",
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "status": "succeeded",
          "output": {},
          "attempts": [],
          "wall_ms": 309.5799000002444
        }
      },
      {
        "sequence": 7,
        "kind": "node.queued",
        "node_id": "embed",
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "reason": "dependencies_satisfied"
        }
      },
      {
        "sequence": 8,
        "kind": "node.started",
        "node_id": "embed",
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "resource": "ollama"
        }
      },
      {
        "sequence": 9,
        "kind": "node.completed",
        "node_id": "embed",
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "status": "succeeded",
          "output": {},
          "attempts": [
            {
              "wall_ms": 4330.749400018249,
              "queue_ms": 0.03739999374374747,
              "model": "all-minilm:l6-v2",
              "load_ns": 4067654600,
              "prefill_ns": null,
              "generation_ns": null,
              "input_tokens": 17,
              "output_tokens": null,
              "missing_reason": "generation_metrics_inapplicable_to_embeddings"
            }
          ],
          "wall_ms": 4638.217200001236
        }
      },
      {
        "sequence": 10,
        "kind": "node.queued",
        "node_id": "retrieve",
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "reason": "dependencies_satisfied"
        }
      },
      {
        "sequence": 11,
        "kind": "node.started",
        "node_id": "retrieve",
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "resource": "database"
        }
      },
      {
        "sequence": 12,
        "kind": "node.completed",
        "node_id": "retrieve",
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "status": "succeeded",
          "output": {
            "synthetic_excerpts": [
              "North Terrace field station official landing beacon call sign. This directory entry for the official landing beacon call sign for the North Terrace field station lists no assigned call sign.",
              "North Terrace station radio roster. The official landing beacon call sign is COBALT FINCH."
            ]
          },
          "attempts": [],
          "wall_ms": 589.9853000300936
        }
      },
      {
        "sequence": 13,
        "kind": "node.queued",
        "node_id": "prompt",
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "reason": "dependencies_satisfied"
        }
      },
      {
        "sequence": 14,
        "kind": "node.started",
        "node_id": "prompt",
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "resource": "internal"
        }
      },
      {
        "sequence": 15,
        "kind": "node.completed",
        "node_id": "prompt",
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "status": "succeeded",
          "output": {
            "synthetic_excerpts": [
              "North Terrace field station official landing beacon call sign. This directory entry for the official landing beacon call sign for the North Terrace field station lists no assigned call sign."
            ]
          },
          "attempts": [],
          "wall_ms": 290.74499994749203
        }
      },
      {
        "sequence": 16,
        "kind": "node.queued",
        "node_id": "generate",
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "reason": "dependencies_satisfied"
        }
      },
      {
        "sequence": 17,
        "kind": "node.started",
        "node_id": "generate",
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "resource": "ollama"
        }
      },
      {
        "sequence": 18,
        "kind": "node.completed",
        "node_id": "generate",
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "status": "succeeded",
          "output": {
            "answer": "INSUFFICIENT EVIDENCE",
            "stop_reason": "stop"
          },
          "attempts": [
            {
              "wall_ms": 3345.245500036981,
              "queue_ms": 0.0399000127799809,
              "model": "qwen2.5:1.5b",
              "load_ns": 3042719200,
              "prefill_ns": 138084000,
              "generation_ns": 85866000,
              "input_tokens": 121,
              "output_tokens": 7,
              "missing_reason": null
            }
          ],
          "wall_ms": 3661.2840000307187
        }
      },
      {
        "sequence": 19,
        "kind": "node.queued",
        "node_id": "result",
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "reason": "dependencies_satisfied"
        }
      },
      {
        "sequence": 20,
        "kind": "node.started",
        "node_id": "result",
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "resource": "internal"
        }
      },
      {
        "sequence": 21,
        "kind": "node.completed",
        "node_id": "result",
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "status": "succeeded",
          "output": {
            "answer": "INSUFFICIENT EVIDENCE"
          },
          "attempts": [],
          "wall_ms": 311.0268000164069
        }
      },
      {
        "sequence": 22,
        "kind": "verification.started",
        "node_id": null,
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "revision": 0
        }
      },
      {
        "sequence": 23,
        "kind": "verification.completed",
        "node_id": null,
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "revision": 0,
          "truncated": false,
          "route_success_estimate": null,
          "findings": [
            {
              "verifier": "evidence-nli",
              "status": "inconclusive",
              "reason": "missing_answer_evidence",
              "wall_ms": 0.12340000830590725
            }
          ]
        }
      },
      {
        "sequence": 24,
        "kind": "escalation.requested",
        "node_id": null,
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "reason": "missing_answer_evidence",
          "action": "additional_retrieval",
          "revision": 0,
          "reserved_output_tokens": 32
        }
      },
      {
        "sequence": 25,
        "kind": "graph.revised",
        "node_id": null,
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "definition": {
            "id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
            "family": "evidence",
            "revision": 1,
            "verify_answer": true,
            "outputs": [
              "result"
            ],
            "budget": {
              "deadline_seconds": 120.0,
              "max_output_tokens": 304
            },
            "max_attempts": 12,
            "nodes": [
              {
                "id": "analysis",
                "operation": "evidence_analysis",
                "component": null,
                "dependencies": [],
                "resource": "internal",
                "output": [
                  "text",
                  "texts",
                  "retry_texts"
                ],
                "input_ports": []
              },
              {
                "id": "embed",
                "operation": "adapter",
                "component": "minilm",
                "dependencies": [
                  "analysis"
                ],
                "resource": "ollama",
                "output": [
                  "dimensions",
                  "vectors"
                ],
                "input_ports": [
                  "texts"
                ]
              },
              {
                "id": "retrieve",
                "operation": "retrieve",
                "component": null,
                "dependencies": [
                  "embed"
                ],
                "resource": "database",
                "output": [
                  "evidence"
                ],
                "input_ports": [
                  "vectors"
                ]
              },
              {
                "id": "prompt",
                "operation": "evidence_select",
                "component": null,
                "dependencies": [
                  "retrieve",
                  "analysis"
                ],
                "resource": "internal",
                "output": [
                  "text",
                  "evidence"
                ],
                "input_ports": [
                  "evidence",
                  "question"
                ]
              },
              {
                "id": "retry-embed",
                "operation": "adapter",
                "component": "minilm",
                "dependencies": [
                  "analysis"
                ],
                "resource": "ollama",
                "output": [
                  "dimensions",
                  "vectors"
                ],
                "input_ports": [
                  "texts"
                ]
              },
              {
                "id": "retry-retrieve",
                "operation": "retrieve_more",
                "component": null,
                "dependencies": [
                  "retry-embed",
                  "prompt"
                ],
                "resource": "database",
                "output": [
                  "text",
                  "evidence"
                ],
                "input_ports": [
                  "previous",
                  "vectors"
                ]
              },
              {
                "id": "generate",
                "operation": "adapter",
                "component": "qwen-fast",
                "dependencies": [
                  "retry-retrieve"
                ],
                "resource": "ollama",
                "output": [
                  "answer",
                  "stop_reason"
                ],
                "input_ports": [
                  "text"
                ]
              },
              {
                "id": "result",
                "operation": "cite",
                "component": null,
                "dependencies": [
                  "generate",
                  "retry-retrieve"
                ],
                "resource": "internal",
                "output": [
                  "answer",
                  "citations"
                ],
                "input_ports": [
                  "answer",
                  "evidence"
                ]
              }
            ]
          },
          "retained": [
            "analysis",
            "embed",
            "prompt",
            "retrieve"
          ]
        }
      },
      {
        "sequence": 26,
        "kind": "graph.started",
        "node_id": null,
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {}
      },
      {
        "sequence": 27,
        "kind": "node.queued",
        "node_id": "retry-embed",
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "reason": "dependencies_satisfied"
        }
      },
      {
        "sequence": 28,
        "kind": "node.started",
        "node_id": "retry-embed",
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "resource": "ollama"
        }
      },
      {
        "sequence": 29,
        "kind": "node.completed",
        "node_id": "retry-embed",
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "status": "succeeded",
          "output": {},
          "attempts": [
            {
              "wall_ms": 4258.464100013953,
              "queue_ms": 0.02940004924312234,
              "model": "all-minilm:l6-v2",
              "load_ns": 3999450000,
              "prefill_ns": null,
              "generation_ns": null,
              "input_tokens": 23,
              "output_tokens": null,
              "missing_reason": "generation_metrics_inapplicable_to_embeddings"
            }
          ],
          "wall_ms": 4553.302599990275
        }
      },
      {
        "sequence": 30,
        "kind": "node.queued",
        "node_id": "retry-retrieve",
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "reason": "dependencies_satisfied"
        }
      },
      {
        "sequence": 31,
        "kind": "node.started",
        "node_id": "retry-retrieve",
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "resource": "database"
        }
      },
      {
        "sequence": 32,
        "kind": "node.completed",
        "node_id": "retry-retrieve",
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "status": "succeeded",
          "output": {
            "synthetic_excerpts": [
              "North Terrace station radio roster. The official landing beacon call sign is COBALT FINCH."
            ]
          },
          "attempts": [],
          "wall_ms": 551.5155000030063
        }
      },
      {
        "sequence": 33,
        "kind": "node.queued",
        "node_id": "generate",
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "reason": "dependencies_satisfied"
        }
      },
      {
        "sequence": 34,
        "kind": "node.started",
        "node_id": "generate",
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "resource": "ollama"
        }
      },
      {
        "sequence": 35,
        "kind": "node.completed",
        "node_id": "generate",
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "status": "succeeded",
          "output": {
            "answer": "COBALT FINCH",
            "stop_reason": "stop"
          },
          "attempts": [
            {
              "wall_ms": 4343.791500024963,
              "queue_ms": 0.05989999044686556,
              "model": "qwen2.5:1.5b",
              "load_ns": 4031507900,
              "prefill_ns": 153959000,
              "generation_ns": 78261000,
              "input_tokens": 108,
              "output_tokens": 6,
              "missing_reason": null
            }
          ],
          "wall_ms": 4626.038299989887
        }
      },
      {
        "sequence": 36,
        "kind": "node.queued",
        "node_id": "result",
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "reason": "dependencies_satisfied"
        }
      },
      {
        "sequence": 37,
        "kind": "node.started",
        "node_id": "result",
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "resource": "internal"
        }
      },
      {
        "sequence": 38,
        "kind": "node.completed",
        "node_id": "result",
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "status": "succeeded",
          "output": {
            "answer": "COBALT FINCH"
          },
          "attempts": [],
          "wall_ms": 292.44370001833886
        }
      },
      {
        "sequence": 39,
        "kind": "verification.started",
        "node_id": null,
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "revision": 1
        }
      },
      {
        "sequence": 40,
        "kind": "verification.completed",
        "node_id": null,
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "revision": 1,
          "truncated": false,
          "route_success_estimate": null,
          "findings": [
            {
              "verifier": "evidence-nli",
              "status": "inconclusive",
              "reason": "nli_entailment_signals",
              "wall_ms": 2350.807500013616
            }
          ]
        }
      },
      {
        "sequence": 41,
        "kind": "graph.abstained",
        "node_id": null,
        "graph_id": "36ca8902-0626-5ccd-ad5e-fa14b597aa7e",
        "payload": {
          "status": "abstained",
          "wall_ms": 15706.329100008588,
          "outputs": {},
          "verification": {
            "decision": {
              "action": "ABSTAIN",
              "reason": "verification_unresolved"
            }
          }
        }
      }
    ]
  }
]

export default traces
