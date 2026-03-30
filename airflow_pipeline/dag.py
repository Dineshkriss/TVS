"""
Airflow DAG to orchestrate the DDoS experiment pipeline.

Pipeline Steps:
1. Deploy   -> Start Prometheus, WAF, Target
2. Baseline -> Measure normal system performance
3. TVS      -> Start the Threshold & Valve Service
4. Attack   -> Trigger the load generators (adapters)
5. Collect  -> Export results and shutdown
"""

import datetime
from airflow import DAG
from airflow.operators.bash import BashOperator

default_args = {
    'owner': 'ddos_team',
    'depends_on_past': False,
    'start_date': datetime.datetime(2023, 1, 1),
    'retries': 1,
}

dag = DAG(
    'ddos_experiment_pipeline',
    default_args=default_args,
    description='Orchestrates the controlled flood experiment for Task 2',
    schedule_interval=None,
    catchup=False,
    max_active_runs=1,
)

# 1. Deploy infrastructure (Prometheus, Target)
deploy = BashOperator(
    task_id='deploy_infrastructure',
    bash_command='cd /home/arjun/DDOS-pipeline/task2 && docker compose up -d target node-exporter prometheus',
    dag=dag,
)

# 2. Baseline measurement (Wait for system to stabilize and collect baseline)
baseline = BashOperator(
    task_id='baseline_measurement',
    bash_command='sleep 15', # Give Prometheus time to gather initial idle metrics
    dag=dag,
)

# 3. Start Threshold & Valve Service
start_tvs = BashOperator(
    task_id='start_tvs_service',
    bash_command='cd /home/arjun/DDOS-pipeline/task2 && docker compose up -d controller',
    dag=dag,
)

# 4. Attack phase (Trigger tool adapters which obey TVS)
attack = BashOperator(
    task_id='trigger_attack_tools',
    bash_command='cd /home/arjun/DDOS-pipeline/task2 && python3 tool_adapters/ab_adapter.py --rounds 20',
    dag=dag,
)

# 5. Collect Phase
collect = BashOperator(
    task_id='collect_results',
    bash_command='echo "Experiment Finished. Collect logs from TVS and Prometheus."',
    dag=dag,
)

# Pipeline Definition
deploy >> baseline >> start_tvs >> attack >> collect
