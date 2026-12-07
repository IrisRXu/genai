"""Bounded task-local plan state for A3; validates provenance, not correctness."""
from dataclasses import asdict, replace
import json
import re

from core.schemas import PlanState, PlanStep, parse_action

PLANNER_VERSION = 'planner-v3'
MAX_STEPS = 8
MAX_CHARACTERS = 4000

PLANNER_INSTRUCTIONS = """
A3 planning extension: each action MUST also contain a `plan` field. This extends
and overrides the two-field action format above; do not add other fields.
plan = {"steps":[{"id":"s1","task":"concise requirement or calculation",
"depends_on":[],"status":"pending","evidence":[],
"acceptance":"Observable condition that establishes this step is complete",
"evidence_quote":"","kind":"deliverable"}],"revision_reason":""}.
Create an end-to-end task decomposition alongside your first execute action,
covering input interpretation, computation and the final requested deliverable.
A plan only to load/inspect data is incomplete. Exactly one step must have kind
"deliverable" and describe computing and formatting the actual requested answer;
other steps use kind "analysis". Steps may be combined when one script suffices.
Every step requires a specific acceptance condition. For done steps supply a
short exact evidence_quote from stdout/stderr of a cited successful execution.
The quote must substantiate that step's acceptance condition: merely loading data
or printing summary statistics does not prove a later computation was completed.
For pending/blocked steps keep evidence_quote empty. A failed execution can never
be completion evidence. While proposing a repair, leave affected steps pending
or blocked; only mark them done on a later call after observing successful output.
If a filter unexpectedly returns no rows/rules, investigate counts after each
predicate and representative rejected rows before concluding the result is empty.
Translate the manual's range, null and empty-list semantics into predicates;
do not assume literal string equality implements a business condition.
Do not use labels or hardcoded reference answers in planning or checks. First
plan steps must be pending with empty evidence. Use at most eight steps and 4000
characters for the plan. No separate planning call or private reasoning is needed.
Return the full updated plan with each action. Preserve stable IDs and retain all
existing requirements. Dependencies must refer to other steps and form no cycles.
After observing results, mark steps done only with evidence: a list of successful
execution observation IDs supplied by the controller. Do not cite the current or
future execution. One execution can satisfy multiple steps. A done step requires
all dependencies done. Use pending or blocked when work is unfinished.
If revising task wording/dependencies or reopening a step, give a short factual
revision_reason; changed tasks must be pending/blocked before being revalidated.
Do not silently remove requirements to finish. Each execution is still a fresh
process: plan state stores progress, not live variables or Python artifacts.
Before final, update every required step to done with successful evidence. The
ordinary benchmark answer checks still apply. A plan or evidence reference does
not prove that a calculation is correct; inspect the actual observations.
"""

STEP_SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'properties': {
        'id': {'type': 'string'}, 'task': {'type': 'string'},
        'depends_on': {'type': 'array', 'items': {'type': 'string'}},
        'status': {'type': 'string', 'enum': ['pending', 'done', 'blocked']},
        'evidence': {'type': 'array', 'items': {'type': 'integer'}},
        'acceptance': {'type': 'string'}, 'evidence_quote': {'type': 'string'},
        'kind': {'type': 'string', 'enum': ['analysis', 'deliverable']},
    }, 'required': ['id', 'task', 'depends_on', 'status', 'evidence', 'acceptance', 'evidence_quote', 'kind'],
}
PLAN_SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'properties': {'steps': {'type': 'array', 'minItems': 1, 'maxItems': MAX_STEPS, 'items': STEP_SCHEMA},
                   'revision_reason': {'type': 'string'}},
    'required': ['steps', 'revision_reason'],
}


class PlanEvidenceError(ValueError):
    """A plan update made an unsupported completion claim."""


class Planner:
    def __init__(self):
        self.state: PlanState | None = None

    def snapshot(self):
        return asdict(self.state) if self.state else None

    @property
    def complete(self):
        return self.state is not None and all(s.status == 'done' for s in self.state.steps)

    def schema(self, base):
        # base is freshly built per call.
        for variant in base.get('anyOf', [base]):
            variant['properties']['plan'] = PLAN_SCHEMA
            variant['required'].append('plan')
        return base

    def parse(self, text, successful_executions: dict[int, dict], *, allow_empty_answer=False, allow_repair=False):
        value = json.loads(text)
        if not isinstance(value, dict) or 'plan' not in value:
            raise ValueError('A3 requires a plan with every action')
        raw = value.pop('plan')
        action = parse_action(json.dumps(value), allow_empty_answer=allow_empty_answer)
        # Validate transactionally: invalid snapshots must not mutate prior state.
        try:
            state = self.validate(raw, successful_executions)
        except PlanEvidenceError as exc:
            if not allow_repair or action.action != 'execute' or self.state is None:
                raise
            # Keep the validated plan structure and reopen its steps for repair.
            steps = [replace(step, status='pending', evidence=[], evidence_quote='')
                     for step in self.state.steps]
            state = PlanState(steps, 'Reopened steps while repairing the failed execution.')
            return action, state, str(exc)
        return (action, state, None) if allow_repair else (action, state)

    def validate(self, raw, successful):
        if not isinstance(raw, dict) or set(raw) != {'steps', 'revision_reason'}:
            raise ValueError('Plan requires exactly steps and revision_reason')
        if len(json.dumps(raw, ensure_ascii=False)) > MAX_CHARACTERS:
            raise ValueError('Plan exceeds 4000 characters')
        if not isinstance(raw['revision_reason'], str):
            raise ValueError('revision_reason must be a string')
        rows = raw['steps']
        if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_STEPS:
            raise ValueError('Plan must have 1–8 steps')
        steps = []
        for row in rows:
            if not isinstance(row, dict) or set(row) != set(STEP_SCHEMA['required']):
                raise ValueError('Invalid plan step fields')
            if not isinstance(row['id'], str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,31}', row['id']):
                raise ValueError('Invalid step ID')
            if not isinstance(row['task'], str) or not row['task'].strip():
                raise ValueError('Step task must be nonempty')
            if row['status'] not in ('pending', 'done', 'blocked'):
                raise ValueError('Invalid step status')
            if row['kind'] not in ('analysis', 'deliverable'):
                raise ValueError('Step kind must be analysis or deliverable')
            if not isinstance(row['acceptance'], str) or not row['acceptance'].strip():
                raise ValueError('Every step requires an observable acceptance condition')
            if not isinstance(row['evidence_quote'], str) or len(row['evidence_quote']) > 500:
                raise ValueError('evidence_quote must be a string of at most 500 characters')
            deps, refs = row['depends_on'], row['evidence']
            if not isinstance(deps, list) or any(not isinstance(d, str) for d in deps) or len(deps) != len(set(deps)):
                raise ValueError('Dependencies must be unique step IDs')
            if not isinstance(refs, list) or any(type(r) is not int or r not in successful for r in refs):
                raise PlanEvidenceError('Evidence must reference preceding successful executions')
            if len(refs) != len(set(refs)) or (row['status'] == 'done' and not refs):
                raise PlanEvidenceError('Done steps need nonempty unique execution evidence')
            quote = row['evidence_quote'].strip()
            if row['status'] == 'done':
                if not quote or not any(quote in successful[r].get(stream, '')
                                        for r in refs for stream in ('stdout', 'stderr')):
                    raise PlanEvidenceError('Done step needs an exact evidence quote from a cited successful execution')
            elif quote:
                raise ValueError('Pending/blocked steps must not claim completion evidence quotes')
            if self.state is None and (row['status'] != 'pending' or refs):
                raise ValueError('Initial plan must be pending with no evidence')
            steps.append(PlanStep(**row))
        if sum(s.kind == 'deliverable' for s in steps) != 1:
            raise ValueError('Plan must include exactly one final deliverable step')
        by_id = {s.id: s for s in steps}
        if len(by_id) != len(steps):
            raise ValueError('Step IDs must be unique')
        visiting, visited = set(), set()
        def visit(key):
            if key not in by_id:
                raise ValueError('Dependency references an unknown step')
            if key in visiting:
                raise ValueError('Plan dependencies contain a cycle')
            if key in visited:
                return
            visiting.add(key)
            for dep in by_id[key].depends_on:
                visit(dep)
                if by_id[key].status == 'done' and by_id[dep].status != 'done':
                    raise PlanEvidenceError('Completed step has unfinished dependencies')
            visiting.remove(key)
            visited.add(key)
        for key in by_id:
            visit(key)
        if self.state:
            old = {s.id: s for s in self.state.steps}
            if not old.keys() <= by_id.keys():
                raise ValueError('Existing plan steps cannot be removed')
            revision = old.keys() != by_id.keys()
            for key, previous in old.items():
                current = by_id[key]
                changed = (current.task, current.depends_on, current.acceptance, current.kind) != (previous.task, previous.depends_on, previous.acceptance, previous.kind)
                if changed and current.status == 'done':
                    raise ValueError('Revised tasks must be reopened before marking done')
                revision |= changed or (previous.status == 'done' and current.status != 'done')
            if revision and not raw['revision_reason'].strip():
                raise ValueError('Plan revisions require a reason')
        return PlanState(steps, raw['revision_reason'])
