# Technical review · Face-tracking simulator harness

Reviewed the harness through `98c77c7`, including the portrait scene, launch wrapper, readiness and scripted scenarios. The harness exercises the real tracker and layer with controllable simulated bearings. The existing rehearsal records are for simulated pose behavior. They cannot establish motor convergence or camera timing on the Wireless robot.

## Findings

### P2 · Fail the run when the launched simulator or a required action fails

`wait_ready.py` exits successfully on a reported daemon error or after its polling deadline. It checks a fixed port without identifying the process that was just launched. `drive.py` turns HTTP errors into dictionaries and the `call` scenario step prints those dictionaries and continues. The walkthrough can therefore exit successfully after a failed tracking or mode command and leave a plausible-looking log. Check the owned child process and camera readiness, return a nonzero status on launch failure, and fail required scenario commands while permitting deliberately expected responses. [Wait logic](wait_ready.py#L6) · [Launcher](run_sim.sh#L12) · [Scenario calls](drive.py#L5) · [Scenario dispatch](drive.py#L39)

### P2 · Manage only the owned simulator process

Startup sends `SIGKILL` to every process matching the launcher command line before creating a new instance. It can terminate another rehearsal, and killing prevents ordinary cleanup. The launcher also uses fixed shared files and a fixed port. Record the child PID and work directory for the current run, use a graceful stop with bounded escalation for that child, and isolate per-run files if parallel rehearsals are needed. Check the portrait download before launching and write panel updates atomically so telemetry and the renderer see complete states. [Launcher](run_sim.sh#L9) · [Panel writer](drive.py#L13) · [Panel reader](launcher.py#L60)

## Verification

Reviewed source and the recorded rehearsal outcomes. With mock HTTP responses, both the readiness script and a scenario with a failed required call returned normally after printing the error. The upstream combined simulator tests were checked separately. The full harness was outside this run. [Simulator backend review](../../upstream/reachy_mini_sim_fix/TECHNICAL_REVIEW_2026-12-07.md)
