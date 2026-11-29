"""Model merging as published: the two steps, the judge, the searches, and the thesis's worked example."""
import math
from collections import Counter

import pytest

from hpcrd.chart import likelihood
from hpcrd.merging import CLOSE, START, Grammar, beam, evidence, grammar_of, pre, runs_in, written

A, B = pre('a'), pre('b')
EXAMPLE = [('ab', 10), ('aabb', 5), ('aaabbb', 2), ('aaaabbbb', 1)]          # Stolcke (1994), 4.3.2


def corpus(n=90):
    """Made-up sentences, fixed by index: a few frames with a few values each."""
    cities = ['rome', 'oslo', 'lima', 'bonn', 'kiev', 'doha']
    days = ['monday', 'friday', 'sunday']
    foods = ['thai', 'greek', 'cuban']
    frames = [
        lambda i: ['i', 'want', 'to', 'fly', 'to', cities[i % 6], 'on', days[i % 3], '.'],
        lambda i: ['find', foods[i % 3], 'food', 'in', cities[(i // 2) % 6], '.'],
        lambda i: ['is', 'it', 'far', 'to', cities[(i * 5) % 6], '?'],
        lambda i: ['thank', 'you', '.'],
        lambda i: ['book', 'a', 'table', 'for', str(2 + i % 4), 'on', days[(i // 3) % 3], '.'],
    ]
    return list(Counter(tuple(frames[i % 5](i // 5)) for i in range(n)).items())


def audit(g):
    """Everything the grammar keeps beside its productions, worked out again from the productions."""
    productions = [(lhs, rhs) for lhs, found in g.rules.items() for rhs in found]
    assert g.symbols == sum(len(rhs) + 1 for _lhs, rhs in productions)
    uses, heads, runs, holes, near = {}, {}, Counter(), {}, Counter()
    for lhs, rhs in productions:
        for symbol in set(rhs):
            uses.setdefault(symbol, set()).add((lhs, rhs))
        heads.setdefault(rhs, set()).add(lhs)
        runs.update(runs_in(rhs, g._lengths(rhs)))
        for i, symbol in enumerate(rhs):
            holes.setdefault((lhs, rhs[:i] + (None,) + rhs[i + 1:]), set()).add(symbol)
        if len(rhs) == 1 and lhs != rhs[0]:
            near[g._pair(lhs, rhs[0])] += 1
    for seen in list(holes.values()) + list(heads.values()):
        ordered = sorted(seen, key=g.order.get)
        for i, x in enumerate(ordered):
            for y in ordered[i + 1:]:
                near[(x, y)] += 1
    assert g.uses == uses and g.heads == heads
    assert {run: n for run, n in g.runs.items() if n} == dict(runs)
    assert g.repeated == {run for run, n in runs.items() if n > 1}
    assert g.holes == holes and dict(g.near) == dict(near)
    fan, total, shape = Counter(), Counter(), {}
    for lhs, found in list(g.rules.items()) + list(g.words.items()):
        for count in found.values():
            fan[lhs] += 1
            total[lhs] += count
            shape.setdefault(lhs, Counter())[count] += 1
    assert g.fan == dict(fan) and dict(g.total) == dict(total)
    assert {name: dict(s) for name, s in g.shape.items()} == {name: dict(s) for name, s in shape.items()}
    assert g.lexical == sum(len(words) for words in g.words.values())
    assert dict(g.terminals) == dict(Counter(t for words in g.words.values() for t in words))
    assert all(name in g.order for name in fan)


# -- the grammar and the two steps ---------------------------------------------------------------
def test_a_sample_becomes_one_production_of_the_start_symbol():
    g = grammar_of([('ab', 10), ('aabb', 5)])
    assert g.rules == {START: {(A, B): 10, (A, A, B, B): 5}}
    assert g.words == {A: {'a': 20}, B: {'b': 20}}
    g.incorporate(list('ab'), 3)
    assert g.rules[START][(A, B)] == 13 and g.words[A]['a'] == 23
    audit(g)


def test_an_empty_sample_is_refused():
    with pytest.raises(ValueError):
        Grammar().incorporate([])


def test_a_chunk_takes_the_place_of_its_run_everywhere_and_counts_its_uses():
    g = grammar_of([('abab', 3), ('ab', 4), ('ba', 1)])
    name = g.chunk((A, B))
    assert g.rules[START] == {(name, name): 3, (name,): 4, (B, A): 1}
    assert g.rules[name] == {(A, B): 3 * 2 + 4}                # twice in the first production: its count twice
    assert g.steps[-1] == ('chunk', (A, B), name)
    audit(g)


def test_overlapping_occurrences_are_taken_from_the_left():
    g = grammar_of([('aaa', 2), ('aa', 1), ('aaaa', 1)])
    assert g.runs[(A, A)] == 1 + 1 + 2
    name = g.chunk((A, A))
    assert g.rules[START] == {(name, A): 2, (name,): 1, (name, name): 1}
    assert g.rules[name] == {(A, A): 2 + 1 + 2}


def test_merging_adds_the_counts_of_productions_that_become_the_same():
    g = grammar_of([('ab', 4), ('cb', 6), ('ac', 1)], lexical_merging=True)
    C = pre('c')
    kept = g.merge(A, C)
    assert kept == A                                             # the older name stays
    assert g.rules[START] == {(A, B): 10, (A, A): 1}
    assert g.words[A] == {'a': 5, 'c': 7} and C not in g.words
    assert g.size() == 3
    audit(g)


def test_a_production_of_a_nonterminal_to_itself_is_dropped_with_its_count():
    g = grammar_of(EXAMPLE)
    x = g.chunk((A, A, B, B))
    assert g.rules[START][(x,)] == 5
    g.merge(x, START)
    assert g.rules == {START: {(A, B): 10, (A, A, B, B): 8, (A, START, B): 2, (A, A, START, B, B): 1}}
    assert g.total[START] == 21                                  # 26 before: the 5 uses of S -> X went with it
    audit(g)


def test_a_run_that_is_a_chunk_already_gets_that_chunk_again():
    g = grammar_of([('abc', 2), ('abd', 2)])
    name = g.chunk((A, B))
    g.incorporate(list('abe'))                                   # a new sample holds the run again
    assert g.chunk_named((A, B)) == name
    change = g.delta_chunk((A, B))
    before = g.score()
    assert g.chunk((A, B)) == name
    assert g.rules[name] == {(A, B): 5} and (name, pre('e')) in g.rules[START]
    assert g.score() - before == pytest.approx(change, abs=1e-9)
    audit(g)


def test_terminals_keep_their_nonterminals_unless_asked():
    g = grammar_of([('ab', 2), ('cb', 2)])
    assert g.delta_merge(A, pre('c')) is None and (A, pre('c')) not in g.merges()
    with pytest.raises(ValueError):
        g.merge(A, pre('c'))
    assert grammar_of([('ab', 2), ('cb', 2)], lexical_merging=True).delta_merge(A, pre('c')) is not None


def test_a_single_nonterminal_is_chunked_only_when_asked():
    assert grammar_of([('ab', 2)]).delta_chunk((A,)) is None
    g = grammar_of([('ab', 2), ('a', 3)], single_chunks=True)
    name = g.chunk((A,))
    assert g.rules[name] == {(A,): 5} and g.rules[START] == {(name, B): 2, (name,): 3}
    assert g.delta_chunk((A,)) is None                           # it stands only under its chunk now
    audit(g)


def test_a_run_must_stand_twice_to_be_chunked():
    g = grammar_of([('abc', 5), ('bd', 1)])
    assert g.delta_chunk((A, B)) is None and g.delta_chunk((pre('b'),)) is None


# -- the judge -----------------------------------------------------------------------------------
def test_the_description_length_is_as_written():
    g = grammar_of(EXAMPLE)
    assert g.symbols == 3 + 5 + 7 + 9 and g.size() == 3 and g.lexical == 2
    assert g.description_length() == pytest.approx(24 * math.log2(4) + 2 * math.log2(2))
    other = grammar_of(EXAMPLE, symbol_cost='log(N)+1')
    assert other.description_length() == pytest.approx(24 * (math.log2(3) + 1) + 2)


def test_one_production_is_certain_and_two_are_not():
    assert evidence({7: 1}, 7, 1.0) == 0.0
    # two productions used once each, alpha 1/2 each: B(1.5, 1.5) / B(0.5, 0.5) = 1/8
    assert evidence({1: 2}, 2, 1.0) == pytest.approx(math.log(1 / 8))
    g = grammar_of([('a', 1), ('b', 1)])
    assert g.log_evidence() == pytest.approx(-3.0)


def test_the_weight_is_on_the_description_length_only():
    one, half = grammar_of(EXAMPLE), grammar_of(EXAMPLE, weight=0.5)
    assert half.log_evidence() == one.log_evidence()
    assert half.score() == pytest.approx(-0.5 * one.description_length() + one.log_evidence())


@pytest.mark.parametrize('settings', [dict(single_chunks=True), dict(lexical_merging=True),
                                      dict(lexical_merging=True, longest_chunk=3, weight=0.3),
                                      dict(lexical_merging=True, wide=True), dict(symbol_cost='log(N)+1')])
@pytest.mark.parametrize('samples', [EXAMPLE, [('()', 30), ('(())', 10), ('()()', 3), ('((()))', 3), ('(()())', 1)],
                                     [('c', 24), ('aca', 8), ('bcb', 8), ('aacaa', 3), ('abcba', 3)], 'corpus'])
def test_the_change_in_score_of_every_step_is_what_taking_it_changes(samples, settings):
    g = grammar_of(corpus(40) if samples == 'corpus' else samples, **settings)
    for _ in range(12):
        found = g.candidates()
        if not found:
            break
        height = g.score()
        for candidate in found:
            other = g.copy()
            other.take(candidate)
            assert other.score() - height == pytest.approx(candidate[0], abs=1e-8), candidate
        g.take(min(found, key=g.rank))
        audit(g)


# -- the thesis's worked example -----------------------------------------------------------------
def test_the_thesis_example_step_by_step():
    """Thesis 4.3.2: the likelihood (log10, at the best probabilities) after each step it lists."""
    g = grammar_of(EXAMPLE, lexical_merging=True)
    assert round(likelihood(g, EXAMPLE), 2) == -8.50
    x = g.chunk((A, A, B, B))
    assert round(likelihood(g, EXAMPLE), 2) == -8.50             # "chunking alone does not change the probability of any string"
    g.merge(x, START)
    # the thesis prints -8.71. The iteration sits at -8.71 from its fifth round for more than a hundred
    # rounds and then creeps to -8.69, which is where it ends and what the next grammar reaches too.
    assert round(likelihood(g, EXAMPLE, rounds=10), 2) == -8.71
    assert round(likelihood(g, EXAMPLE, rounds=100), 2) == -8.71
    assert round(likelihood(g, EXAMPLE), 2) == -8.69
    g.merge(g.chunk((A, START, B)), START)
    assert round(likelihood(g, EXAMPLE), 2) == -8.69
    g.merge(g.chunk((A, B)), START)
    assert round(likelihood(g, EXAMPLE), 2) == -8.77
    assert g.rules == {START: {(A, B): 18, (A, START, B): 12}}
    for pair, printed in (((A, B), -26.83), ((START, A), -23.77), ((START, B), -23.77)):     # the merges that go too far
        other = g.copy()
        other.merge(*pair)
        assert round(likelihood(other, EXAMPLE), 2) == printed


def test_best_first_takes_the_thesis_steps_in_the_thesis_order():
    g = grammar_of(EXAMPLE, single_chunks=True)
    g.climb(lookahead=2)
    assert [(step[0], step[1] if step[0] == 'chunk' else None) for step in g.steps] == [
        ('chunk', (A, A, B, B)), ('merge', None), ('chunk', (A, START, B)), ('merge', None), ('chunk', (A, B)), ('merge', None)]
    assert all(step[3] == START for step in g.steps if step[0] == 'merge')
    assert g.rules == {START: {(A, B): 18, (A, START, B): 12}}


def test_without_looking_ahead_it_stops_where_a_chunk_alone_gains_nothing():
    g = grammar_of(EXAMPLE, single_chunks=True)
    g.climb(lookahead=1)
    assert len(g.steps) == 2 and len(g.rules[START]) == 4


def test_looking_ahead_goes_back_to_the_best_when_nothing_better_is_met():
    g = grammar_of(EXAMPLE, single_chunks=True)
    g.climb(lookahead=2)
    best, steps = g.score(), list(g.steps)
    assert g.climb(lookahead=4) == 0 and g.score() == best and g.steps == steps


# -- the searches --------------------------------------------------------------------------------
def test_the_search_is_the_same_every_time():
    runs = []
    for _ in range(2):
        g = grammar_of(corpus(), lexical_merging=True, longest_chunk=6)
        g.climb(lookahead=2)
        runs.append((g.steps, g.show(), g.score()))
    assert runs[0] == runs[1]


def test_the_wide_search_takes_the_same_steps_as_trying_every_pair():
    complete = grammar_of(corpus(), lexical_merging=True, longest_chunk=6)
    wide = grammar_of(corpus(), lexical_merging=True, longest_chunk=6, wide=True)
    complete.climb(lookahead=2)
    wide.climb(lookahead=2)
    assert len(complete.steps) > 8 and wide.steps == complete.steps
    assert wide.score() == pytest.approx(complete.score(), abs=1e-9)
    audit(wide)


def test_the_best_chunk_is_the_best_of_all_chunks():
    g = grammar_of(corpus(), lexical_merging=True, longest_chunk=6)
    for _ in range(15):
        chunks = [c for c in g.candidates() if c[1] == 'chunk']
        if not chunks:
            break
        best = min(chunks, key=g.rank)
        assert g.best_chunk()[2] == best[2] and round(g.best_chunk()[0], CLOSE) == round(best[0], CLOSE)
        g.take(best)


def test_merging_finds_values_that_stand_in_the_same_place():
    g = grammar_of(corpus(), lexical_merging=True, longest_chunk=6)
    g.climb(lookahead=2)
    assert g.blind == 0                                           # every merge here joined two that shared a place
    classes = [set(g.words[name]) for name in g.names() if len(g.words.get(name, ())) > 1]
    assert {'rome', 'oslo', 'lima', 'bonn', 'kiev', 'doha'} in classes
    assert {'monday', 'friday', 'sunday'} in classes


def test_beam_search_finds_the_parenthesis_grammar():
    samples = [('()', 30), ('(())', 10), ('()()', 3), ('((()))', 3), ('(((())))', 1), ('(()())', 1), ('(())()', 1), ('()(())', 1)]
    found = beam(grammar_of(samples, single_chunks=True), width=3, depth=6)
    L, R = pre('('), pre(')')
    wanted = written({START: [[L, R], [L, START, R], [START, START]], L: [['"("']], R: [['")"']]})
    assert found.signature() == wanted.signature()


def test_two_grammars_that_differ_in_names_only_have_one_signature():
    one = written({START: [['P', 'Q'], ['P', START, 'Q']], 'P': [['"a"']], 'Q': [['"b"']]})
    two = written({START: [['M', 'N'], ['M', START, 'N']], 'N': [['"b"']], 'M': [['"a"']]})
    three = written({START: [['M', 'N'], ['N', START, 'M']], 'N': [['"b"']], 'M': [['"a"']]})
    assert one.signature() == two.signature() != three.signature()
    assert grammar_of(EXAMPLE).signature() == grammar_of([(s, 2 * c) for s, c in EXAMPLE]).signature()
    assert grammar_of(EXAMPLE).signature(counts=True) != grammar_of([(s, 2 * c) for s, c in EXAMPLE]).signature(counts=True)
