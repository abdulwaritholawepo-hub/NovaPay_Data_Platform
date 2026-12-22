import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from production_database.production_DB_connection import production_database_engine_connection
from analytics_database.analytics_DB_connection import analytics_database_engine_connection

from gold_batch_loader.customer_incremental_checkpoint_initializer import initialize_customer_incremental_checkpoints

from gold_incremental_loader.customer_event_pipeline_orchestrator import run_customer_event_pipeline
from pprint import pprint

def execution():
    production_engine = None
    analytics_engine = None
    try:
        production_engine = production_database_engine_connection()
        analytics_engine = analytics_database_engine_connection()
        initialize_customer_incremental_checkpoints(production_engine=production_engine,
                                                    analytics_engine=analytics_engine)

        customer_pipeline_summary = run_customer_event_pipeline(analytics_engine=analytics_engine,
                                    production_engine=production_engine)
        (
            valid_events_count,
            invalid_events_count,
            total_events_retrieved,
            successfully_processed_count,
            unchanged_events_count,
            failed_events_count,
            retry_attempts_count,
            invalid_checkpoints_count,
            blocked_customers_count,
            retry_log_reconciliation_issues
        ) = customer_pipeline_summary
        customer_pipeline_report = {
         "total_events_retrieved": total_events_retrieved,
          "valid_events": valid_events_count,
          "invalid_events": invalid_events_count,
          "successfully_processed": successfully_processed_count,
          "unchanged_events": unchanged_events_count,
          "failed_events":failed_events_count,
          "retry_attempts": retry_attempts_count,
          "invalid_checkpoints": invalid_checkpoints_count,
          "blocked_customers": blocked_customers_count,
          "retry_log_reconciliation_issues": retry_log_reconciliation_issues
            }
    finally:
        if production_engine is not None:

            production_engine.dispose()
        if analytics_engine is not None:

            analytics_engine.dispose()

    return customer_pipeline_report
if __name__ == "__main__":
    customer_pipeline_report = execution()
    pprint(customer_pipeline_report)
