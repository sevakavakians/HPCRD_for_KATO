"""Model merging on the formal languages of its paper.

Stolcke and Omohundro (1994), Table 1 (Stolcke 1994, Table 4.1) lists eight languages taken from
Cook, Rosenfeld and Aronson (1976), "Grammatical inference by hill climbing", Information
Sciences 10:59-80, with the number of different sample strings for each. The result reported is
that merging found Cook's grammar for every one of them.

What can be run here.
  * The thesis's worked example (4.3.2): four samples, given in full with their counts, and the
    likelihood after every step. That is the published test this script can repeat exactly.
  * The table's languages. The thesis does not print their samples: they are "used unchanged"
    from the 1976 article, which this work could not open. It says what they are: the most
    probable strings of each grammar, with counts in proportion and adding up to 50. So the
    samples here are rebuilt by one rule: every production of a nonterminal equally likely, the
    most probable strings, as many different ones as the table states, counts in proportion,
    adding up to 50. That rule gives exactly the table's number of strings for five languages.
    For two (addition strings, the shape grammar) the table's number falls inside a group of
    equally probable strings, so the rule cannot be what gave them; they are run with the whole
    group and marked. The eighth, Basic English, is 25 sentences from a 1945 textbook.
  These rebuilt samples are this work's, not the paper's.

Settings, as the thesis states for these languages (4.5.1): all samples taken in, then merged;
terminals and their nonterminals kept one to one; single nonterminals may be chunked; the simple
description length prior; alpha0 = 1.0; no extra weight on the prior. The thesis does not state
how far best-first search looked ahead; for hidden Markov models it used 2 to 5 steps.

    .venv/bin/python experiments/formal_languages.py --save experiments/results/formal_languages_<date>.json
"""
import argparse
import json
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from hpcrd.chart import likelihood, strings          # noqa: E402
from hpcrd.merging import START, beam, grammar_of, pre, written   # noqa: E402

S = START


def w(text):
    """A production written as text: S and Y are nonterminals, anything else a terminal's nonterminal."""
    return [symbol if symbol in ('S', 'Y') else pre(symbol) for symbol in text.split()]


def target(productions, terminals):
    """A target grammar with every terminal under its own nonterminal."""
    table = {lhs: [w(rhs) for rhs in rights] for lhs, rights in productions.items()}
    for terminal in terminals:
        table[pre(terminal)] = [[f'"{terminal}"']]
    return written(table, single_chunks=True)


# name, the table's number of sample strings, the table's search, the grammar found by Cook and by the thesis
LANGUAGES = [
    ('Parentheses', 8, 'best first', target({S: ['( )', '( S )', 'S S']}, '()')),
    ('a^2n', 5, 'best first', target({S: ['a a', 'S S']}, 'a')),
    ('(ab)^n', 5, 'best first', target({S: ['a b', 'S S']}, 'ab')),
    ('a^n b^n', 5, 'best first', target({S: ['a b', 'a S b']}, 'ab')),
    ('w c w reversed', 7, 'beam, width 3', target({S: ['c', 'a S a', 'b S b']}, 'abc')),
    ('Addition strings', 23, 'beam, width 4', target({S: ['a', 'b', '( S )', 'S + S']}, 'ab()+')),
    ('Shape grammar', 11, 'beam, width 4', target({S: ['d Y', 'b Y S'], 'Y': ['a', 'c Y']}, 'abcd')),
]
EXAMPLE = [('ab', 10), ('aabb', 5), ('aaabbb', 2), ('aaaabbbb', 1)]       # thesis 4.3.2
SETTINGS = dict(lexical_merging=False, single_chunks=True)


def rebuilt(grammar, number, total=50, longest=12):
    """The rule: the most probable strings, `number` of them or the whole group of equals the cut falls in."""
    ranked = sorted(strings(grammar, longest).items(), key=lambda item: (-item[1], item[0]))
    cut = number
    while cut < len(ranked) and abs(ranked[cut][1] - ranked[cut - 1][1]) < 1e-12:
        cut += 1
    chosen = ranked[:cut]
    whole = sum(p for _string, p in chosen)
    exact = [(string, total * p / whole) for string, p in chosen]
    counts = [int(value) for _string, value in exact]
    order = sorted(range(len(exact)), key=lambda i: (-(exact[i][1] - counts[i]), i))
    for i in order[:total - sum(counts)]:
        counts[i] += 1
    return [(string, count) for (string, _value), count in zip(exact, counts) if count], cut


def outcome(found, wanted, longest=10):
    if found.signature() == wanted.signature():
        return "the target grammar"
    a, b = set(strings(found, longest)), set(strings(wanted, longest))
    if a == b:
        return f"another grammar for the same strings (checked to {longest} terminals)"
    if a < b:
        return f"too narrow: {len(b - a)} of the target's {len(b)} strings to {longest} terminals are not derived"
    if a > b:
        return f"too wide: {len(a - b)} strings to {longest} terminals that the target does not derive"
    return f"other strings: {len(a - b)} too many and {len(b - a)} missing, to {longest} terminals"


def label(how):
    if how[0] == 'beam':
        return 'beam, width {}, holding {}'.format(*how[1:])
    return '{}, looking {} ahead'.format(how[0], how[1])


def search(samples, how, **more):
    grammar = grammar_of(samples, **SETTINGS, **more)
    began = time.time()
    if how[0] == 'best first':
        grammar.climb(lookahead=how[1])
    elif how[0] == 'two levels':
        grammar.climb_levels(lookahead=how[1])
    else:
        grammar = beam(grammar, width=how[1], depth=how[2])
    return grammar, time.time() - began


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--save')
    parser.add_argument('--show', action='store_true', help='print the grammars found')
    args = parser.parse_args()
    saved = {'the worked example': {}, 'languages': {}}
    hows = ([('best first', n) for n in (1, 2, 3, 5)] + [('two levels', n) for n in (1, 2, 3, 5)]
            + [('beam', 3, 6), ('beam', 4, 8)])

    print("the thesis's worked example: a^n b^n from ab x10, aabb x5, aaabbb x2, aaaabbbb x1")
    wanted = LANGUAGES[3][3]
    for how in hows:
        grammar, seconds = search(EXAMPLE, how)
        name = label(how)
        row = {'result': outcome(grammar, wanted, 12), 'steps': len(grammar.steps), 'seconds': round(seconds, 2),
               'log10 likelihood': round(likelihood(grammar, EXAMPLE), 2)}
        saved['the worked example'][name] = row
        print(f"  {name:32s} {row['result']:60s} {row['steps']:3d} steps, likelihood {row['log10 likelihood']}")
        if args.show:
            print('     ' + grammar.show().replace('\n', '\n     '))

    print("\nthe table's languages, samples rebuilt by the rule")
    for name, number, published, wanted in LANGUAGES:
        samples, cut = rebuilt(wanted, number)
        entry = saved['languages'][name] = {
            "the table's number of sample strings": number, 'strings the rule gives': cut,
            'sample counts': sorted((count for _s, count in samples), reverse=True),
            "the table's search": published, 'runs': {}}
        print(f"  {name}: {cut} strings (the table: {number}), counts {entry['sample counts']}; the table's search: {published}")
        for how in hows:
            grammar, seconds = search(samples, how)
            longest = max(len(string) for string, _count in samples) + 4
            entry['runs'][label(how)] = {'result': outcome(grammar, wanted, longest), 'steps': len(grammar.steps), 'seconds': round(seconds, 2),
                                         'nonterminals': grammar.size(), 'productions of the start symbol': len(grammar.rules.get(S, {}))}
            print(f"      {label(how):36s} {entry['runs'][label(how)]['result']:72s} {seconds:6.1f} s", flush=True)
            if args.show:
                print('         ' + grammar.show().replace('\n', '\n         '))
        if args.save:
            pathlib.Path(args.save).write_text(json.dumps(saved, indent=1, sort_keys=True) + '\n')


if __name__ == '__main__':
    main()
