# NovaPay Customer Pipeline Completion Checkpoint

**Checkpoint date:** 26 December 2026  
**Repository:** `abdulwaritholawepo-hub/NovaPay_Data_Platform`  
**Branch:** `main`  
**Scope:** Customer event capture and incremental processing through the Gold customer dimension  
**Checkpoint status:** Implementation and the planned targeted verification are complete; see the verification boundaries below before treating this as a claim that the entire repository is fully tested.

---

## 1. Purpose and scope

This checkpoint records the customer pipeline implementation, the engineering decisions that define its behaviour, the tests actually run, and the remaining limitations. It is intended to be the handover baseline before merchant-domain work begins.

The customer pipeline is the only domain in scope for this checkpoint. Merchant and transaction processing are not being declared complete or included in this sign-off.

The existing `gold.dim_customer` schema is a protected interface and is not to be changed as part of this checkpoint.

## 2. Customer pipeline architecture

The production customer database is the source of truth. Customer changes are captured as ordered events, retrieved and validated, transformed, then applied to the analytics database using a coordinated SCD Type 2 and checkpoint transaction.

High-level flow:

```text
Production database
  └─ dbo.Customers
       └─ dbo.CustomerChangeEvents
              │
              ▼
Event retrieval and validation
  ├─ Read events after each customer's checkpoint
  ├─ Validate event metadata and customer snapshot
  └─ Identify invalid events and invalid checkpoints
              │
              ▼
Customer event transformation
              │
              ▼
Customer event pipeline orchestrator
  ├─ Per-customer ordering and blocking
  ├─ Failure recording
  ├─ Transient error classification and retries
  └─ Reconciliation issue collection
              │
              ▼
Analytics transaction coordinator
  ├─ Lock and verify customer checkpoint
  ├─ Apply Gold customer SCD Type 2 change
  └─ Advance checkpoint in the same transaction
              │
              ▼
Analytics database
  ├─ gold.dim_customer
  └─ gold.customer_incremental_checkpoint
```

The application entry point, `main.py`, creates the production and analytics engines, initializes customer incremental checkpoints, runs the customer event pipeline, builds the execution report, and disposes both engines in a `finally` block. The orchestrator remains independently callable and is not coupled to `main.py`.

## 3. Implemented stages and key decisions

### 3.1 Event capture

- Customer creation captures the initial customer snapshot as a `customer_insert` event with sequence 1.
- Customer updates capture `customer_update` events with increasing per-customer sequence numbers.
- Customer row changes and their event capture are performed in the caller's transaction.
- Creation uses SQL Server locking (`UPDLOCK, HOLDLOCK`) when checking the account number, helping prevent duplicate creation under concurrent requests.
- A duplicate account returns `None`; an update that makes no change does not create a new event.
- Event metadata includes the customer identifier, event type, sequence, effective timestamp, and recorded timestamp, alongside the captured customer snapshot.

### 3.2 Checkpoint initialization and retrieval

- The analytics checkpoint is the authoritative record of the last successfully processed event sequence for each customer.
- Retrieval selects events whose sequence is greater than the customer's last processed sequence and orders them by customer and event sequence.
- Validation checks event metadata, snapshot consistency, and checkpoint validity.
- Invalid events and invalid checkpoint records are surfaced separately; invalid data is not silently treated as successfully processed.
- `processed_at` is not used as the authoritative incremental boundary.

### 3.3 Transformation

- Validated customer events are transformed before loading into the Gold dimension.
- Event metadata is carried with the transformed customer so the coordinator can validate identity, event type, sequence, and effective timestamp.
- The event's `effective_at` timestamp is used for the SCD Type 2 change boundary.

### 3.4 SCD Type 2 and atomic checkpoint advancement

- The transaction coordinator opens one analytics transaction for checkpoint verification, SCD Type 2 application, and checkpoint advancement.
- It locks and reads the customer's checkpoint using `UPDLOCK, HOLDLOCK`.
- It verifies that the stored sequence equals the expected previous sequence.
- The new sequence must be exactly one greater than the expected sequence.
- The checkpoint update is conditional on the expected previous value; an unexpected affected-row count raises a checkpoint conflict.
- If SCD Type 2 processing or checkpoint advancement fails, the transaction rolls back. This prevents the Gold dimension and checkpoint from being left out of sync by a partially committed event.
- The existing `gold.dim_customer` schema remains unchanged.

### 3.5 Orchestration, failure isolation, and retries

- Events are processed in sequence order.
- An invalid or failed event blocks later events for the same customer during that run; unrelated customers can continue.
- Checkpoint conflicts, integrity errors, non-transient database errors, and generic processing errors are handled without treating them as transient retries.
- SQL Server deadlock (1205) and lock-timeout (1222) errors are classified as transient by the current classifier.
- The configured processing limit is three attempts, with retry delays of one and two seconds.
- Failure and retry logging is guarded so a logging failure can be surfaced as a reconciliation issue rather than silently disappearing.
- The execution report includes retrieved, valid, invalid, processed, unchanged, failed, retry, invalid-checkpoint, blocked-customer, and reconciliation metrics.

## 4. Verification evidence

The following results were supplied from runs against the project environment on 26 December 2026.

### 4.1 Manual end-to-end scenarios

| Scenario | Observed evidence | Result |
|---|---|---|
| Customer creation | Customer 44 created; insert event 62, sequence 1; one event captured | Passed |
| First pipeline execution | One event retrieved, validated, and processed; no failures or retries; checkpoint advanced to 1 | Passed |
| Customer update | Customer 44 wallet balance changed from 10,000.00 to 15,000.00; update event 63, sequence 2 | Passed |
| SCD Type 2 history | Previous Gold version closed; new current version created with wallet balance 15,000.00 | Passed |
| Checkpoint after update | Customer 44 checkpoint advanced to sequence 2 | Passed |
| Empty subsequent run | No events retrieved or processed; no failures, retries, or reconciliation issues | Passed |

The empty-run report was supplemented by a read-only Gold aggregation for customer 44 showing two dimension versions, one current version, and current wallet balance 15,000.00. This is the evidence for the observed no-duplicate outcome in that scenario.

### 4.2 Orchestrator unit tests

Command:

```powershell
python -m pytest gold_incremental_loader/test_customer_event_pipeline_orchestrator.py -v
```

Result: **21 passed, 0 failed**.

Coverage included:

- Empty pipeline and successful processing.
- Passing both database engines to retrieval.
- Invalid event blocking and invalid checkpoint reconciliation.
- Successful and unchanged event handling.
- Isolation of failures between customers.
- Checkpoint conflicts and customer blocking.
- Integrity and non-transient database errors.
- Transient retry success on the second and third attempts.
- Retry exhaustion.
- Retry registration/completion logging failures.
- Generic failure logging and continuation for other customers.
- Event ordering and expected sequence values.
- Retry attempt and delay configuration.

These are orchestrator unit tests using mocked dependencies. They verify orchestration logic, not database integration by themselves.

### 4.3 SQL Server integration tests

Command:

```powershell
$env:NOVAPAY_RUN_SQLSERVER_INTEGRATION_TESTS="1"
python -m pytest gold_incremental_loader/test_customer_event_pipeline_integration.py -v
```

Result: **1 passed, 0 failed**.

Test: `test_scd2_changes_roll_back_when_checkpoint_advancement_fails`.

This test verified against SQL Server that a checkpoint advancement failure rolls back the SCD Type 2 change in the analytics transaction.

Command:

```powershell
$env:NOVAPAY_RUN_SQLSERVER_INTEGRATION_TESTS="1"
python -m pytest production_database/test_concurrent_updates.py -v
```

Result: **1 passed, 0 failed**.

Test: `test_concurrent_customer_updates`.

This test exercised concurrent updates against the production database and passed.

### 4.4 Verification totals in this checkpoint

| Verification group | Result |
|---|---:|
| Orchestrator unit tests | 21 passed |
| SQL Server rollback integration test | 1 passed |
| SQL Server concurrent update integration test | 1 passed |
| Manual end-to-end scenarios | 3 scenarios passed |

The counts above are deliberately separated by test type. The manual end-to-end scenarios are not included in the pytest test count.

## 5. Known limitations and follow-up items

1. **Repository-wide test suite:** A full repository-wide pytest run was not part of this final verification. The passing results in this checkpoint must not be described as proof that every project test collects and passes.
2. **Integration coverage breadth:** The two SQL Server integration tests cover specific rollback and concurrency behaviours. They do not exercise every possible database outage, deadlock, lock timeout, process crash, or recovery scenario.
3. **Unit versus integration evidence:** The 21 orchestrator tests use mocks. Their results should be interpreted alongside, not instead of, SQL Server integration and manual end-to-end evidence.
4. **Dependency warning:** The test runs emitted an AnyIO/pytest warning because the installed plugin imports the deprecated `_pytest.python.CallSpec2` alias. It did not fail the tests.
5. **Test timestamp warning:** The concurrent update test emitted a deprecation warning for `datetime.utcnow()`. The test helper should eventually use a timezone-aware UTC timestamp.
6. **Operational monitoring:** This checkpoint records the implemented execution summary and reconciliation reporting. It does not claim that production alerting, dashboards, or an operational on-call process have been implemented.

These warnings are cleanup items, not failures in the recorded test runs. The repository-wide suite and broader operational recovery testing remain outside the evidence gathered here.

## 6. Protected engineering decisions

The following decisions should be preserved during future customer-domain maintenance:

- Do not change the `gold.dim_customer` schema as part of unrelated pipeline work.
- Treat `gold.customer_incremental_checkpoint` as the authoritative incremental processing boundary.
- Do not reset existing customer checkpoints during normal runs.
- Preserve event sequence ordering and per-customer failure isolation.
- Keep SCD Type 2 application and checkpoint advancement in the same analytics transaction.
- Keep the orchestrator independently testable and separate from the application entry point.
- Do not reintroduce retired legacy customer batch loaders without an explicit architectural decision.

## 7. Closure assessment and next domain

Based on the evidence listed above, the customer event pipeline's planned implementation and targeted verification are complete enough to proceed to a formal customer-domain closure decision.

This is a scoped engineering assessment, not a claim of exhaustive production certification. Before broader release sign-off, the repository-wide test suite and additional operational recovery scenarios should be assessed separately.

**Recommended next project phase:** begin merchant-domain discovery and implementation planning only after preserving this checkpoint as the customer baseline. Merchant processing is not covered by this document and must have its own implementation and verification criteria.

---

*Checkpoint recorded 26 December 2026.*
