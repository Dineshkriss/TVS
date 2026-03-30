"""
TVS Automated Execution Pipeline (Airflow DAG)

This DAG manages the complete lifecycle of a Threshold & Valve Service (TVS)
controlled flood test. It ensures components are brought online in 
the correct dependency order.

Stages:
- INIT_TELEMETRY: Start up the metrics scraping engines.
- WARMUP_PHASE: Allow time for initial metric gathering.
- START_CONTROLLER: Initialize the TVS decision engine.
- LAUNCH_GENERATORS: Trigger the specific tool attacks against the target.
- TEARDOWN: Conclude testing and prepare results.
"""

import datetime
from airflow import DAG
from airflow.operators.bash import BashOperator

default_args = {
    'owner': 'tvs_automation',
    'depends_on_past': False,
    'start_date': datetime.datetime(2023, 1, 1),
    'retries': 1,
}

dag = DAG(
    'tvs_experiment_orchestration',
    default_args=default_args,
    description='Automated execution of TVS-controlled flood experiments',
    schedule_interval=None,
    catchup=False,
    max_active_runs=1,
)

# Phase 1: Initialize Telemetry
init_telemetry = BashOperator(
    task_id='init_telemetry',
    bash_command='cd /home/radkriss/Documents/Work/DDoS_Works/TVS && docker compose up -d prometheus',
    dag=dag,
)

# Phase 2: Warmup (Baseline Acquisition)
warmup_phase = BashOperator(
    task_id='warmup_phase',
    bash_command='sleep 15', 
    dag=dag,
)

# Phase 3: Start TVS Controller
start_controller = BashOperator(
    task_id='start_controller',
    bash_command='cd /home/radkriss/Documents/Work/DDoS_Works/TVS && docker compose up -d controller',
    dag=dag,
)

# Phase 4: Launch Load Generators
launch_generators = BashOperator(
    task_id='launch_generators',
    bash_command='cd /home/radkriss/Documents/Work/DDoS_Works/TVS && python3 main.py --mode auto & sleep 5 && python3 load_generators/wrk_adapter.py --target http://localhost:80',
    dag=dag,
)

# Phase 5: Teardown and Reporting
teardown = BashOperator(
    task_id='teardown',
    bash_command='echo "TVS execution cycle complete. Please review Grafana panels for performance metrics."',
    dag=dag,
)

# Dependency Chain
init_telemetry >> warmup_phase >> start_controller >> launch_generators >> teardown
