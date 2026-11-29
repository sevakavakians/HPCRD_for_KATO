"""Model merging with the grammar in a KATO node: the same steps and the same grammar as without KATO,
the candidates as KATO's predictions give them, and the grammar read back from the node."""
import pytest

from hpcrd.merging import START, grammar_of, pre
from hpcrd.merging_on_kato import KatoGrammar, kato_grammar_of
from tests.test_merging import EXAMPLE, corpus

pytestmark = pytest.mark.through_api
A, B = pre('a'), pre('b')
WORDS = dict(lexical_merging=True, longest_chunk=6, wide=True)


def test_every_production_is_a_pattern_of_the_units_symbol_and_what_it_expands_to():
    g = kato_grammar_of([('ab', 10), ('aabb', 5)])
    assert g.content == {(START, (A, B)): ('S', 'a', 'b'), (START, (A, A, B, B)): ('S', 'a', 'a', 'b', 'b')}
    name = g.chunk((A, B))
    symbol = g.symbol(name)
    assert symbol.startswith('VAR|')
    assert g.content == {(START, (name,)): ('S', symbol), (START, (A, name, B)): ('S', 'a', symbol, 'b'),
                         (name, (A, B)): (symbol, 'a', 'b')}
    assert g.read_back() == g.as_symbols() == ({'S': {(symbol,), ('a', symbol, 'b')}, symbol: {('a', 'b')}}, {})


def test_a_class_of_words_is_a_var_and_its_words_are_patterns():
    g = kato_grammar_of([('ab', 4), ('cb', 6)], lexical_merging=True)
    g.merge(A, pre('c'))
    symbol = g.symbol(A)
    assert symbol.startswith('VAR|') and g.symbol(B) == 'b'
    assert g.read_back() == ({'S': {(symbol, 'b')}}, {symbol: {'a', 'c'}})
    assert g.rules[START] == {(A, B): 10}


def test_the_counts_are_the_modules_not_katos():
    g = kato_grammar_of(EXAMPLE, single_chunks=True)
    g.climb(lookahead=2)
    assert g.rules == {START: {(A, B): 18, (A, START, B): 12}}
    assert g.node.frequency(g.stored[(START, (A, B))]) < 18        # KATO counts how often it learned the pattern


def test_a_word_that_reads_as_a_units_symbol_is_refused():
    for token in ('S', 'VAR|3', 'WORD|a'):
        with pytest.raises(ValueError):
            KatoGrammar().incorporate(['go', token])


def test_any_other_word_is_taken_as_it_is():
    g = kato_grammar_of([(('say', '"', 'hi', '"', '|'), 1), (('say', '"', 'yo', '"', '|'), 1)], lexical_merging=True)
    g.merge(pre('hi'), pre('yo'))
    symbol = g.symbol(pre('hi'))
    assert g.read_back() == ({'S': {('say', '"', symbol, '"', '|')}}, {symbol: {'hi', 'yo'}})


def test_kato_reports_the_pairs_that_stand_in_one_place():
    g = kato_grammar_of([(('fly', 'to', 'rome', 'today'), 1), (('fly', 'to', 'oslo', 'today'), 1),
                         (('go', 'to', 'rome'), 1), (('fly', 'to', 'rome'), 1)], lexical_merging=True)
    assert dict(g.near) == {(pre('rome'), pre('oslo')): 1, (pre('fly'), pre('go')): 1}
    assert g.asked == 4


@pytest.mark.parametrize('samples, settings, lookahead', [
    (EXAMPLE, dict(single_chunks=True), 2), (EXAMPLE, dict(single_chunks=True, wide=True), 3),
    ('corpus', WORDS, 2), ('corpus', dict(lexical_merging=True, longest_chunk=4, wide=True, weight=0.25), 2),
    ('corpus', dict(lexical_merging=True, longest_chunk=6, wide=True, blind_merges=False), 2)])
def test_the_same_steps_and_the_same_grammar_as_without_kato(samples, settings, lookahead):
    samples = corpus(60) if samples == 'corpus' else samples
    plain, on_kato = grammar_of(samples, **settings), kato_grammar_of(samples, **settings)
    assert dict(on_kato.near) == dict(plain.near)
    while True:                                                     # step by step: the same candidates, the same choice
        a, b = plain.best(), on_kato.best()
        assert a == b
        if a is None or a[0] <= 1e-9:
            break
        plain.take(a)
        on_kato.take(b)
        assert dict(on_kato.near) == dict(plain.near)
    plain.climb(lookahead=lookahead)                                # and the search as a whole, going back included
    on_kato.climb(lookahead=lookahead)
    assert on_kato.steps == plain.steps and len(plain.steps) > 3
    assert on_kato.rules == plain.rules and on_kato.words == plain.words
    assert on_kato.score() == pytest.approx(plain.score(), abs=1e-9) and on_kato.blind == plain.blind
    assert on_kato.read_back() == on_kato.as_symbols()
    assert len(on_kato.stored) == len(on_kato.wanted()[0])


def test_what_the_search_took_back_is_retired_and_what_it_went_back_to_is_live_again():
    g = kato_grammar_of(EXAMPLE, single_chunks=True)
    g.climb(lookahead=2)
    steps = len(g.steps)
    live = dict(g.stored)
    g.climb(lookahead=3)                                            # nothing better: three steps taken, then back
    assert len(g.steps) == steps and g.stored == live and g.revived > 0
    assert g.read_back() == g.as_symbols()
    # the node's predictions skip what was retired: shown S a b, only live patterns come back
    names = {p['name'].split('|')[-1] for p in g.node.predict([['S'], ['a'], ['b']])['predictions']}
    assert names <= set(live.values()) and g.stored[(START, (A, B))] in names
