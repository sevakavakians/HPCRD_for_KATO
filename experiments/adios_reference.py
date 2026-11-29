"""A published phrase-level method on the dialogue probe: ADIOS, run as `madios`.

ADIOS: Solan, Horn, Ruppin, Edelman (2005), "Unsupervised learning of natural languages",
PNAS 102(33):11629-11634, https://doi.org/10.1073/pnas.0409746102.

The program run here is `madios`, an independent C++ implementation by Shaobo Hou under the
zlib licence: https://github.com/liesenf/madios (a fork of https://github.com/shaobohou/madios),
commit acef9d7a7c853e35feaa6ec16bab32d58ba637ca. Its own description says its output can differ
from the original authors' program. It is not in this repository. To build it:

    git clone https://github.com/liesenf/madios ../third-party/madios
    mkdir ../third-party/madios-build && cd ../third-party/madios-build && S=../madios && \
      g++ -O2 -w -I$S -I$S/utils -I$S/maths -I$S/maths/tnt $S/main.cpp $S/RDSGraph.cpp $S/RDSNode.cpp \
      $S/BasicSymbol.cpp $S/SearchPath.cpp $S/utils/Stringable.cpp $S/SpecialLexicons.cpp \
      $S/SignificantPattern.cpp $S/EquivalenceClass.cpp $S/maths/special.cpp $S/utils/MiscUtils.cpp \
      $S/utils/TimeFuncs.cpp -o ModifiedADIOS

    .venv/bin/python -I experiments/adios_reference.py --data ../sgd-data \
        --program ../third-party/madios-build/ModifiedADIOS --work ../adios-run --save out.json

What is measured. ADIOS reads every sentence, then rewrites each one with the units it found:
a pattern (`P`, a fixed run of units) or an equivalence class (`E`, a place that one of several
units fills). The program prints each sentence as rewritten. This script lays each rewritten
sentence back over its words, which gives every unit a span of words, and asks the probe's
question of those spans: is a marked value exactly one equivalence-class place? Exactly one
unit of either kind? ADIOS has all the sentences before it answers, so its figures stand beside
the "at the end" figures of the methods that read a sentence at a time.

The sentences are written to a work directory outside the repository. Results hold numbers only.
"""
import argparse
import json
import pathlib
import re
import subprocess
import sys
import time
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from experiments.entropy_probe import part, span_score      # noqa: E402
from experiments.sgd_probe import sentences                  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
START, END = '*', '#'                        # madios's marks around a sentence
UNIT = re.compile(r'[EP]\d+')
RULE = re.compile(r'(\d+) ([EPS]\d*) -->(.*)')
# Settings: eta (how far the share of sentences that go on the same way must drop), alpha (the
# significance asked of that drop), the context window in which a class is looked for, and the
# overlap above which an old class is used again.
PAPER = (0.6, 0.01, 5, 0.65)      # the values the paper states: its artificial-grammar test (Fig. 3A); 0.65 "in all our experiments"
README = (0.9, 0.01, 5, 0.65)     # the values madios's description calls usual, first named
# every value either source names: the paper tried windows 3 to 6; madios's description names alpha 0.01 or 0.1
GRID = tuple((eta, alpha, context, 0.65) for eta in (0.6, 0.9) for alpha in (0.01, 0.1) for context in (3, 4, 5, 6))
LIMIT = 64                                   # ways of laying one sentence out that are looked at


def corpus_lines(data):
    """The sentences as madios reads them: one a line, between its two marks."""
    lines = []
    for tokens, _slots in data:
        for token in tokens:
            if token in (START, END) or token.split() != [token] or UNIT.fullmatch(token):
                raise ValueError(f"a token madios or this script would misread: {token!r}")
        if not tokens:
            raise ValueError("an empty sentence")
        lines.append(f" {START} {' '.join(tokens)} {END} ")
    return lines


def read_grammar(text):
    """The grammar madios prints after its line `S _`: classes, patterns, and every sentence as rewritten.

    classes: {name: [member, ...]} in the order printed; patterns: {name: [part, ...]};
    rewritten: [[symbol, ...]] in the order of the sentences.
    """
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if line.strip() == 'S _']
    if not starts:
        raise ValueError("no grammar in the program's output")
    classes, patterns, rewritten = {}, {}, []
    for line in lines[starts[-1] + 1:]:
        if not line.strip():
            continue
        found = RULE.fullmatch(line.rstrip())
        if not found:
            raise ValueError(f"a line of the grammar that is not a rule: {line[:60]!r}")
        _count, left, right = found.groups()
        right = right.split()
        if left == 'S':
            rewritten.append(right)
        elif left[0] == 'E':
            if len(right) != 1:
                raise ValueError(f"a class member of more than one symbol: {left}")
            classes.setdefault(left, []).append(right[0])
        elif left in patterns:
            raise ValueError(f"a pattern given twice: {left}")
        else:
            patterns[left] = right
    return classes, patterns, rewritten


def layouts(symbols, tokens, classes, patterns, limit=LIMIT):
    """The ways `symbols` produce exactly `tokens`, each as a list of units (kind, name, first, after).

    Members and parts are tried in the order the program printed them, so the first layout is fixed.
    At most `limit` are returned.
    """
    def unit(symbol, at, depth):
        if depth > 64:
            return
        if symbol in patterns:
            for end, units in run(patterns[symbol], at, depth + 1):
                yield end, [('P', symbol, at, end)] + units
        elif symbol in classes:
            for member in classes[symbol]:
                for end, units in unit(member, at, depth + 1):
                    yield end, [('E', symbol, at, end)] + units
        elif at < len(tokens) and tokens[at] == symbol:
            yield at + 1, []

    def run(parts, at, depth):
        if not parts:
            yield at, []
            return
        for end, units in unit(parts[0], at, depth):
            for last, more in run(parts[1:], end, depth):
                yield last, units + more

    out = []
    for end, units in run(symbols, 0, 0):
        if end == len(tokens):
            out.append(units)
            if len(out) == limit:
                break
    return out


def lay_out(data, classes, patterns, rewritten):
    """Every sentence's units, and how many sentences could be laid out in more than one way."""
    if len(rewritten) != len(data):
        raise ValueError(f"{len(rewritten)} rewritten sentences for {len(data)} sentences")
    units, several = [], 0
    for (tokens, _slots), symbols in zip(data, rewritten):
        ways = layouts(symbols, tokens, classes, patterns)
        if not ways:
            raise ValueError("a rewritten sentence that does not give back its words")
        several += len({tuple(sorted(set(way))) for way in ways}) > 1
        units.append(ways[0])
    return units, several


def measure(data, units, start=0):
    """The probe's measure over the sentences from `start` on, for class places and for units of either kind."""
    places = [sorted({(a, b) for kind, _name, a, b in here if kind == 'E'}) for here in units]
    either = [sorted({(a, b) for _kind, _name, a, b in here}) for here in units]
    some, words, under, with_unit, with_place = data[start:], 0, 0, 0, 0
    for (tokens, _slots), here in zip(some, units[start:]):
        covered = set()
        for _kind, _name, a, b in here:
            covered.update(range(a, b))
        words += len(tokens)
        under += len(covered)
        with_unit += bool(here)
        with_place += any(kind == 'E' for kind, _name, _a, _b in here)
    return {'sentences': len(some),
            'sentences with a unit': part(with_unit, len(some)),
            'sentences with a class place': part(with_place, len(some)),
            'words under a unit': part(under, words),
            'class places': span_score(data, places, start),
            'units of either kind': span_score(data, either, start)}


def by_kind(data, units):
    """For each kind of value: the share that is exactly one class place, and exactly one unit."""
    of_kind, place, either = Counter(), Counter(), Counter()
    for (_tokens, slots), here in zip(data, units):
        places = {(a, b) for kind, _name, a, b in here if kind == 'E'}
        spans = {(a, b) for _kind, _name, a, b in here}
        for kind, first, after in slots:
            of_kind[kind] += 1
            place[kind] += (first, after) in places
            either[kind] += (first, after) in spans
    return {kind: {'values': of_kind[kind], 'exactly one class place': part(place[kind], of_kind[kind]),
                   'exactly one unit': part(either[kind], of_kind[kind])} for kind in sorted(of_kind)}


def shape(classes, patterns, units):
    """What the grammar holds, as numbers."""
    members = [len(m) for m in classes.values()]
    used = Counter(name for here in units for _kind, name, _a, _b in here)
    lengths = [b - a for here in units for kind, _name, a, b in here if kind == 'E']
    return {'classes': len(classes), 'class members': sum(members), 'largest class': max(members, default=0),
            'classes with a pattern among their members': sum(1 for m in classes.values() if any(x in patterns for x in m)),
            'patterns': len(patterns),
            'patterns with a class inside': sum(1 for p in patterns.values() if any(x in classes for x in p)),
            'units used in a sentence': len(used),
            'class places of one word': part(sum(1 for n in lengths if n == 1), len(lengths)) if lengths else None}


def run_program(program, corpus, settings, seconds=3600):
    """Run madios on a corpus file. Returns its output and the seconds it took."""
    eta, alpha, context, coverage = settings
    began = time.time()
    done = subprocess.run([str(program), str(corpus), str(eta), str(alpha), str(context), str(coverage)],
                          capture_output=True, text=True, timeout=seconds, check=True)
    return done.stdout, time.time() - began


def one_run(data, program, work, settings, name):
    corpus = work / f"{name}.txt"
    corpus.write_text('\n'.join(corpus_lines(data)) + '\n')
    text, seconds = run_program(program, corpus, settings)
    (work / f"{name}.out").write_text(text)
    classes, patterns, rewritten = read_grammar(text)
    units, several = lay_out(data, classes, patterns, rewritten)
    half = len(data) // 2
    return {'settings': dict(zip(('eta', 'alpha', 'context size', 'coverage'), settings)),
            'seconds': round(seconds, 1), 'grammar': shape(classes, patterns, units),
            'sentences that could be laid out in more than one way': several,
            'all sentences': measure(data, units), 'first half': measure(data[:half], units[:half]),
            'second half': measure(data, units, half), 'by kind': by_kind(data, units)}


def label(settings):
    return 'eta {}, alpha {}, context {}, coverage {}'.format(*settings)


def show(name, result):
    whole, second, grammar = result['all sentences'], result['second half'], result['grammar']
    places, either = whole['class places'], whole['units of either kind']
    print(f"  {name:44s} {grammar['patterns']:4d} patterns, {grammar['classes']:4d} classes | exactly one class place "
          f"{places['values that are exactly one variable']:4d} ({100 * places['share']:4.1f}%), second half "
          f"{100 * second['class places']['share']:4.1f}% | {places['variables marked']:5d} places, "
          f"{100 * (places['variables that are exactly a value'] or 0):4.1f}% a value | exactly one unit "
          f"{either['values that are exactly one variable']:4d} ({100 * either['share']:4.1f}%) | "
          f"{100 * whole['words under a unit']:4.1f}% of words under a unit | {result['seconds']:.0f} s", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--data', required=True)
    parser.add_argument('--program', required=True, help='the built madios program')
    parser.add_argument('--work', required=True, help='a directory outside the repository for the corpus and the output')
    parser.add_argument('--limit', type=int, default=0, help='only the first N sentences')
    parser.add_argument('--save')
    args = parser.parse_args()
    data_dir, work = pathlib.Path(args.data).resolve(), pathlib.Path(args.work).resolve()
    for place in (data_dir, work):
        if HERE.parent in place.parents or place == HERE.parent:
            raise SystemExit("keep the data and the work directory outside the repository")
    work.mkdir(parents=True, exist_ok=True)
    data, _aside = sentences(data_dir)
    if args.limit:
        data = data[:args.limit]
    saved = {'sentences': len(data), 'values': sum(len(slots) for _tokens, slots in data),
             'program': 'madios, commit acef9d7a7c853e35feaa6ec16bab32d58ba637ca', 'runs': {}}
    print(json.dumps({k: saved[k] for k in ('sentences', 'values')}))

    def keep():
        if args.save:
            pathlib.Path(args.save).write_text(json.dumps(saved, indent=1, sort_keys=True) + '\n')

    print('\nsentences in the order they arrive')
    for settings in GRID:
        saved['runs'][label(settings)] = one_run(data, args.program, work, settings, 'as_given_' + '_'.join(map(str, settings)))
        show(label(settings), saved['runs'][label(settings)])
        keep()

    def first_half(name):
        return saved['runs'][name]['first half']['class places']['share']

    picked = max(sorted(saved['runs']), key=first_half)
    saved['the paper\'s setting'], saved['the first setting madios\'s description names'] = label(PAPER), label(README)
    saved['setting picked on the first half'] = picked
    print(f"\n  the paper's setting: {label(PAPER)}\n  madios's description, first named: {label(README)}\n  picked on the first half: {picked}")
    keep()

    print('\nthe same sentences in other orders (ADIOS depends on the order)')
    orders = {'last sentence first': list(reversed(range(len(data)))),
              'second half first': list(range(len(data) // 2, len(data))) + list(range(len(data) // 2)),
              'every other sentence, then the rest': list(range(0, len(data), 2)) + list(range(1, len(data), 2))}
    saved['other orders'] = {}
    tried = {label(PAPER): PAPER, label(README): README}
    tried[picked] = next(settings for settings in GRID if label(settings) == picked)
    for name, settings in tried.items():
        saved['other orders'][name] = {}
        for order_name, order in orders.items():
            moved = [data[i] for i in order]
            result = one_run(moved, args.program, work, settings,
                             order_name.replace(' ', '_').replace(',', '') + '_' + '_'.join(map(str, settings)))
            del result['first half'], result['second half']        # a half of a re-ordered corpus is not the probe's half
            saved['other orders'][name][order_name] = result
            whole = result['all sentences']
            print(f"  {name:44s} {order_name:36s} {result['grammar']['patterns']:4d} patterns, {result['grammar']['classes']:4d} classes | "
                  f"exactly one class place {whole['class places']['values that are exactly one variable']:4d} "
                  f"({100 * whole['class places']['share']:4.1f}%) | exactly one unit "
                  f"{whole['units of either kind']['values that are exactly one variable']:4d} ({100 * whole['units of either kind']['share']:4.1f}%)", flush=True)
            keep()

    for name in tried:
        print(f'\nby kind of value, {name}')
        for kind, row in saved['runs'][name]['by kind'].items():
            print(f"  {kind:18s} {row['values']:4d} values | exactly one class place {100 * row['exactly one class place']:5.1f}% | "
                  f"exactly one unit {100 * row['exactly one unit']:5.1f}%")


if __name__ == '__main__':
    main()
