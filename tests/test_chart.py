"""Parsing with a grammar of hpcrd.merging: the best derivation, all derivations, strings, and likelihood."""
import math

import pytest

from hpcrd.chart import Chart, derivations, likelihood, nodes, strings, used
from hpcrd.merging import START, grammar_of, pre, written

A, B = pre('a'), pre('b')
NESTED = written({START: [[A, B], [A, START, B]], A: [['"a"']], B: [['"b"']]})
DOUBLED = written({START: [[A, A], [START, START]], A: [['"a"']]})


def test_the_best_derivation_says_which_nonterminal_stands_over_which_words():
    logp, tree = Chart(NESTED).parse(list('aabb'))
    assert nodes(tree) == [(START, 0, 4), (A, 0, 1), (START, 1, 3), (A, 1, 2), (B, 2, 3), (B, 3, 4)]
    # each production of S has count 1 of 2 and alpha 1/2: (1 + 0.5) / (2 + 1) = 1/2, twice
    assert logp == pytest.approx(2 * math.log(0.5))
    assert used(tree, list('aabb')) == {(START, (A, START, B)): 1, (START, (A, B)): 1,
                                        (A, '"a"'): 2, (B, '"b"'): 2}


def test_a_sample_outside_the_language_has_no_derivation():
    chart = Chart(NESTED)
    assert chart.parse(list('aab')) is None and chart.parse(list('ba')) is None and chart.parse(['c']) is None


def test_the_more_probable_derivation_is_chosen():
    g = written({START: [['X', 'X'], ['Y']], 'X': [[A, A]], 'Y': [[A, A, A, A]], A: [['"a"']]})
    g.rules[START][('Y',)] = 9                       # used nine times to the other's once
    g._count(START, 1, -1)
    g._count(START, 9, +1)
    _logp, tree = Chart(g).parse(list('aaaa'))
    assert [name for name, _i, _j in nodes(tree)][:2] == [START, 'Y']


def test_a_production_of_one_nonterminal_is_followed():
    g = written({START: [['X']], 'X': [['Y', B]], 'Y': [[A]], A: [['"a"']], B: [['"b"']]})
    _logp, tree = Chart(g).parse(list('ab'))
    assert nodes(tree) == [(START, 0, 2), ('X', 0, 2), ('Y', 0, 1), (A, 0, 1), (B, 1, 2)]


def test_two_nonterminals_that_derive_each_other_do_not_hang_the_parser():
    g = written({START: [['X', B]], 'X': [['Y'], [A]], 'Y': [['X']], A: [['"a"']], B: [['"b"']]})
    _logp, tree = Chart(g).parse(list('ab'))
    assert nodes(tree)[0] == (START, 0, 2)
    assert sum(derivations(g, list('ab')).values()) == 1          # the one that does not go round


def test_every_derivation_is_counted():
    counts = [sum(derivations(DOUBLED, ['a'] * n).values()) for n in (2, 4, 6, 8, 10)]
    assert counts == [1, 1, 2, 5, 14]                              # the Catalan numbers
    assert derivations(DOUBLED, ['a'] * 3) == {}


def test_the_strings_of_a_grammar_and_their_probabilities():
    L, R = pre('('), pre(')')
    parentheses = written({START: [[L, R], [L, START, R], [START, START]], L: [['"("']], R: [['")"']]})
    found = strings(parentheses, 8)
    ranked = sorted(found.items(), key=lambda item: (-item[1], item[0]))
    assert [''.join(s) for s, _p in ranked[:4]] == ['()', '(())', '((()))', '()()']
    assert ranked[0][1] == pytest.approx(1 / 3) and ranked[3][1] == pytest.approx(1 / 27)
    assert found[tuple('()()()')] == pytest.approx(2 / 243)        # two derivations
    assert len(found) == 1 + 2 + 5 + 14                            # the balanced strings of 2, 4, 6 and 8 brackets
    assert set(strings(NESTED, 6)) == {tuple('ab'), tuple('aabb'), tuple('aaabbb')}


def test_the_likelihood_at_the_best_probabilities():
    samples = [('ab', 10), ('aabb', 5), ('aaabbb', 2), ('aaaabbbb', 1)]
    flat = grammar_of(samples)
    by_hand = sum(c * math.log10(c / 18) for c in (10, 5, 2, 1))
    assert likelihood(flat, samples) == pytest.approx(by_hand)
    assert likelihood(NESTED, samples) == pytest.approx(18 * math.log10(0.6) + 12 * math.log10(0.4))
    assert likelihood(NESTED, [('abab', 1)]) is None
