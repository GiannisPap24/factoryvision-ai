---
name: factoryvision-industrial
description: Plan or check FactoryVision 6B offline industrial handoffs, sender interruptions and supervisor restart with synthetic requests. Use for simulation and recovery evidence before any equipment-specific work.
---

# Industrial rehearsal

Read [simulated handoffs](../../../docs/protocols/offline-readiness.md#6b-simulated-handoffs)
and the [station drills](../../../docs/protocols/station-maintenance.md#6b-process-interruption).
Choose the smallest relevant rehearsal in the approved Windows environment.

- For duplicates, link loss, timeout or scripted restart use
  `python -I -B -m factoryvision.readiness integration`.
- For a stopped sender with surviving supervisor use
  `python -I -B -m factoryvision.maintenance restart`.
- For loss of the supervisor use
  `python -I -B -m factoryvision.maintenance supervisor`.

Read each scenario's status even after exit zero. Compare request count, receipt,
manual takeover and reconciliation with the expected transition. Record holds
separately from manual starts. Never automatically replay uncertain requests.
The drill uses disposable synthetic state. It cannot prove delivery, durable
custody, machine safety, operator identity or latency on real equipment.

Keep real PLCs, lines, networks, cameras, production databases and actuation
outside the rehearsal. Identify the specific interface, responsible operator,
interlocks, stop conditions and missing evidence for a later attended decision.
