"""Bounded lexical proposal stage for the existing METH-003 Crosswalk contract.
Never measures capabilities, occupation prevalence, productive time, or substitution.
"""
from dataclasses import dataclass
import re

@dataclass(frozen=True)
class Rule:
    id: str
    signal: str
    direct: str
    contexts: tuple[str, ...]
    benchmark: str | None
    missing: tuple[str, ...]
    onet: tuple[str, str] | None = None

RULES = (
    Rule('shirt-fold', r'\bfold\w*\b.*\b(?:t[- ]?shirts?|shirts?)\b',
         r'^(?:fold|folding)\b.*\b(?:t[- ]?shirts?|shirts?)\b',
         ('Commercial laundry floor', 'Garment & shoe workshop'),
         'arxiv:2602.16710v1:sec3.4:fold-shirt',
         ('initial garment configuration', 'fold acceptance and quality', 'workspace and embodiment', 'cycle time and failure recovery'),
         ('51-6011.00', 'Sort and count articles removed from dryers, and fold, wrap, or hang them.')),
    Rule('bottle-cap-unscrew', r'\b(?:unscrew\w*|loosen\w*|twist\w*|tighten\w*)\b.*\b(?:bottle cap|cap of (?:the |a )?bottle)\b',
         r'^(?:unscrew|unscrewing)\b.*\b(?:bottle cap|cap of (?:the |a )?bottle)\b',
         (), 'arxiv:2602.16710v1:sec3.4:water-bottle',
         ('cap and thread geometry', 'torque and grip', 'object immobilization', 'full removal and acceptance')),
    Rule('plumbing-rotation', r'\b(?:unscrew\w*|loosen\w*|tighten\w*)\b.*\b(?:fitting|nut|pipe|valve)s?\b',
         r'^(?:unscrew|unscrewing|loosen|loosening|tighten|tightening)\b.*\b(?:fitting|nut|pipe|valve)s?\b',
         ('Sink, shower & toilet fixes', 'Building systems trades'), None,
         ('joint type and access', 'torque and force', 'isolation and leak test', 'site safety and acceptance'),
         ('47-2152.00', 'Install pipe assemblies, fittings, valves, appliances such as dishwashers or water heaters, or fixtures such as sinks or toilets, using hand or power tools.')),
    Rule('hammer-nail', r'\b(?:hammer\w*|strike\w*|tap\w*)\b.*\bnails?\b',
         r'^(?:hammer|hammering|strike|striking|tap|tapping)\b.*\bnails?\b',
         ('Building site & renovation crew', 'Carpentry, upholstery & furniture making'),
         'arxiv:2606.12604v1:table3:hammer',
         ('tool and nail geometry', 'impact energy and substrate', 'holding and alignment', 'depth and damage acceptance')),
)
# Coarse compound, partial, conditional, preparation and negation screen; never a semantic validator.
AMBIGUOUS = re.compile(r'\b(?:and|then|while|before|after|finish\w*|start\w*|prepare\w*|try\w*|attempt\w*|not|never|without|first side|one side|half|partially|out)\b', re.I)


def screen(rule: Rule, text: str, context: str) -> str:
    """Returns a review disposition, not a probability or confirmed action."""
    if not isinstance(text, str) or not text.strip() or not isinstance(context, str) or not context.strip():
        raise ValueError('MISSING_ANNOTATION_CONTEXT')
    s = ' '.join(text.lower().split())
    if not re.search(rule.signal, s):
        return 'NO_LEXICAL_SIGNAL'
    if not re.search(rule.direct, s) or AMBIGUOUS.search(s):
        return 'RELATED_UNRESOLVED'
    if rule.contexts and context not in rule.contexts:
        return 'CONTEXT_UNRESOLVED'
    if rule.benchmark is None:
        return 'NO_MATCHED_BENCHMARK'
    return 'ACTION_CANDIDATE'


def resolve_onet_task(graph, rule: Rule):
    """Resolve existing native graph identity; fail closed if exact row is not unique."""
    if rule.onet is None:
        return None
    code, label = rule.onet
    if graph is None:
        return None
    try:
        profile = graph.profile(code)
    except (ValueError, KeyError):
        return None
    if profile.get('version') != '31.0' or profile.get('geography') != 'US':
        return None
    matches = [t['task'] for t in profile['tasks'] if t['task']['label'].strip() == label]
    if len(matches) != 1:
        return None
    target = matches[0]
    if not re.fullmatch(r'onet:31\.0:task:' + re.escape(code) + r':\d+', target.get('id', '')):
        return None
    return target


def propose_crosswalk(source_ref, target_ref, evidence):
    """Reuse existing Crosswalk. Never emit EXACT, SOURCE_DOCUMENTED or reviewed links."""
    from .work_actions import Crosswalk, Evidence
    if not isinstance(evidence, Evidence) or evidence.kind != 'REFERENCE':
        raise ValueError('REFERENCE_EVIDENCE_REQUIRED')
    return Crosswalk(source_ref, target_ref, 'RELATED', evidence, status='PROPOSED')


def review_scope(rule: Rule, text: str, context: str) -> str:
    """Second triage: object specificity, not transfer or semantic validation."""
    state = screen(rule, text, context)
    if state not in {'ACTION_CANDIDATE', 'NO_MATCHED_BENCHMARK'}:
        return state
    s = ' '.join(text.lower().split())
    if rule.id == 'plumbing-rotation':
        if re.search(r'\b(?:axle|wheel|tyre|tire|compressor|fan shaft|tie rod|engine|battery|motor|brake|bearing)\b', s):
            return 'RIVAL_OBJECT_CONTEXT'
        if re.search(r'\b(?:sink|shower|toilet|faucet|plumbing|drain|water pipe|water supply|supply line|p[- ]?trap|tap|waste pipe)\b', s):
            return 'PLUMBING_CUE_NO_MATCHED_BENCHMARK'
        return 'OBJECT_CONTEXT_UNRESOLVED'
    object_patterns = {
        'shirt-fold': r'\bt[- ]?shirts?\b',
        'bottle-cap-unscrew': r'\bwater bottle\b',
        'hammer-nail': r'\b(?:into|through)\b',
    }
    if re.search(object_patterns[rule.id], s):
        return 'SPECIFIC_OBJECT_OR_GOAL_SIGNAL'
    return 'OBJECT_OR_GOAL_UNRESOLVED'


def propose_onet_crosswalk(graph, rule: Rule, text: str, context: str, source_ref, evidence):
    """No native ID resolution or no specific contextual signal means abstain."""
    if review_scope(rule, text, context) not in {'SPECIFIC_OBJECT_OR_GOAL_SIGNAL', 'PLUMBING_CUE_NO_MATCHED_BENCHMARK'}:
        return None
    target = resolve_onet_task(graph, rule)
    if target is None:
        return None
    return propose_crosswalk(source_ref, target['id'], evidence)


def review_disposition(rule: Rule, text: str, context: str) -> dict:
    """Expose missing measurements and block transfer regardless of lexical specificity."""
    state = review_scope(rule, text, context)
    return {
        'rule': rule.id,
        'disposition': state,
        'candidate_benchmark': rule.benchmark if state == 'SPECIFIC_OBJECT_OR_GOAL_SIGNAL' else None,
        'unresolved_dimensions': list(rule.missing),
        'field_transfer': None,
        'automation_score': None,
        'economic_calibration': None,
        'requires_independent_review': True,
    }
