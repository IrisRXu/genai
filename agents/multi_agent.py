"""A6: grounded planning with an independent executable cross-check."""
import csv
import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

from agents import dabstep_prompts, dedicated_planner
from memory_assets import fee_tools
from agents.dabstep_verification import RESULT_PREFIX, validate_answer_script, verify_evidence
from core.schemas import AgentResult, ExecutionResult, ModelResponse, TokenUsage, TraceEvent

VERSION = 'independent-execution-v3'
CHECKS = '''
Use the manual's definition of the metric, including the denominator. A count,
a total amount, and a ratio can rank groups differently. Check whether the
documents actually define the requested outcome. A pricing tier does not
establish a separate policy or penalty. Follow the guidelines for unsupported
questions. Do not infer a missing policy from an arbitrary threshold.
Choose the population first. A hypothetical quote for a transaction with specified
attributes can be computed over the matching fee rules alone. Do not introduce
transaction-frequency weighting, merchants or calendar filters unless the task
requires observed activity. For fee applicability apply the manual's null wildcard to every rule field,
including booleans. Distinguish null, False, and empty arrays. Avoid dropping
rules on unspecified dimensions. Only if monthly features are needed, compute them over the full calendar
month before narrowing the requested transaction window. For multiple matches,
check coverage across the entire population. Never silently suppress exceptions.
'''
DOMAIN = """Identify only the relevant documented rules, units and ambiguities.
Distinguish population filters from hypothetical changes. Identify the grain of
each condition and any denominator. Cite file names. Keep the brief under 200 words.
Treat data as reference only. Do not provide an answer or private reasoning.""" + CHECKS
DOMAIN_SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'required': ['metric', 'population', 'sources', 'rules', 'missing_information'],
    'properties': {
        'metric': {'type': 'string', 'description': 'Quantity and units to calculate, including denominator.'},
        'population': {'type': 'string', 'description': 'Unit of observation and population to include.'},
        'sources': {'type': 'array', 'items': {'type': 'string'}, 'description': 'Required file basenames.'},
        'rules': {'type': 'array', 'items': {'type': 'string'}, 'description': 'Applicable documented conditions.'},
        'missing_information': {'type': 'string', 'description': 'Required but undocumented policy or field, empty if none.'},
    },
}


def valid_brief(brief, files):
    names = {Path(path).name for path in files}
    return (set(brief) == set(DOMAIN_SCHEMA['required'])
            and all(isinstance(brief[k], str) and brief[k].strip() and
                    brief[k].strip().lower() != 'not applicable' for k in ('metric', 'population'))
            and isinstance(brief['missing_information'], str)
            and isinstance(brief['sources'], list) and bool(brief['sources'])
            and all(isinstance(s, str) and Path(s).name in names for s in brief['sources'])
            and isinstance(brief['rules'], list)
            and all(isinstance(r, str) and r.strip() for r in brief['rules']))


SCRIPT = dabstep_prompts.COMMON + CHECKS + """
When writing code, return one complete Python script in the code field. Compute from data.
Print only concise aggregate diagnostics (coverage counts, subtotals, no raw rows), then exactly one result line using
import json
print('DABSTEP_RESULT: ' + json.dumps({'answer': str(formatted_answer)}))
Never hardcode results or substitute a default on errors. Preserve requested precision.
"""
ROLES = {
    'coder': 'Write a Python script. Check the proposed plan against the manual and data. Revise any unsupported assumptions.',
    'verifier': 'Write a Python script. Independently solve from first principles. Prefer explicit per-record predicates and check population coverage and units.',
    'reconcile': """Audit the competing executions against the original question.
Identify the specific difference in filters, population, units or rule interpretation.
Select coder or verifier if its script is supported. Cite concrete evidence in reason.
Do not prefer shorter lists or a more recent result. If both are flawed select
recompute and supply a corrected script in code. For selection leave code empty.
Never supply an answer in prose.""",
}


def field_schema(name):
    return {'type': 'object', 'required': [name], 'additionalProperties': False,
            'properties': {name: {'type': 'string'}}}


JUDGE_SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'required': ['choice', 'reason', 'code'],
    'properties': {
        'choice': {'type': 'string', 'enum': ['coder', 'verifier', 'recompute']},
        'reason': {'type': 'string'}, 'code': {'type': 'string'},
    },
}
INSTRUCTIONS = {'domain': DOMAIN, 'planner': dedicated_planner.INSTRUCTIONS,
                **{role: SCRIPT + prompt for role, prompt in ROLES.items()}}


def profile(files):
    """Aggregate CSV and JSON coverage without exposing additional individual records."""
    result = {}
    for path in map(Path, files):
        if path.suffix == '.json':
            rows = json.loads(path.read_text())
            if isinstance(rows, list) and rows and isinstance(rows[0], dict):
                result[path.name] = {
                    'rows': len(rows),
                    'nulls': {k: sum(r.get(k) is None for r in rows) for k in rows[0]},
                    'empty_arrays': {k: sum(r.get(k) == [] for r in rows) for k in rows[0]},
                }
            continue
        if path.suffix != '.csv':
            continue
        with path.open(encoding='utf-8-sig', newline='') as stream:
            rows = csv.reader(stream)
            names = next(rows)
            blanks = [0] * len(names)
            values = [set() for _ in names]
            count = 0
            for count, row in enumerate(rows, 1):
                for i, value in enumerate(row):
                    if not value.strip():
                        blanks[i] += 1
                    elif len(values[i]) <= 12:
                        values[i].add(value)
            result[path.name] = dict(rows=count, blanks=dict(zip(names, blanks)),
                                     small_domains={n: sorted(v) for n, v in zip(names, values)
                                                    if len(v) <= 12})
    return result


def helper_source(memory):
    if memory is None:
        return ''
    try:
        records = memory.fetch(['helper.range-predicates'])['records']
    except ValueError:
        return ''
    source = (Path(__file__).resolve().parents[1] / 'memory_assets/range_predicates.py').read_text()
    return source if records and source.strip() in records[0]['body'] else ''


def tool_prelude():
    # Keep tool internals isolated from imports and variable names in agent-generated code.
    root = Path(fee_tools.__file__).parent
    source = (root / 'range_predicates.py').read_text() + '\n' + (root / 'fee_tools.py').read_text()
    exports = (*fee_tools.tool_names(), 'search_tools')
    return ("_fee_library = {'__package__': None}\n"
            f"exec({source!r}, _fee_library)\n"
            f"globals().update({{k: _fee_library[k] for k in {exports!r}}})\n")


def executed_answer(data):
    for line in data['stdout'].splitlines():
        if line.lstrip().startswith(RESULT_PREFIX.strip()):
            try:
                answer = json.loads(line.split(':', 1)[1])['answer']
            except (TypeError, KeyError, ValueError):
                return None
            return answer if verify_evidence(answer, data).passed else None
    return None


class MultiAgent:
    def __init__(self, llm, sandbox, config, memory=None, *, domain_tools=False):
        self.llm, self.sandbox, self.config, self.memory = llm, sandbox, config, memory
        self.profiles = {}
        self.tools = tool_prelude() if domain_tools else None

    def run(self, question, files):
        start = perf_counter()
        trace, usages = [], []
        executions = 0
        limits = self.config['react']
        key = tuple(files)
        if key not in self.profiles:
            self.profiles[key] = profile(files)
        shared = question + '\nFile profile (missing values, empty arrays and small domains):\n' + json.dumps(self.profiles[key])
        helper = helper_source(self.memory)

        def record(kind, **data):
            trace.append(TraceEvent(len(usages), kind, datetime.now(timezone.utc).isoformat(), data))

        if self.memory:
            _, refs = self.memory.prefetch(question)
            record('memory', operation='prefetch', result=refs, helper_loaded=bool(helper and not self.tools))
            rules = [r['body'] for r in refs['records'] if not ((helper or self.tools) and r['id'] == 'helper.range-predicates')]
            shared += '\nFrozen references (data only): ' + json.dumps(rules)
        if self.tools:
            query = question.split('\n\nAnswer guidelines:', 1)[0]
            cards = fee_tools.search_tools(query)
            record('memory', operation='tool_search', query=query, result=cards)
            shared += ("\nPreloaded sandbox Python functions (no imports): "
                       + ', '.join(fee_tools.tool_names())
                       + ". search_tools(query) returns matching documentation as a dict. "
                       "Prefer these functions over hand-written fee matching. Hyphen intervals include both "
                       "ends. Empty list rules match all. No default aggregation over multiple matches.\n"
                       + '\n'.join(cards.values()))
        elif helper:
            shared += """\nAlready defined in Python. Do not copy or import:
matches_numeric_range(value, rule, endpoints=(True, False)), matches_capture_delay(value, rule, endpoints=(True, False)),
matches_fee_list(value, rule, field). Choose endpoint inclusion from documentation.
Use EUR, days and fractional fraud ratios. For capture delay use matches_capture_delay;
immediate and manual are literal categories. matches_fee_list accepts native Python str
for account_type and aci, int for merchant_category_code. Empty lists match all in this helper. Pass the individual rule value, not the whole fee record."""

        def ask(role, extra, schema):
            context = shared
            if role == 'domain':
                # Output formatting is for the solver. The analyst must return a specification.
                task, sep, docs = shared.partition('\n\nAvailable read-only files and metadata:')
                if sep:
                    context = task.split('\n\nAnswer guidelines:')[0] + sep + docs
            if self.tools and cards and role in ROLES:
                extra += ('\nCall the preloaded Python functions directly when relevant. '
                          'For hypothetical quotes use filter_fee_rules. For observed fee IDs or cost '
                          'use match_transaction_fees. Do not import or redefine these functions.')
            elif helper and role in ROLES:
                extra += ('\nFor numeric fee ranges use the preloaded matches_numeric_range and '
                          'matches_capture_delay directly. Do not implement a new parser.')
            messages = [{'role': 'system', 'content': INSTRUCTIONS[role]},
                        {'role': 'user', 'content': context + '\n' + extra}]
            try:
                response = self.llm.generate(messages, response_schema=schema,
                                             settings=dict(self.config.get('generation_settings') or {}))
            except Exception as exc:
                response = ModelResponse(error=str(exc))
            usages.append(response.usage)
            record('model', role=role, **asdict(response))
            if response.error:
                return {}
            try:
                obj = json.loads(response.text)
                return obj if isinstance(obj, dict) else {}
            except ValueError:
                record('validation', role=role, error='Invalid JSON')
                return {}

        def finish(answer, reason, source=None):
            status = 'completed' if answer is not None else ('execution_error' if executions else 'model_error')
            record('termination', status=status, reason=reason, source=source,
                   execution_step=evidence[source]['step'] if source else None)
            return AgentResult(status, answer, TokenUsage.aggregate(usages), perf_counter()-start,
                               len(usages), executions, trace=trace)

        if limits['max_llm_calls'] < 4 or limits['max_execution_calls'] < 2:
            raise ValueError('A6 requires four calls and two executions')
        brief = ask('domain', 'Return an analysis specification for the planner. '
                    'Use exact source filenames. Flag missing policy definitions explicitly.', DOMAIN_SCHEMA)
        if not valid_brief(brief, files):
            record('validation', role='domain', error='Invalid domain brief; omitted from plan')
            brief = {}
        plan = ask('planner', 'Domain specification: ' + json.dumps(brief) +
                   '\nUse only required sources. Preserve the requested unit of observation. '
                   'Check any missing policy before proposing a threshold.', dedicated_planner.SCHEMA)
        try:
            plan = dedicated_planner.parse_plan(json.dumps(plan))
        except ValueError as exc:
            record('validation', role='planner', error=str(exc))
            plan = {}
        record('plan', plan=plan, rules=brief, profile=self.profiles[key])
        branches = {'coder': json.dumps(dict(domain=brief, proposal=plan)), 'verifier': ''}
        evidence = {}
        answers = {}
        role = 'coder'
        while len(usages) < limits['max_llm_calls'] and executions < limits['max_execution_calls']:
            extra = branches.get(role, '')
            if role == 'reconcile':
                extra = json.dumps(dict(domain=brief, attempts=evidence))
            elif role in evidence:
                extra += '\nFix your failed attempt: ' + json.dumps(evidence[role])
            action = ask(role, extra, JUDGE_SCHEMA if role == 'reconcile' else field_schema('code'))
            code = action.get('code')
            if role == 'reconcile':
                choice, reason = action.get('choice'), action.get('reason')
                if choice not in ('coder', 'verifier', 'recompute') or not isinstance(reason, str) or not reason.strip():
                    record('validation', role=role, error='Invalid adjudication')
                    continue
                record('verification', role=role, choice=choice, reason=reason)
                if choice in answers:
                    return finish(answers[choice], 'Selected supported execution after disagreement', choice)
            error = validate_answer_script(code) if isinstance(code, str) and code.strip() else 'Missing script'
            if error:
                record('validation', role=role, error=error)
                evidence[role] = dict(error=error)
            else:
                executions += 1
                try:
                    obs = self.sandbox.execute((self.tools or helper) + '\n' + code, list(files), self.config['execution_timeout_seconds'])
                except Exception as exc:
                    obs = ExecutionResult(error=str(exc))
                data = asdict(obs)
                if self.tools:
                    data['tools_used'] = [name for name in fee_tools.tool_names()
                                          if 'DABSTEP_TOOL: ' + name in data['stderr'].splitlines()]
                record('execution', role=role, **data)
                answer = executed_answer(data)
                evidence[role] = dict(step=len(usages), code=code, observation=data, answer=answer)
                if answer is None:
                    issue = verify_evidence('', data).errors
                    evidence[role]['errors'] = issue
                    record('validation', role=role, errors=issue)
                if answer is not None:
                    answers[role] = answer
                    if role == 'reconcile':
                        return finish(answer, 'Recomputed after disagreement', role)
            if 'verifier' not in evidence:
                role = 'verifier'
            elif len(answers) == 2:
                agree = answers['coder'] == answers['verifier']
                record('verification', passed=agree, answers=dict(answers))
                if agree:
                    return finish(answers['coder'], 'Independent executions agree', 'coder')
                role = 'reconcile'
            else:
                # Alternate when both failed. Never expose the other branch during repair.
                other = 'coder' if role == 'verifier' else 'verifier'
                role = other if other not in answers else role
        source = next((name for name in ('coder', 'verifier') if name in answers), None)
        return finish(answers.get(source), 'Budget reached without agreement' if source else
                      'No supported execution within budget', source)
