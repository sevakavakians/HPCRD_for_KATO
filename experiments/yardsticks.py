"""Yardsticks for the dialogue probe: what rules that learn nothing score.

The probe counts a marked value as found when it is exactly one variable. Some of that can be had
without learning: a value of one word is found by any rule that makes that word a variable. These
are the figures a method has to be read against.

    every word is a variable
    a word that occurs at most k times in all the sentences is a variable     k = 1, 5, 20

The second kind reads all the sentences first, to count. Results hold numbers only.

    .venv/bin/python -I experiments/yardsticks.py --data ../sgd-data --save out.json
"""
import argparse
import json
import pathlib
import sys
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from experiments.entropy_probe import part, span_score      # noqa: E402
from experiments.sgd_probe import sentences                  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
RARE = (1, 5, 20)


def every_word(data):
    return [[(i, i + 1) for i in range(len(tokens))] for tokens, _slots in data]


def rare_words(data, most):
    """Every word that occurs at most `most` times in all of `data`."""
    seen = Counter(token for tokens, _slots in data for token in tokens)
    return [[(i, i + 1) for i, token in enumerate(tokens) if seen[token] <= most] for tokens, _slots in data]


def lengths(data):
    """How long the marked values are, and for each kind the share that is one word."""
    by_length, of_kind, one = Counter(), Counter(), Counter()
    for _tokens, slots in data:
        for kind, first, after in slots:
            by_length[after - first] += 1
            of_kind[kind] += 1
            one[kind] += after - first == 1
    return ({str(n): by_length[n] for n in sorted(by_length)},
            {kind: {'values': of_kind[kind], 'one word long': part(one[kind], of_kind[kind])} for kind in sorted(of_kind)})


def yardsticks(data):
    half = len(data) // 2
    by_length, by_kind = lengths(data)
    out = {'sentences': len(data), 'words': sum(len(tokens) for tokens, _slots in data),
           'values': sum(len(slots) for _tokens, slots in data), 'values by number of words': by_length,
           'by kind': by_kind, 'rules': {}}
    rules = [('every word is a variable', every_word(data))]
    rules += [(f"a word that occurs at most {most} time{'s' if most > 1 else ''} is a variable", rare_words(data, most)) for most in RARE]
    for name, spans in rules:
        out['rules'][name] = {'all sentences': span_score(data, spans), 'second half': span_score(data, spans, half)}
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--data', required=True)
    parser.add_argument('--save')
    args = parser.parse_args()
    data_dir = pathlib.Path(args.data).resolve()
    if HERE.parent in data_dir.parents or data_dir == HERE.parent:
        raise SystemExit("keep the data outside the repository")
    data, _aside = sentences(data_dir)
    out = yardsticks(data)
    print(json.dumps({k: out[k] for k in ('sentences', 'words', 'values', 'values by number of words')}))
    print('  one word long, by kind: ' + ', '.join(f"{kind} {100 * row['one word long']:.0f}%" for kind, row in out['by kind'].items()))
    for name, row in out['rules'].items():
        whole = row['all sentences']
        print(f"  {name:52s} found {whole['values that are exactly one variable']:4d} ({100 * whole['share']:4.1f}%), second half "
              f"{100 * row['second half']['share']:4.1f}% | {whole['variables marked']:5d} places, {100 * whole['variables that are exactly a value']:4.1f}% a value")
    if args.save:
        pathlib.Path(args.save).write_text(json.dumps(out, indent=1, sort_keys=True) + '\n')


if __name__ == '__main__':
    main()
