"""Replay one saved A5 run offline, without invoking the model or loading labels."""
import argparse
from examples.demo_results import RUNS, read


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--task-id', default='1464')
    args = parser.parse_args()
    folder = RUNS/'demo-A5-memory'
    packet = read(folder/'run_manifest.json')['task_packets'][args.task_id]
    print(packet.split('\n\nAnswer guidelines:')[0])
    result = read(folder/f'A5-q{args.task_id}.json')['result']
    for event in result['trace']:
        kind, data = event['kind'], event['data']
        if kind == 'plan':
            print('\nPlanner', data['plan'])
        elif kind == 'memory' and data['operation']=='prefetch':
            print('\nShared memory query', data['query'])
        elif kind == 'execution':
            print('\nCoder execution', data['exit_code'], data['stdout'][:220])
        elif data.get('role')=='verifier':
            print('\nVerifier', data['verdict'], data['reason'], data['check'])
        elif kind=='termination':
            print('\nOutcome', data['status'], data['reason'])
    print('Model calls', result['llm_calls'], '    Executions', result['execution_calls'])


if __name__ == '__main__':
    try:
        main()
    except FileNotFoundError as exc:
        raise SystemExit(
            f'Saved run artifact unavailable: {exc.filename}. '
            'See docs/tutorial.md for the archive requirements and offline summary.'
        ) from None
