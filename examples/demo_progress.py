"""Read checkpoint counts and throughput for the current three prioritized runs."""
from datetime import datetime
from examples.demo_results import RUNS, read
from collections import Counter


def main():
    for folder in sorted(RUNS.glob('expand-*')):
        statuses = Counter()
        remaining = []
        for shard in sorted(folder.glob('shard-*')):
            fp = shard/'run_manifest.json'
            if not fp.exists():
                continue
            m = read(fp)
            files = list(shard.glob('*-q*.json'))
            elapsed = max(0,datetime.now().timestamp()-fp.stat().st_mtime)
            for p in files:
                try:
                    statuses[read(p)['result']['status']]+=1
                except ValueError:
                    pass  # A checkpoint may still be writing.
            if files:
                remaining.append(elapsed*(len(m['task_ids'])-len(files))/len(files)/60)
        minutes = f'{max(remaining):.0f}' if remaining else 'pending'
        print(folder.name, f'{sum(statuses.values())}/420 new attempts', dict(statuses),
              f'projected minutes remaining {minutes}')


if __name__ == '__main__':
    main()
