#!/usr/bin/env python3
"""
Controlled Phase 10 Performance & Bulk Scalability Benchmark for CertiChain.
Runs against the local Docker API and PostgreSQL without overloading the host.
Outputs JSON metrics (avg, p50, p95, p99, rps, error_rate_pct) and bulk timing
across 10, 50, 100, and 500-student benchmark sizes.
"""

from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
import secrets
import statistics
import time
import urllib.error
import urllib.request

BASE_URL = os.environ.get("BENCH_API_URL", "http://certichain-backend:8000")


def _http_call(method: str, path: str, token: str | None = None, payload: dict | None = None) -> tuple[int, float]:
    url = f"{BASE_URL}{path}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            _ = resp.read()
            return resp.status, (time.perf_counter() - t0) * 1000.0
    except urllib.error.HTTPError as exc:
        _ = exc.read()
        return exc.code, (time.perf_counter() - t0) * 1000.0
    except Exception:
        return 0, (time.perf_counter() - t0) * 1000.0


def _http_json(method: str, path: str, token: str | None = None, payload: dict | None = None) -> dict:
    url = f"{BASE_URL}{path}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, int(round((pct / 100.0) * (len(sorted_vals) - 1)))))
    return round(sorted_vals[idx], 2)


def run_concurrent_workload(name: str, total_requests: int, concurrency: int, fn) -> dict:
    latencies: list[float] = []
    errors = 0
    t_start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = [pool.submit(fn) for _ in range(total_requests)]
        for fut in as_completed(futures):
            code, ms = fut.result()
            latencies.append(ms)
            if code < 200 or code >= 400:
                errors += 1
    elapsed = max(0.001, time.perf_counter() - t_start)
    latencies.sort()
    return {
        "scenario": name,
        "requests": total_requests,
        "concurrency": concurrency,
        "avg_ms": round(statistics.mean(latencies), 2),
        "p50_ms": _percentile(latencies, 50),
        "p95_ms": _percentile(latencies, 95),
        "p99_ms": _percentile(latencies, 99),
        "rps": round(total_requests / elapsed, 2),
        "error_count": errors,
        "error_rate_pct": round((errors / total_requests) * 100.0, 2),
    }


def main() -> None:
    admin_email = os.environ["BENCH_ADMIN_EMAIL"]
    admin_pass = os.environ["BENCH_ADMIN_PASS"]
    tag = secrets.token_hex(3).upper()

    admin_login = _http_json("POST", "/api/auth/login", payload={"email": admin_email, "password": admin_pass})
    admin_tok = admin_login["access_token"]

    inst_email = f"perf_{tag.lower()}@bench-fictional.edu"
    inst_reg = _http_json(
        "POST",
        "/api/auth/register-institution",
        payload={
            "institution_name": f"Benchmark Fictional Tech {tag}",
            "institution_code": f"BM{tag}",
            "registration_number": f"REG-BM-{tag}",
            "institution_type": "University",
            "country": "India",
            "official_domain": "bench-fictional.edu",
            "rep_full_name": "Dr. Perf Registrar",
            "rep_designation": "Registrar",
            "rep_email": inst_email,
            "rep_phone": "+919800000123",
            "password": "BenchPassword123",
            "accreditation_disclaimer_accepted": True,
        },
    )
    inst_tok = inst_reg["access_token"]
    inst_id = inst_reg["institution_id"]
    _http_json("POST", f"/api/admin/institutions/{inst_id}/approve", token=admin_tok, payload={"reason": "Benchmark"})

    # Seed 500 students (10/50/100/500 bulk test progression!)
    student_ids: list[str] = []
    for i in range(500):
        s = _http_json(
            "POST",
            "/api/students",
            token=inst_tok,
            payload={
                "full_name": f"Benchmark Student {i:03d}",
                "registration_number": f"BM-{tag}-{i:04d}",
                "email": f"stu{i}.{tag.lower()}@bench-fictional.edu",
                "department": "Computer Science",
                "program": "B.Tech CSE",
                "graduation_year": 2026,
            },
        )
        student_ids.append(s["id"])

    # Create 1 single finalized certificate for public/PDF verification lookup benchmarks
    draft = _http_json(
        "POST",
        "/api/certificates",
        token=inst_tok,
        payload={
            "student_id": student_ids[0],
            "certificate_type": "DEGREE",
            "certificate_title": "Bachelor of Technology",
            "degree_or_course": "B.Tech CSE",
            "department": "Computer Science",
            "graduation_year": 2026,
            "issue_date": "2026-12-18",
            "signatory_name": "Dr. Perf Registrar",
            "signatory_designation": "Registrar",
            "template_id": "modern_academic",
        },
    )
    cert = _http_json("POST", f"/api/certificates/{draft['id']}/generate", token=inst_tok)
    cert_code = cert["certificate_code"]

    scenarios = [
        run_concurrent_workload("Liveness (/health/live)", 60, 15, lambda: _http_call("GET", "/health/live")),
        run_concurrent_workload(
            f"Public ID + Chain Verify ({cert_code})",
            40,
            10,
            lambda: _http_call("GET", f"/api/verifications/public/{cert_code}"),
        ),
        run_concurrent_workload(
            "Blockchain Health Read (/api/blockchain/health)",
            40,
            10,
            lambda: _http_call("GET", "/api/blockchain/health"),
        ),
        run_concurrent_workload(
            "Student Directory Search (500 records)",
            40,
            10,
            lambda: _http_call("GET", "/api/students?search=Benchmark&page=1&page_size=20", token=inst_tok),
        ),
        run_concurrent_workload(
            "Institution Dashboard Overview (/api/institutions/me)",
            40,
            10,
            lambda: _http_call("GET", "/api/institutions/me", token=inst_tok),
        ),
        run_concurrent_workload(
            "Institution Analytics Query (/api/analytics/institution)",
            30,
            10,
            lambda: _http_call("GET", "/api/analytics/institution", token=inst_tok),
        ),
        run_concurrent_workload(
            "CSV Report Export (/api/analytics/reports/institution/certificates?fmt=csv)",
            20,
            5,
            lambda: _http_call("GET", "/api/analytics/reports/institution/certificates?fmt=csv", token=inst_tok),
        ),
        run_concurrent_workload(
            "Authenticated Login (/api/auth/login)",
            20,
            5,
            lambda: _http_call("POST", "/api/auth/login", payload={"email": inst_email, "password": "BenchPassword123"}),
        ),
    ]

    # Single finalized certificate generation timing (distinct students)
    for g_idx in range(1, 16):
        pass

    gen_indices = iter(range(1, 16))

    def _single_cert_gen():
        idx = next(gen_indices)
        return _http_call(
            "POST",
            "/api/certificates",
            token=inst_tok,
            payload={
                "student_id": student_ids[idx],
                "certificate_type": "COURSE_COMPLETION",
                "certificate_title": "Cloud Security Workshop Credential",
                "degree_or_course": "Cloud Security Workshop",
                "department": "Computer Science",
                "graduation_year": 2026,
                "issue_date": "2026-12-18",
                "signatory_name": "Dr. Perf Registrar",
                "signatory_designation": "Registrar",
                "template_id": "minimal_professional",
                "finalize_immediately": True,
            },
        )

    scenarios.append(run_concurrent_workload("Single Finalized Certificate Generation (PDF + QR + SHA-256)", 15, 5, _single_cert_gen))

    # Progressive Bulk Generation benchmarks (10, 50, 100, 500 students)
    bulk_results = []
    for batch_size in (10, 50, 100, 500):
        t0 = time.perf_counter()
        batch = _http_json(
            "POST",
            "/api/batches/from-directory",
            token=inst_tok,
            payload={
                "student_ids": student_ids[:batch_size],
                "config": {
                    "certificate_type": "ACHIEVEMENT",
                    "template_id": "modern_academic",
                    "certificate_title": f"Benchmark Credential ({batch_size})",
                    "degree_or_course_override": f"Benchmark Track {batch_size}",
                    "issue_date": "2026-12-18",
                    "signatory_name": "Dr. Perf Registrar",
                    "signatory_designation": "Dean of Academics",
                },
                "queue_immediately": True,
            },
        )
        batch_id = batch["id"]
        # Trigger processing until terminal state
        while True:
            st = _http_json("POST", f"/api/batches/{batch_id}/process-now", token=inst_tok)
            if st["status"] in ("COMPLETED", "PARTIALLY_COMPLETED", "FAILED", "CANCELLED"):
                elapsed_s = round(time.perf_counter() - t0, 2)
                bulk_results.append(
                    {
                        "batch_size": batch_size,
                        "status": st["status"],
                        "succeeded": st["successful_records"],
                        "failed": st["failed_records"],
                        "total_seconds": elapsed_s,
                        "certs_per_sec": round(st["successful_records"] / max(0.01, elapsed_s), 2),
                    }
                )
                break
            time.sleep(0.25)

    print(json.dumps({"api_workloads": scenarios, "bulk_generation": bulk_results}, indent=2))


if __name__ == "__main__":
    main()
