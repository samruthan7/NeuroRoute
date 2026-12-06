"""Serial validation for an approved Studio deployment. Prints check names only."""

import argparse
import getpass
import re
import sys
import time
import warnings
from urllib.parse import urlsplit
from uuid import uuid4

import httpx

TERMINAL = {"completed", "failed", "abstained", "timed_out", "cancelled"}
PROXY = "/api/studio"


def require(condition, label):
    if not condition:
        raise SystemExit(f"FAILED: {label}")
    print(f"PASS: {label}", flush=True)


def status(response, expected, label):
    require(response.status_code == expected, f"{label} (HTTP {response.status_code})")
    return response


def origin(value, *, local=False):
    parsed = urlsplit(value)
    if (
        parsed.username
        or parsed.password
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
        or not parsed.hostname
    ):
        raise SystemExit(
            "Provide an origin without credentials, paths, or query strings."
        )
    if not local and parsed.scheme != "https":
        raise SystemExit("Hosted smoke requires HTTPS.")
    if local and (
        parsed.scheme != "http" or parsed.hostname not in {"localhost", "127.0.0.1"}
    ):
        raise SystemExit("Local smoke requires a loopback HTTP origin.")
    return value.rstrip("/")


def check_gateway(gateway, password, owner):
    with httpx.Client(
        base_url=gateway, follow_redirects=False, timeout=12, trust_env=False
    ) as client:
        bypass = {"ngrok-skip-browser-warning": "1"}
        owner_header = {**bypass, "X-NeuroRoute-Owner-Authorization": f"Bearer {owner}"}
        auth = httpx.BasicAuth("neuroroute-studio", password)
        route = "/api/v1/session"
        status(
            client.get(route, headers=owner_header),
            401,
            "Gateway rejects owner token alone",
        )
        status(
            client.get(
                route, headers=owner_header, auth=("neuroroute-studio", "invalid")
            ),
            401,
            "Gateway rejects wrong credential",
        )
        status(
            client.get(route, headers=bypass, auth=auth),
            401,
            "Gateway requires owner token",
        )
        status(
            client.get(route, headers=owner_header, auth=auth),
            200,
            "Gateway and owner authentication",
        )
        for path in ("/docs", "/openapi.json", "/v1/runs"):
            status(
                client.get(path, headers=owner_header, auth=auth),
                404,
                f"Gateway denies {path}",
            )
        status(
            client.delete(route, headers=owner_header, auth=auth),
            404,
            "Gateway denies unapproved method",
        )


def poll(client, path):
    end = time.monotonic() + 120
    while time.monotonic() < end:
        response = client.get(path)
        if response.status_code != 200:
            raise SystemExit(f"Execution snapshot failed (HTTP {response.status_code})")
        row = response.json()
        if row["status"] in TERMINAL:
            return row
        time.sleep(1)
    raise SystemExit("Execution exceeded the smoke polling window.")


def studio(studio_origin, token_a, token_b, gateway_password=None, *, check_waf=False):
    headers = {"Origin": studio_origin}
    with (
        httpx.Client(
            base_url=studio_origin, follow_redirects=False, timeout=20, trust_env=False
        ) as a,
        httpx.Client(
            base_url=studio_origin, follow_redirects=False, timeout=20, trust_env=False
        ) as b,
    ):
        status(a.get(f"{PROXY}/session"), 401, "Anonymous Studio API rejection")
        status(
            a.get("/api/studio-benchmark"),
            401,
            "Anonymous workspace publication rejection",
        )
        evaluation = status(
            a.get("/evaluation"), 200, "Public recorded evaluation"
        ).text
        private = [value for value in (token_a, token_b, gateway_password) if value]
        chunks = sorted(set(re.findall(r'/_next/static/[^"\s<>]+\.js', evaluation)))
        require(bool(chunks), "Public browser bundles discoverable")
        for chunk in chunks:
            bundle = a.get(chunk)
            if bundle.status_code != 200 or any(
                value in bundle.text for value in private
            ):
                raise SystemExit("FAILED: browser bundle access or credential scan")
        require(
            not any(value in evaluation for value in private),
            "Public HTML and browser bundles omit supplied credentials",
        )
        for name in (
            "Fixed Qwen 1.5B",
            "Fixed Qwen 7B",
            "Capability routing",
            "Capability + verification and escalation",
            "Learned + verification and escalation",
            "R6 performance acceptance remains open",
            "Paired effects and uncertainty",
            "Symbolic correction",
            "Small-to-large retry",
            "Evidence retrieval retry",
        ):
            require(name in evaluation, f"Recorded evidence visible for {name}")
        status(
            a.post(
                "/api/session", headers={"Origin": "https://invalid.example"}, json={}
            ),
            403,
            "Wrong Origin rejection",
        )
        for client, token in ((a, token_a), (b, token_b)):
            response = status(
                client.post("/api/session", headers=headers, json={"token": token}),
                200,
                "Owner login",
            )
            cookie = response.headers.get("set-cookie", "").lower()
            require(
                "httponly" in cookie
                and "samesite=strict" in cookie
                and (not studio_origin.startswith("https:") or "secure" in cookie),
                "Session cookie flags",
            )
        status(
            a.post(f"{PROXY}/runs", headers=headers, content=b"x" * 16385),
            413,
            "Studio write size limit",
        )
        require(
            status(a.get(f"{PROXY}/system/nli"), 200, "NLI status").json()["available"],
            "NLI prerequisites",
        )
        policies = status(
            a.get(f"{PROXY}/routing/policies"), 200, "Routing policies"
        ).json()
        require(
            any(row["mode"] == "capability" and row["default"] for row in policies),
            "Capability routing default",
        )
        require(
            status(
                a.get(f"{PROXY}/models/status"), 200, "Trained routing artifacts"
            ).json()["learned_available"],
            "Learned artifacts available",
        )
        components = status(
            a.get(f"{PROXY}/components"), 200, "Component registry"
        ).json()["components"]
        require(
            {"qwen-fast", "qwen-strong", "symbolic", "minilm"}.issubset(
                {row["id"] for row in components}
            ),
            "All adapters registered",
        )
        status(
            a.get(f"{PROXY}/system/resources"), 200, "Measured host resource endpoint"
        )
        preview = status(
            a.post(
                f"{PROXY}/routing/preview",
                headers=headers,
                json={
                    "text": "Give one advantage of a hash table.",
                    "mode": "capability",
                    "max_output_tokens": 256,
                },
            ),
            200,
            "Capability route preview",
        ).json()["decision"]
        require(
            bool(preview["selected"]) and bool(preview["candidates"]),
            "Route choice and candidate decisions returned",
        )
        require(
            any(
                candidate["correctness"] is not None
                for candidate in preview["candidates"].values()
            ),
            "Trained route correctness estimate observed",
        )
        if any(
            row["mode"] == "learned" and row["authorized"] and row["available"]
            for row in policies
        ):
            learned = status(
                a.post(
                    f"{PROXY}/graphs/compile",
                    headers=headers,
                    json={
                        "text": "Explain one use of a hash table.",
                        "routing_mode": "learned",
                        "budget": {"deadline_seconds": 90, "max_output_tokens": 256},
                    },
                ),
                200,
                "Authorized learned route compiled",
            ).json()
            require(bool(learned.get("nodes")), "Learned graph has executable nodes")
        else:
            print(
                "PENDING: live learned graph requires an authorized learned-routing demonstration owner"
            )
        run = status(
            a.post(
                f"{PROXY}/runs",
                headers={**headers, "Idempotency-Key": str(uuid4())},
                json={
                    "component": "qwen-fast",
                    "input": {"text": "Name one property of a square."},
                    "budget": {"deadline_seconds": 90, "max_output_tokens": 24},
                },
            ),
            202,
            "Development inference admitted",
        ).json()
        run_path = f"{PROXY}/runs/{run['run_id']}"
        result = poll(a, run_path)
        require(
            result["status"] == "completed" and bool(result["result"]),
            "Inference persisted",
        )
        telemetry = status(
            a.get(f"{run_path}/telemetry"), 200, "Persisted provider telemetry"
        ).json()
        require(
            any(
                item["telemetry"].get("provider_request_dispatched")
                for item in telemetry["attempts"]
            ),
            "Real provider dispatch",
        )
        status(b.get(run_path), 404, "Cross-owner run rejection")
        status(b.get(f"{run_path}/telemetry"), 404, "Cross-owner telemetry rejection")

        graph = status(
            a.post(
                f"{PROXY}/graphs/execute",
                headers={**headers, "Idempotency-Key": str(uuid4())},
                json={
                    "text": "Calculate 17 times 13 exactly.",
                    "calculations": [
                        {"operation": "arithmetic", "expression": "17*13"}
                    ],
                    "verify_answer": True,
                    "budget": {"deadline_seconds": 45, "max_output_tokens": 32},
                },
            ),
            202,
            "Verified symbolic graph admitted",
        ).json()
        graph_path = f"{PROXY}/graphs/{graph['graph_id']}"
        with a.stream("GET", f"{graph_path}/events") as stream:
            status(stream, 200, "Live SSE response")
            require(
                stream.headers.get("content-type", "").startswith("text/event-stream"),
                "SSE content type",
            )
            cursor = next(
                (line[4:] for line in stream.iter_lines() if line.startswith("id: ")),
                None,
            )
            require(cursor is not None, "First event delivered before stream closed")
        with a.stream(
            "GET", f"{graph_path}/events", headers={"Last-Event-ID": cursor}
        ) as stream:
            status(stream, 200, "SSE reconnect")
            lines = list(stream.iter_lines())
            require(
                any(line == "event: graph.completed" for line in lines),
                "SSE terminal result replayed",
            )
            require(f"id: {cursor}" not in lines, "Replay skips acknowledged cursor")
        status(b.get(f"{graph_path}/events"), 404, "Cross-owner SSE rejection")
        require(
            poll(a, graph_path)["definition"]["verify_answer"],
            "Persisted verified graph",
        )

        active = status(
            a.post(
                f"{PROXY}/graphs/execute",
                headers={**headers, "Idempotency-Key": str(uuid4())},
                json={
                    "text": "Write a short overview of queueing systems.",
                    "budget": {"deadline_seconds": 90, "max_output_tokens": 256},
                },
            ),
            202,
            "Cancellation exercise admitted",
        ).json()
        active_path = f"{PROXY}/graphs/{active['graph_id']}"
        status(
            a.post(f"{active_path}/cancel", headers=headers, json={}),
            200,
            "Cancellation request",
        )
        require(poll(a, active_path)["status"] == "cancelled", "Cancellation persisted")
        if check_waf:
            for _ in range(11):
                response = a.post("/api/session", headers=headers, json={})
                if response.status_code == 429:
                    break
                if response.status_code != 400:
                    raise SystemExit(
                        "FAILED: unexpected response during sign-in rate-limit check"
                    )
            status(response, 429, "Vercel sign-in rate limit")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--studio", required=True)
    parser.add_argument("--gateway")
    parser.add_argument("--local", action="store_true")
    parser.add_argument("--gateway-only", action="store_true")
    parser.add_argument(
        "--check-waf",
        action="store_true",
        help="Exercise the reviewed Vercel sign-in rule from a dedicated test IP.",
    )
    args = parser.parse_args()
    if args.local == bool(args.gateway):
        parser.error("Use --gateway after approved activation, or --local on loopback.")
    if args.local and args.check_waf:
        parser.error("--check-waf requires the approved hosted firewall.")
    if args.gateway_only and (args.local or args.check_waf):
        parser.error(
            "--gateway-only requires --gateway and runs without the Studio smoke."
        )
    studio_origin = origin(args.studio, local=args.local)
    gateway = origin(args.gateway) if args.gateway else None
    if not sys.stdin.isatty():
        parser.error("Use an interactive terminal for hidden credential prompts.")
    warnings.simplefilter("error", getpass.GetPassWarning)
    token_a = getpass.getpass("Dedicated smoke-a token: ")
    if args.gateway_only:
        check_gateway(gateway, getpass.getpass("Gateway password: "), token_a)
        return
    token_b = getpass.getpass("Dedicated smoke-b token: ")
    require(
        token_a != token_b and all(len(token) == 43 for token in (token_a, token_b)),
        "Distinct test tokens supplied",
    )
    password = getpass.getpass("Gateway password: ") if gateway else None
    if gateway:
        check_gateway(gateway, password, token_a)
    studio(studio_origin, token_a, token_b, password, check_waf=args.check_waf)


if __name__ == "__main__":
    try:
        main()
    except (httpx.HTTPError, ValueError, KeyError, StopIteration) as error:
        raise SystemExit(f"FAILED: smoke stopped ({type(error).__name__})") from None
