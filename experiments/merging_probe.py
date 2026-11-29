"""Model merging on the dialogue probe: do its classes fall on the marked values?

The method is hpcrd/merging.py (Stolcke and Omohundro 1994), no KATO. Each sentence starts as its
own rule; the two steps (merge two units into one class, chunk a run of units into one) are taken
for as long as the description length of the grammar and the probability of the data, together,
say the grammar got better.

Two ways of running it, both the thesis's:
    all at once    every sentence is taken in, then the search runs (thesis 4.5.1). Comparable with
                   ADIOS, which also has every sentence before it answers.
    as it arrives  one sentence at a time (thesis 3.3.5, 4.3.6): a sentence the grammar already
                   derives only adds to the counts along its best derivation; any other becomes a
                   new rule; then the search runs until no step gains. Comparable with Spell's
                   loop, which reads a sentence at a time.

What is counted. After the search every sentence is parsed with the grammar (its best derivation).
A class place is a unit, below the sentence, that has more than one way of being filled; that is
this method's variable. A marked value is found when it is exactly one class place. "Units of
either kind" adds the chunks. The measure is the probe's (experiments/entropy_probe.span_score).

The weight (thesis 3.4.4) multiplies the description length. 1.0 is the method as published for
the formal languages; the thesis's own case studies go down to about 0.016. The weight is picked
on the first half of the sentences and the second half is reported beside the whole.

    .venv/bin/python -I experiments/merging_probe.py --data ../sgd-data --save out.json
    .venv/bin/python -I experiments/merging_probe.py --data ../sgd-data --arriving 1.0 0.125 --save out.json

Settings that are this work's: units that stand for one word may be merged (the formal languages
kept them apart; classes of words are the point here), a chunk is at most six units long, and at
this size not every pair of units is tried at every step (hpcrd/merging.py, `wide`).
Results hold numbers only.
"""
import argparse
import json
import pathlib
import sys
import time
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from experiments.entropy_probe import part, span_score      # noqa: E402
from experiments.sgd_probe import sentences                  # noqa: E402
from hpcrd.chart import Chart, nodes, used                   # noqa: E402
from hpcrd.merging import START, Grammar                     # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
WEIGHTS = (1.0, 0.5, 0.25, 0.125, 0.0625, 0.03125, 0.015625)
SETTINGS = dict(lexical_merging=True, longest_chunk=6, wide=True)


def spans_of(grammar, chart, tokens):
    """The class places and the units of one sentence, as spans of words; None if the grammar does not derive it."""
    parsed = chart.parse(tokens)
    if parsed is None:
        return None
    places, units = set(), set()
    for name, i, j in nodes(parsed[1])[1:]:
        if grammar.expansions(name) > 1:
            places.add((i, j))
            units.add((i, j))
        elif name in grammar.rules:
            units.add((i, j))
    return sorted(places), sorted(units)


def parse_all(grammar, data):
    chart, out = Chart(grammar), []
    for tokens, _slots in data:
        found = spans_of(grammar, chart, tokens)
        if found is None:
            raise ValueError("the grammar does not derive one of its own sentences")
        out.append(found)
    return out


def measure(data, spans, start=0, end=None):
    """The probe's measure over sentences start..end, for class places and for units of either kind."""
    end = len(data) if end is None else end
    some, here = data[start:end], spans[start:end]
    return {'sentences': len(some),
            'sentences with a class place': part(sum(1 for places, _units in here if places), len(some)),
            'class places': span_score(some, [places for places, _units in here]),
            'units of either kind': span_score(some, [units for _places, units in here])}


def by_kind(data, spans):
    of_kind, place, either = Counter(), Counter(), Counter()
    for (_tokens, slots), (places, units) in zip(data, spans):
        for kind, first, after in slots:
            of_kind[kind] += 1
            place[kind] += (first, after) in places
            either[kind] += (first, after) in units
    return {kind: {'values': of_kind[kind], 'exactly one class place': part(place[kind], of_kind[kind]),
                   'exactly one unit': part(either[kind], of_kind[kind])} for kind in sorted(of_kind)}


def shape(grammar):
    """What the grammar holds, as numbers."""
    names = [name for name in grammar.names() if name != START]
    classes = [name for name in names if grammar.expansions(name) > 1]
    in_class = sum(len(grammar.words.get(name, ())) for name in classes)
    merges = sum(1 for step in grammar.steps if step[0] == 'merge')
    rules = grammar.rules.get(START, {})
    return {'units': len(names), 'classes': len(classes),
            'largest class': max((grammar.expansions(name) for name in classes), default=0),
            'words in a class': in_class, 'words': len(grammar.terminals),
            'chunks': sum(1 for name in names if name in grammar.rules and grammar.expansions(name) == 1),
            'rules for sentences': len(rules),
            'rules that more than one sentence uses': sum(1 for count in rules.values() if count > 1),
            'the start symbol inside a rule': START in grammar.uses,
            'steps': len(grammar.steps), 'merges': merges, 'chunk steps': len(grammar.steps) - merges,
            'merges of two units that nothing brought together': grammar.blind,
            'description length, bits': round(grammar.description_length()),
            'log probability of the counts, bits': round(grammar.log_evidence())}


def all_at_once(data, weight, lookahead=2, **settings):
    grammar = Grammar(weight=weight, **{**SETTINGS, **settings})
    for tokens, _slots in data:
        grammar.incorporate(tokens)
    before = {'units': grammar.size() - 1, 'rules for sentences': len(grammar.rules[START]),
              'description length, bits': round(grammar.description_length()),
              'log probability of the counts, bits': round(grammar.log_evidence())}
    began = time.time()
    grammar.climb(lookahead=lookahead)
    seconds = time.time() - began
    spans = parse_all(grammar, data)
    half = len(data) // 2
    return grammar, spans, {'weight': weight, 'seconds': round(seconds, 1), 'before': before, 'grammar': shape(grammar),
                            'all sentences': measure(data, spans), 'first half': measure(data, spans, 0, half),
                            'second half': measure(data, spans, half), 'by kind': by_kind(data, spans)}


def as_it_arrives(data, weight, wait=20, **settings):
    """One sentence at a time. Returns the grammar, each sentence's spans when it arrived, and the numbers."""
    grammar = Grammar(weight=weight, **{**SETTINGS, **settings})
    arrived, derived, began = [], 0, time.time()
    for k, (tokens, _slots) in enumerate(data):
        parsed = Chart(grammar).parse(tokens) if grammar.size() else None
        if parsed is None:
            grammar.incorporate(tokens)
        else:
            derived += 1
            for (lhs, rhs), n in sorted(used(parsed[1], tokens).items(), key=repr):
                if isinstance(rhs, tuple):
                    grammar._add(lhs, rhs, n)
                else:
                    grammar._add_word(lhs, rhs.strip('"'), n)
        if k + 1 >= wait:
            grammar.climb(lookahead=1)
        arrived.append(spans_of(grammar, Chart(grammar), tokens))
    seconds = time.time() - began
    final = parse_all(grammar, data)
    half = len(data) // 2
    return grammar, arrived, {
        'weight': weight, 'seconds': round(seconds, 1), 'grammar': shape(grammar),
        'sentences the grammar derived before they were taken in': part(derived, len(data)),
        'as the sentence arrived': {'all sentences': measure(data, arrived), 'first half': measure(data, arrived, 0, half),
                                    'second half': measure(data, arrived, half)},
        'at the end': {'all sentences': measure(data, final), 'first half': measure(data, final, 0, half),
                       'second half': measure(data, final, half), 'by kind': by_kind(data, final)}}


def on_kato(data, weight=1.0, lookahead=2):
    """The same search with the grammar in a KATO node, beside the search without KATO: are the steps the same?"""
    from hpcrd.merging_on_kato import KatoGrammar            # needs a KATO checkout; the rest of this script does not

    plain = Grammar(weight=weight, **SETTINGS)
    kato = KatoGrammar('grammar', weight=weight, **SETTINGS)
    began = time.time()
    for tokens, _slots in data:
        plain.incorporate(tokens)
    plain.climb(lookahead=lookahead)
    between = time.time()
    for tokens, _slots in data:
        kato.incorporate(tokens)
    taken_in = (kato.learned, kato.asked)
    kato.climb(lookahead=lookahead)
    seconds = time.time() - between
    first = next((i for i, (a, b) in enumerate(zip(plain.steps, kato.steps)) if a != b), None)
    return {'sentences': len(data), 'weight': weight,
            'steps without KATO': len(plain.steps), 'steps with the grammar in KATO': len(kato.steps),
            'the same steps in the same order': plain.steps == kato.steps, 'first step that differs': first,
            'the same productions and counts': plain.rules == kato.rules and plain.words == kato.words,
            'the grammar read back from KATO is the grammar': kato.read_back() == kato.as_symbols(),
            'pairs KATO reports at the end equal the index kept without KATO': dict(kato.near) == dict(plain.near),
            'productions at the end': len(kato.stored), 'patterns learned while taking the sentences in': taken_in[0],
            'patterns learned in all': kato.learned, 'patterns retired': kato.retirements,
            'retired patterns brought back': kato.revived, 'predictions asked for': kato.asked,
            'seconds without KATO': round(between - began, 1), 'seconds with the grammar in KATO': round(seconds, 1)}


def line(result):
    places, either = result['class places'], result['units of either kind']
    return (f"exactly one class place {places['values that are exactly one variable']:4d} ({100 * places['share']:4.1f}%) | "
            f"{places['variables marked']:5d} places, {100 * (places['variables that are exactly a value'] or 0):4.1f}% a value | "
            f"exactly one unit {either['values that are exactly one variable']:4d} ({100 * either['share']:4.1f}%)")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--data', required=True)
    parser.add_argument('--limit', type=int, default=0, help='only the first N sentences')
    parser.add_argument('--weights', type=float, nargs='*', default=list(WEIGHTS))
    parser.add_argument('--arriving', type=float, nargs='*', default=[], help='weights to run one sentence at a time as well')
    parser.add_argument('--shared', type=float, nargs='*', default=[],
                        help='weights to run with merges only of units that something in the grammar brings together (not the published search)')
    parser.add_argument('--kato', type=int, default=0,
                        help='run the first N sentences with the grammar in a KATO node too and compare the steps (KATO_REPO must be set; with KATO_API, a running service)')
    parser.add_argument('--save')
    args = parser.parse_args()
    data_dir = pathlib.Path(args.data).resolve()
    if HERE.parent in data_dir.parents or data_dir == HERE.parent:
        raise SystemExit("keep the data outside the repository")
    data, _aside = sentences(data_dir)
    if args.limit:
        data = data[:args.limit]
    saved = {'sentences': len(data), 'values': sum(len(slots) for _tokens, slots in data),
             'second half starts at sentence': len(data) // 2, 'all at once': {}, 'as it arrives': {}}
    print(json.dumps({k: saved[k] for k in ('sentences', 'values')}))

    def keep():
        if args.save:
            pathlib.Path(args.save).write_text(json.dumps(saved, indent=1, sort_keys=True) + '\n')

    if args.kato:
        import os
        where = 'through a KATO service' if os.environ.get('KATO_API') else 'in-process'
        result = saved[f'the grammar in a KATO node, {where}'] = on_kato(data[:args.kato])
        print(f"\nthe first {args.kato} sentences with the grammar in a KATO node, {where}")
        for name, value in result.items():
            print(f"  {name:66s} {value}")
        keep()

    print('\nall at once')
    for weight in args.weights:
        _grammar, _spans, result = all_at_once(data, weight)
        saved['all at once'][str(weight)] = result
        g = result['grammar']
        print(f"  weight {weight:<8} {g['merges']:5d} merges ({g['merges of two units that nothing brought together']:5d} that nothing brought together), "
              f"{g['chunk steps']:4d} chunk steps | {g['classes']:4d} classes, largest {g['largest class']:4d} | {g['rules for sentences']:4d} rules | "
              f"{line(result['all sentences'])} | second half {100 * result['second half']['class places']['share']:4.1f}% | {result['seconds']:.0f} s", flush=True)
        keep()
    if saved['all at once']:
        picked = max(sorted(saved['all at once'], key=float, reverse=True),
                     key=lambda w: saved['all at once'][w]['first half']['class places']['share'])
        saved['weight picked on the first half'] = picked
        print(f"  picked on the first half: weight {picked}")
        print('  by kind, weight 1.0 and the weight picked:')
        for w in dict.fromkeys(['1.0', picked]):
            if w in saved['all at once']:
                print(f"    {w}: " + ', '.join(f"{kind} {100 * row['exactly one class place']:.1f}%" for kind, row in saved['all at once'][w]['by kind'].items()))
        keep()

    if args.shared:
        print('\nall at once, merging only units that share a place (not the published search)')
        saved['all at once, merging only units that share a place'] = {}
    for weight in args.shared:
        _grammar, _spans, result = all_at_once(data, weight, blind_merges=False)
        saved['all at once, merging only units that share a place'][str(weight)] = result
        g = result['grammar']
        print(f"  weight {weight:<8} {g['merges']:5d} merges, {g['chunk steps']:4d} chunk steps | {g['classes']:4d} classes, largest {g['largest class']:4d} | "
              f"{g['rules for sentences']:4d} rules | {line(result['all sentences'])} | second half "
              f"{100 * result['second half']['class places']['share']:4.1f}% | {result['seconds']:.0f} s", flush=True)
        keep()

    for weight in args.arriving:
        print(f'\nas it arrives, weight {weight}')
        _grammar, _arrived, result = as_it_arrives(data, weight)
        saved['as it arrives'][str(weight)] = result
        g = result['grammar']
        print(f"  {g['merges']} merges ({g['merges of two units that nothing brought together']} that nothing brought together), {g['chunk steps']} chunk steps | "
              f"{g['classes']} classes | {100 * result['sentences the grammar derived before they were taken in']:.1f}% of sentences derived before they were taken in | {result['seconds']:.0f} s")
        print(f"  as the sentence arrived: {line(result['as the sentence arrived']['all sentences'])} | second half {100 * result['as the sentence arrived']['second half']['class places']['share']:4.1f}%")
        print(f"  at the end:              {line(result['at the end']['all sentences'])} | second half {100 * result['at the end']['second half']['class places']['share']:4.1f}%", flush=True)
        keep()


if __name__ == '__main__':
    main()
